import json
import logging
import re
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.background_tasks import spawn_background_task
from app.db.models import TomEscalonamento
from app.models.runtime_settings import DEFAULT_TONE_MONITOR_PROVIDER
from app.router.classifier import normalize, strip_code_fence
from app.router.llm_client import LLMClient
from app.services.ai_usage import registrar_uso_ia

logger = logging.getLogger(__name__)

# Marca o início do texto extraído por OCR anexado à mensagem (`api/chat.py`).
MARCADOR_TEXTO_OCR = "[Texto extraído da imagem]:"


class ToneResult(BaseModel):
    escalate: bool
    motivo: Literal["urgencia", "insatisfacao"] | None  # Only valid values or None
    confidence: float
    # Mesma convenção de ClassificationResult.provider_efetivo
    # (docs/ARCHITECTURE.md §5): só distingue qual dos DOIS provedores
    # configuráveis (TONE_MONITOR_PROVIDER) decidiu de fato — falha do Jev
    # sempre degrada para "heuristica_llm", nunca derruba a mensagem do
    # usuário (ver docs/superpowers/specs/2026-09-23-monitor-de-tom-design.md §3).
    provider_efetivo: str = DEFAULT_TONE_MONITOR_PROVIDER


# MVP: heurística simples de palavras-chave, mesmo espírito de
# app.router.classifier._DOMAIN_KEYWORDS — sem NLP mais robusto, lista a
# refinar contra casos reais quando existirem.
_URGENCIA_KEYWORDS = ["urgente", "agora mesmo", "imediatamente"]
_INSATISFACAO_KEYWORDS = [
    "pessimo",
    "absurdo",
    "cancelar tudo",
    # Achado na revisão final (item 2): "processar" sozinho (substring, sem
    # âncora) casava com português comercial comum e neutro — "processar o
    # pagamento", "processar meu pedido" — gerando falso positivo com
    # confidence=1.0 e escalonamento PERMANENTE (sem des-escalar, decisão da
    # spec §2). As formas abaixo são as únicas que capturam o sentido
    # pretendido (ameaça de ação judicial, par com "reclamação procon" na
    # spec), casadas contra a mensagem já normalizada por `normalize()`.
    "vou processar",
    "processar voces",
    "reclamacao procon",
    "nunca mais compro",
]

_UPPERCASE_ALPHA_MIN = 10
_UPPERCASE_RATIO_THRESHOLD = 0.7
_EXCLAMATION_RUN_MIN = 3
# MVP: exige pelo menos 3 palavras separadas além da contagem de
# caracteres alfabéticos — achado na revisão final (item 2): um código de
# produto curto colado na conversa (ex.: "SKU ABCD-1234-EFGH") já batia o
# limiar de caracteres/proporção maiúscula sem ser, de fato, alguém
# "gritando" em uma frase. 3 é um ponto de partida razoável (frase mínima
# reconhecível), não uma contagem calibrada contra dados reais.
_UPPERCASE_WORD_COUNT_MIN = 3


def _match_keyword_signal(message: str) -> str | None:
    normalized = normalize(message)
    if any(k in normalized for k in _URGENCIA_KEYWORDS):
        return "urgencia"
    if any(k in normalized for k in _INSATISFACAO_KEYWORDS):
        return "insatisfacao"
    return None


def _match_structural_signal(message: str) -> str | None:
    # Sinal estrutural (maiúsculas/pontuação) lido como urgência — não há
    # como a pontuação por si só distinguir insatisfação de urgência, ver
    # docs/superpowers/specs/2026-09-23-monitor-de-tom-design.md §3.1.
    alpha_chars = [c for c in message if c.isalpha()]
    has_enough_alpha = len(alpha_chars) >= _UPPERCASE_ALPHA_MIN
    has_enough_words = len(message.split()) >= _UPPERCASE_WORD_COUNT_MIN
    if has_enough_alpha and has_enough_words:
        uppercase_ratio = sum(1 for c in alpha_chars if c.isupper()) / len(alpha_chars)
        if uppercase_ratio >= _UPPERCASE_RATIO_THRESHOLD:
            return "urgencia"
    if "!" * _EXCLAMATION_RUN_MIN in message:
        return "urgencia"
    return None


def _match_heuristic_signal(message: str) -> str | None:
    return _match_keyword_signal(message) or _match_structural_signal(message)


# Correção de 2026-11-02: respostas de agendamento ("amanhã às 15h, telefone…")
# foram escaladas como urgência (0.9) pelo LLM local, e a escalada vale para a
# mensagem seguinte (o "sim" caía no atendimento humano). A causa raiz está
# no prompt (abaixo); isto é só defesa extra. Confirmação/negação curta não
# carrega tom: pula a análise por LLM/Jev (as palavras-chave e os sinais
# estruturais já rodaram antes, em `analyze_tone`).
_CONFIRMACOES_CURTAS = frozenset(
    {
        "sim",
        "ok",
        "okay",
        "certo",
        "claro",
        "isso",
        "pode",
        "podem",
        "confirmo",
        "confirma",
        "confirmar",
        "confirmado",
        "fechado",
        "beleza",
        "perfeito",
        "otimo",
        "combinado",
        "nao",
        "negativo",
        "positivo",
        "por",
        "favor",
        "obrigado",
        "obrigada",
        "valeu",
    }
)
_CONFIRMACAO_MAX_PALAVRAS = 4
_TOKEN_CONFIRMACAO_RE = re.compile(r"[a-z]+")


def _e_confirmacao_curta(message: str) -> bool:
    palavras = _TOKEN_CONFIRMACAO_RE.findall(normalize(message))
    return 0 < len(palavras) <= _CONFIRMACAO_MAX_PALAVRAS and all(
        p in _CONFIRMACOES_CURTAS for p in palavras
    )


_TONE_PROMPT_TEMPLATE = """\
Avalie se a mensagem do cliente abaixo demonstra urgência ou insatisfação \
forte o suficiente para justificar transferência a um atendente humano.

Só responda "escalar": true quando a PRÓPRIA mensagem mostrar irritação, \
reclamação, ameaça ou pressa explícita (ex.: "isso é um absurdo", "preciso \
disso agora", "ninguém me responde"). Datas, horários ("amanhã às 15h"), \
telefones, e-mails, nomes, quantidades, "sim"/"não" e pedidos de agendamento \
ou de compra são dados normais da conversa e NÃO indicam urgência, mesmo \
quando o prazo é próximo.

Contexto recente:
{contexto}

Mensagem atual: {mensagem}

Responda apenas com JSON no formato: \
{{"escalar": true|false, "motivo": "urgencia"|"insatisfacao"|null, "confianca": 0.0}}"""


async def _analyze_with_llm(
    message: str, recent_messages: list[str], llm_client: LLMClient
) -> ToneResult:
    contexto = "\n".join(recent_messages) if recent_messages else "(nenhum)"
    prompt = _TONE_PROMPT_TEMPLATE.format(contexto=contexto, mensagem=message)
    try:
        response = await llm_client.generate(prompt)
        spawn_background_task(
            registrar_uso_ia(
                origem="chat",
                ambiente="interno",
                modelo=response.model_name or "desconhecido",
                operacao="monitor_tom_heuristica_llm",
                tokens_entrada=response.prompt_tokens,
                tokens_saida=response.completion_tokens,
                custo_usd=response.estimated_cost_usd,
                referencia_id=None,
                session=None,
                session_factory=None,
                commit=False,
            )
        )
        parsed = json.loads(strip_code_fence(response.text))
        escalate = bool(parsed.get("escalar", False))
        motivo = parsed.get("motivo") if escalate else None
        confidence = float(parsed.get("confianca", 0.0))
        return ToneResult(
            escalate=escalate,
            motivo=motivo,
            confidence=confidence,
            provider_efetivo=DEFAULT_TONE_MONITOR_PROVIDER,
        )
    except Exception as exc:
        # Resposta não-parseável (json.JSONDecodeError, TypeError, ValueError,
        # KeyError) OU falha de infraestrutura (ex.: ConnectionError com o
        # Ollama fora do ar): em ambos os casos, ambíguo sem sinal claro não
        # escala por padrão, lado seguro contra falso positivo (mesmo
        # espírito de classifier._classify_heuristic_fallback) — e nunca
        # derruba a mensagem do usuário (mesma filosofia de degradação já
        # aplicada por _analyze_with_jev acima). Achado na integração da
        # Task 7: antes deste fix, uma falha de conexão aqui propagava crua
        # em vez de degradar como um erro de parsing já degradava.
        # `tipo` ao lado de `erro` (achado na revisão de robustez da Fase 9,
        # docs/ROADMAP.md): sem ele, uma falha de infraestrutura de verdade
        # (ex.: `ConnectionError` do Ollama fora do ar) e um bug de programação
        # inesperado (ex.: `AttributeError` num `llm_client` malformado) ficam
        # indistinguíveis no log, ambos só como uma string de erro.
        logger.warning(
            "llm_tom_falhou_fallback_degradado",
            extra={
                "router": {
                    "event": "llm_tom_falha_fallback",
                    "tipo": type(exc).__name__,
                    "erro": str(exc),
                }
            },
        )
        return ToneResult(
            escalate=False,
            motivo=None,
            confidence=0.0,
            provider_efetivo=DEFAULT_TONE_MONITOR_PROVIDER,
        )


async def _analyze_with_jev(
    message: str, recent_messages: list[str], external_client: Any
) -> ToneResult:
    try:
        if external_client is None or not hasattr(external_client, "classify_tone_jev"):
            raise ValueError("external_client inválido para Jev")
        escalate, confidence, usage_info = await external_client.classify_tone_jev(
            message, recent_messages
        )
        usage_info = usage_info or {}
        spawn_background_task(
            registrar_uso_ia(
                origem="chat",
                ambiente="externo",
                modelo=usage_info.get("model") or "jev",
                operacao="monitor_tom_jev",
                tokens_entrada=usage_info.get("input_tokens"),
                tokens_saida=usage_info.get("output_tokens"),
                custo_usd=usage_info.get("cost"),
                referencia_id=None,
                session=None,
                session_factory=None,
                commit=False,
            )
        )
        # Jev responde com uma única pergunta noul (sim/não) — não distingue
        # motivo. "insatisfacao" é um rótulo genérico quando escala; refinar
        # com duas perguntas noul separadas fica para uma iteração futura.
        return ToneResult(
            escalate=escalate,
            motivo="insatisfacao" if escalate else None,
            confidence=confidence,
            provider_efetivo="jev_openrouter",
        )
    except Exception as exc:
        logger.warning(
            "jev_tom_falhou_fallback_heuristica",
            extra={
                "router": {
                    "event": "jev_tom_falha_fallback",
                    "tipo": type(exc).__name__,
                    "erro": str(exc),
                }
            },
        )
        return ToneResult(
            escalate=False,
            motivo=None,
            confidence=0.0,
            provider_efetivo=DEFAULT_TONE_MONITOR_PROVIDER,
        )


async def analyze_tone(
    message: str,
    recent_messages: list[str],
    strategy_provider: str,
    llm_client: LLMClient,
    external_client: Any,
) -> ToneResult:
    # O texto do OCR não é fala do cliente: um comprovante em caixa alta
    # disparava a heurística de maiúsculas e escalava a conversa (2026-11-07).
    message = message.split(MARCADOR_TEXTO_OCR, 1)[0].strip()
    if not message:
        return ToneResult(
            escalate=False,
            motivo=None,
            confidence=0.0,
            provider_efetivo=DEFAULT_TONE_MONITOR_PROVIDER,
        )
    sinal = _match_heuristic_signal(message)
    if sinal is not None:
        return ToneResult(
            escalate=True,
            motivo=sinal,
            confidence=1.0,
            provider_efetivo=DEFAULT_TONE_MONITOR_PROVIDER,
        )

    if _e_confirmacao_curta(message):
        return ToneResult(
            escalate=False,
            motivo=None,
            confidence=0.0,
            provider_efetivo=DEFAULT_TONE_MONITOR_PROVIDER,
        )

    if strategy_provider == "jev_openrouter":
        return await _analyze_with_jev(message, recent_messages, external_client)

    return await _analyze_with_llm(message, recent_messages, llm_client)


# MVP: estado em memória por processo, mesmo padrão de
# app.router.scheduling.booking_slots —
# perdido em restart do processo, sem mecanismo de "des-escalar" (decisão
# aceita da spec §2).
_conversas_escaladas: set[str] = set()


def marcar_escalada(conversation_id: str) -> None:
    _conversas_escaladas.add(conversation_id)


def ja_escalada(conversation_id: str) -> bool:
    return conversation_id in _conversas_escaladas


def reset_escalated_conversations() -> None:
    """Limpa o estado em memória — usado pelos testes para isolar casos."""
    _conversas_escaladas.clear()


# MVP: truncamento fixo, sem limite configurável — spec §5 pede "mensagem
# truncada se necessário" sem definir um tamanho; 2000 chars preserva
# contexto suficiente pra revisão humana sem deixar a coluna sem teto
# (achado na revisão final).
_MENSAGEM_MAX_CHARS = 2000


async def criar_escalonamento(
    session: AsyncSession,
    *,
    conversation_id: str,
    mensagem: str,
    motivo: str | None,
    confianca: float,
    provider_efetivo: str,
) -> TomEscalonamento:
    registro = TomEscalonamento(
        conversation_id=conversation_id,
        mensagem=mensagem[:_MENSAGEM_MAX_CHARS],
        motivo=motivo,
        confianca=confianca,
        provider_efetivo=provider_efetivo,
    )
    session.add(registro)
    await session.commit()
    await session.refresh(registro)
    return registro


async def listar_escalonamentos(session: AsyncSession, limit: int = 100) -> list[TomEscalonamento]:
    result = await session.execute(
        select(TomEscalonamento).order_by(TomEscalonamento.criado_em.desc()).limit(limit)
    )
    return list(result.scalars().all())
