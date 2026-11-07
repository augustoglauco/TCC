import json
import logging
import re
import unicodedata
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ValidationError

from app.background_tasks import spawn_background_task
from app.models.runtime_settings import DEFAULT_INTENT_ROUTER_PROVIDER
from app.router.llm_client import LLMClient
from app.services.ai_usage import registrar_uso_ia

logger = logging.getLogger(__name__)

Domain = Literal["vendas", "suporte", "atendimento", "agendamento", "fora_escopo"]
Complexity = Literal["baixa", "alta"]


# Rótulo próprio para quando o Jev falha e só as palavras-chave decidiram: não
# pode ser "heuristica_llm" (nenhum LLM roda nesse caminho), senão a falha do Jev
# se mistura com o modo híbrido na comparação de provedores da Fase 10.
PROVIDER_FALLBACK_JEV = "heuristica_fallback_jev"


class IntentClassifierClient(Protocol):
    """Contrato mínimo que `external_client` precisa satisfazer quando
    `provider="jev_openrouter"` — documenta a interface duck-typed em vez de
    `Any` (achado da revisão final; sem `mypy` configurado neste projeto,
    isso é só documentação estática para quem lê/edita, não checagem em
    runtime — a guarda real continua sendo o `hasattr` em `_classify_with_jev`,
    que cobre o caso de o chamador passar um cliente sem o método)."""

    async def classify_intent_jev(
        self, message: str, recent_messages: list[str] | None = None
    ) -> tuple[str, float, dict[str, Any] | None]: ...


class ClassificationResult(BaseModel):
    domain: Domain
    complexity: Complexity
    confidence: float
    # Fix (revisão final, achado importante 1): qual provedor REALMENTE
    # produziu esta classificação — não confundir com o parâmetro `provider`
    # pedido pelo chamador em `classify()`. Quando o Jev falha,
    # `_classify_with_jev` degrada para `_classify_heuristic_fallback`, cujo
    # resultado tem `provider_efetivo="heuristica_fallback_jev"` mesmo que o chamador
    # tenha pedido `provider="jev_openrouter"` — é este campo, não o
    # parâmetro do chamador, que deve alimentar `RouterDecision.router_provider`
    # no orchestrator (ver docs/EVALUATION.md: comparação de acurácia/latência
    # entre provedores fica corrompida se uma resposta da heurística for
    # atribuída ao Jev).
    provider_efetivo: str = DEFAULT_INTENT_ROUTER_PROVIDER


# MVP: heurística simples de palavras-chave, sem NLP mais robusto — refinar
# contra o conjunto de teste de backend/eval/router_intents/ (docs/EVALUATION.md).
_DOMAIN_KEYWORDS: dict[Domain, list[str]] = {
    # "estoque"/"disponível" incluídos para alinhar a heurística ao
    # DOMAIN_CRITERIA["vendas"] abaixo (que já lista "estoque/disponibilidade"
    # como intenção de Vendas, R12/docs/ARCHITECTURE.md §6): sem eles, uma
    # pergunta genérica como "tem geradores no estoque?" não casava nenhuma
    # keyword de Vendas na estratégia heurística e caía em fora_escopo
    # (roteada ao externo, sem consultar o catálogo) — divergindo do
    # classificador LLM, que já a rotula como vendas.
    "vendas": [
        "orçamento",
        "comprar",
        "preço",
        "cotação",
        "produto",
        "estoque",
        "disponível",
        "desconto",
        "vende",
        "compatível",
        # Achado de 2026-11-07 (conjunto de banco, `eval/rag_banco/`): "Quanto
        # custa o Controlador iDAccess Biométrico…" casava só "biometria" (do
        # nome do produto) e o atalho mandava a pergunta de preço para suporte,
        # sem consultar o LLM. Com "custa"/"valor" a mensagem casa dois
        # domínios e vai ao classificador, o desenho documentado abaixo.
        "custa",
        "valor",
    ],
    "suporte": [
        "não funciona",
        "quebrado",
        "erro",
        "defeito",
        "problema",
        "não liga",
        "manutenção",
        "barulho",
        "resetar",
        "configurar",
        "biometria",
    ],
    "atendimento": [
        "nota fiscal",
        "troca",
        "devolução",
        "cancelamento",
        "reclamação",
        "reclamar",
        "compras",
        "comprei",
        "meus pedidos",
        "meu pedido",
        "pedidos",
        "histórico",
        "atraso",
    ],
    "agendamento": ["agendar", "visita", "marcar", "horário", "técnico"],
}

# MVP (Fase 1, revisitado conforme pendência registrada em docs/ROADMAP.md):
# os 12 termos acima ("desconto", "vende", "compatível", "não liga",
# "manutenção", "barulho", "resetar", "configurar", "biometria", "reclamar",
# "atraso", "técnico") foram adicionados a partir dos 19 erros reais de
# `backend/eval/router_intents/results.json` (rodada 2026-09-30) — cada um
# resolve um caso concreto de "0 domínios casados" (sinônimo fora da lista),
# nunca um caso de "2+ domínios casados" (esses continuam colapsando para
# `fora_escopo`/LLM de propósito: a mesma dupla de keywords tem o gabarito
# esperado em direções opostas em casos diferentes do dataset — ex. "defeito"
# + "comprei" é suporte no caso 19 mas "defeito" + "meu pedido" é atendimento
# no caso 29 — uma ordem de prioridade fixa acertaria um e erraria o outro, e
# pior: destravaria o atalho rápido da heurística e pularia a consulta ao LLM
# que hoje resolve esses casos corretamente em produção). Validado sem
# regressão contra as 40 mensagens rotuladas do piloto antes de aplicar (o
# conjunto vigente tem 311; ver `backend/eval/router_intents/README.md`).


def normalize(text: str) -> str:
    """Minúsculas sem diacríticos — usuário real escreve "nao funciona"/"preco"."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return decomposed.encode("ascii", "ignore").decode("ascii")


_DOMAIN_KEYWORDS_NORMALIZED: dict[Domain, list[str]] = {
    domain: [normalize(k) for k in keywords] for domain, keywords in _DOMAIN_KEYWORDS.items()
}

# Descrição de cada domínio, usada pelos dois classificadores LLM (o local,
# em `_CLASSIFIER_PROMPT_TEMPLATE`, e o TypeSafe Jev, como `criteria` da
# pergunta `choice` em `OpenRouterClient.classify_intent_jev`) — uma fonte só
# para os dois não divergirem. Compatibilidade e estoque ficam em vendas
# porque são intenções de Vendas do R12 (docs/ARCHITECTURE.md §6): sem isso,
# "o QTA-100 é compatível com o GD-30?" caía em suporte e o catálogo não era
# consultado (achado do teste local de 2026-09-25, cenário V4).
DOMAIN_CRITERIA: dict[Domain, str] = {
    "vendas": (
        "Interesse em comprar, orçamento, preço, cotação, estoque/disponibilidade, "
        "catálogo de produtos ou compatibilidade entre produtos quando o cliente "
        "já demonstra intenção de compra."
    ),
    "suporte": (
        "Produto com defeito, erro ou problema técnico já adquirido; também dúvida "
        "isolada de compatibilidade entre produtos, sem intenção de compra."
    ),
    "atendimento": (
        "Nota fiscal, troca, devolução, cancelamento, reclamação, "
        "compras já realizadas ou histórico de pedidos; também dúvidas genéricas "
        "sobre a empresa, como localização, horário de funcionamento e acesso ao site."
    ),
    "agendamento": (
        "Quer marcar uma visita/horário para conhecer o produto, conhecer a empresa, "
        "fazer manutenção no ambiente do cliente, receber um vendedor no ambiente do "
        "cliente ou comprar em uma unidade da empresa; remarcar, cancelar ou confirmar "
        "só se o cliente já tem visita agendada em seu nome."
    ),
    "fora_escopo": "Não se encaixa claramente em nenhuma opção acima.",
}

_COMPLEXITY_LENGTH_THRESHOLD = 280
# Quanto da última resposta do assistente entra no contexto do classificador.
_ULTIMA_RESPOSTA_MAX_CHARS = 600
_COMPLEXITY_QUESTION_MARK_THRESHOLD = 2

_CLASSIFIER_PROMPT_TEMPLATE = """\
Classifique a mensagem do cliente em UM dos domínios abaixo. Também avalie a \
complexidade da pergunta como "baixa" ou "alta". Considere o contexto recente \
da conversa ao decidir.

Domínios:
{dominios}

Contexto recente:
{contexto}

Mensagem atual: {mensagem}

Responda apenas com JSON no formato: \
{{"domain": "...", "complexity": "...", "confidence": 0.0}}"""


_DOMINIOS_FORMATADOS = "\n".join(
    f"- {dominio}: {descricao}" for dominio, descricao in DOMAIN_CRITERIA.items()
)


def _match_domain_by_keywords(message: str) -> Domain | None:
    normalized = normalize(message)
    matched = [
        domain
        for domain, keywords in _DOMAIN_KEYWORDS_NORMALIZED.items()
        if any(k in normalized for k in keywords)
    ]
    if len(matched) == 1:
        return matched[0]
    # MVP: qualquer ambiguidade (0 ou 2+ domínios) colapsa para o fallback
    # `fora_escopo`. Revisitar a ordem de prioridade entre domínios quando
    # o conjunto rotulado de `eval/router_intents/` existir (ver
    # docs/ROADMAP.md, Fase 1).
    #
    # Achado da revisão de 2026-10-04: a frase "escala ao modelo externo
    # (lado seguro)" descrevia o comportamento até 2026-10-03 — desde
    # `app.router.orchestrator.handle_message`, `fora_escopo` só escala ao
    # externo quando `complexity == "alta"`; mensagens curtas (a maioria)
    # vão ao modelo LOCAL com o playbook de cortesia (ver
    # `app.router.playbooks`), não só saudações como o nome do commit
    # sugere — `_heuristic_complexity` olha só tamanho/pontuação, não se a
    # mensagem é uma saudação de fato.
    return None


# Saudações/cortesias puras ("bom dia!", "olá", "obrigado"). Uma mensagem só
# conta como cortesia se TODAS as palavras estão neste conjunto fechado (e há
# no máximo `_CORTESIA_MAX_PALAVRAS`): "bom dia, quero um orçamento" não
# casa. Sem este atalho, o LLM local classificava "bom dia" em um domínio
# (ex.: atendimento), a busca RAG voltava vazia e o roteador escalava ao
# externo por `rag_vazio` (achado de 2026-10-13: 10 s de RAG + chamada externa
# para um cumprimento). Confirmações curtas ("sim", "ok") ficam de fora de
# propósito: dependem do contexto (oferta do assistente).
# MVP: lista fixa em pt-BR, sem NLP.
# Palavras que ancoram a cortesia (ao menos uma é obrigatória) e palavras de
# apoio ("bom DIA", "tudo BEM", "muito obrigado") que só valem junto de uma.
_CORTESIA_ANCORAS = frozenset(
    {
        "bom",
        "boa",
        "tudo",
        "ola",
        "oi",
        "oie",
        "opa",
        "eai",
        "hey",
        "hello",
        "hi",
        "obrigado",
        "obrigada",
        "obg",
        "brigado",
        "brigada",
        "valeu",
        "agradeco",
    }
)
_CORTESIA_APOIO = frozenset(
    {
        "dia",
        "tarde",
        "noite",
        "ai",
        "bem",
        "bom",
        "como",
        "vai",
        "voce",
        "vc",
        "td",
        "e",
        "muito",
        "demais",
    }
)
_CORTESIA_MAX_PALAVRAS = 6


def _is_cortesia(message: str) -> bool:
    palavras = re.findall(r"[a-z]+", normalize(message))
    if not palavras or len(palavras) > _CORTESIA_MAX_PALAVRAS:
        return False
    return any(p in _CORTESIA_ANCORAS for p in palavras) and all(
        p in _CORTESIA_ANCORAS or p in _CORTESIA_APOIO for p in palavras
    )


def _heuristic_complexity(message: str) -> Complexity:
    if len(message) > _COMPLEXITY_LENGTH_THRESHOLD:
        return "alta"
    if message.count("?") >= _COMPLEXITY_QUESTION_MARK_THRESHOLD:
        return "alta"
    return "baixa"


def _classify_heuristic_fallback(
    message: str,
    recent_messages: list[str],
    provider_efetivo: str = "heuristica",
) -> ClassificationResult:
    # MVP: histórico simples (lista de strings), sem distinguir papel
    # usuário/assistente — suficiente para resolver confirmações curtas a
    # ofertas do próprio assistente; refinar quando a memória da Fase 6
    # existir.
    combined = " ".join([*recent_messages, message])
    domain = _match_domain_by_keywords(combined) or "fora_escopo"
    return ClassificationResult(
        domain=domain,
        complexity=_heuristic_complexity(message),
        confidence=0.3,
        provider_efetivo=provider_efetivo,
    )


# MVP: alguns modelos locais (ex.: gemma) envolvem o JSON pedido em um bloco
# de código markdown mesmo quando instruídos a responder só com JSON. Isso só
# remove um fence que envolve a resposta inteira — não tenta extrair JSON em
# meio a texto livre; sem esse tratamento, `json.loads` falhava e a
# classificação correta do LLM era descartada silenciosamente para a
# heurística (ver `_classify_with_llm`).
_CODE_FENCE_RE = re.compile(r"^```(?:\w+)?\s*\n?(.*?)\n?```$", re.DOTALL)


def strip_code_fence(text: str) -> str:
    stripped = text.strip()
    match = _CODE_FENCE_RE.match(stripped)
    return match.group(1) if match else stripped


def _parse_llm_classification(
    raw_text: str, provider_efetivo: str = "heuristica_llm"
) -> ClassificationResult:
    parsed = json.loads(strip_code_fence(raw_text))
    return ClassificationResult(**parsed, provider_efetivo=provider_efetivo)


def _contexto_com_ultima_resposta(
    recent_messages: list[str], ultima_resposta: str | None
) -> list[str]:
    # A última resposta do assistente diz de que se está falando ("possui
    # detalhes?" depois de "Identifiquei: Rádio …" é vendas, não fora_escopo;
    # teste no navegador de 2026-09-28). Só para os classificadores LLM: na
    # heurística, palavras da resposta (ex.: a oferta de "visita") casariam
    # com o domínio errado.
    if not ultima_resposta:
        return recent_messages
    return [*recent_messages, f"Assistente: {ultima_resposta[:_ULTIMA_RESPOSTA_MAX_CHARS]}"]


async def _classify_with_llm(
    message: str,
    recent_messages: list[str],
    llm_client: LLMClient,
    ultima_resposta: str | None = None,
    provider_efetivo: str = "heuristica_llm",
) -> ClassificationResult:
    contexto_llm = _contexto_com_ultima_resposta(recent_messages, ultima_resposta)
    contexto = "\n".join(contexto_llm) if contexto_llm else "(nenhum)"
    prompt = _CLASSIFIER_PROMPT_TEMPLATE.format(
        dominios=_DOMINIOS_FORMATADOS, contexto=contexto, mensagem=message
    )

    # A chamada de rede fica FORA do try/except abaixo de propósito: qualquer
    # exceção dela é falha de infraestrutura do backend local (inclusive o
    # ValidationError que o OllamaClient levanta com payload malformado) e
    # deve propagar para o orchestrator virar LocalBackendIndisponivelError,
    # nunca degradar em silêncio para a heurística (spec §2.4).
    response = await llm_client.generate(prompt)
    spawn_background_task(
        registrar_uso_ia(
            origem="chat",
            ambiente="interno",
            modelo=response.model_name or "desconhecido",
            operacao="classificacao_heuristica_llm",
            tokens_entrada=response.prompt_tokens,
            tokens_saida=response.completion_tokens,
            custo_usd=response.estimated_cost_usd,
            referencia_id=None,
            session=None,
            session_factory=None,
            commit=False,
        )
    )

    try:
        return _parse_llm_classification(response.text, provider_efetivo=provider_efetivo)
    except (json.JSONDecodeError, ValidationError, TypeError):  # fmt: skip
        # O LLM respondeu, mas o conteúdo não é JSON de classificação válido:
        # aí sim cai para a heurística só nesta requisição (spec §2.2).
        return _classify_heuristic_fallback(
            message, recent_messages, provider_efetivo=provider_efetivo
        )


async def _classify_with_jev(
    message: str,
    recent_messages: list[str],
    external_client: IntentClassifierClient | None,
    ultima_resposta: str | None = None,
) -> ClassificationResult:
    try:
        if external_client is None or not hasattr(external_client, "classify_intent_jev"):
            raise ValueError("external_client inválido para Jev")
        domain, confidence, usage_info = await external_client.classify_intent_jev(
            message, _contexto_com_ultima_resposta(recent_messages, ultima_resposta)
        )
        usage_info = usage_info or {}
        spawn_background_task(
            registrar_uso_ia(
                origem="chat",
                ambiente="externo",
                modelo=usage_info.get("model") or "jev",
                operacao="classificacao_jev",
                tokens_entrada=usage_info.get("input_tokens"),
                tokens_saida=usage_info.get("output_tokens"),
                custo_usd=usage_info.get("cost"),
                referencia_id=None,
                session=None,
                session_factory=None,
                commit=False,
            )
        )
        return ClassificationResult(
            domain=domain,
            complexity=_heuristic_complexity(message),
            confidence=confidence,
            provider_efetivo="jev_openrouter",
        )
    except Exception as exc:
        # MVP: qualquer falha do provedor Jev (timeout, cliente ausente,
        # resposta malformada) degrada silenciosamente para a heurística
        # local — nunca deve derrubar a requisição de chat.
        logger.warning(
            "jev_classificacao_falhou_fallback_heuristica",
            extra={
                "router": {
                    "event": "jev_falha_fallback",
                    "erro": str(exc),
                }
            },
        )
        return _classify_heuristic_fallback(
            message, recent_messages, provider_efetivo=PROVIDER_FALLBACK_JEV
        )


def _classify_por_palavras_chave(
    message: str, provider_efetivo: str
) -> ClassificationResult | None:
    domain = _match_domain_by_keywords(message)
    if domain is None:
        return None
    return ClassificationResult(
        domain=domain,
        complexity=_heuristic_complexity(message),
        confidence=0.6,
        provider_efetivo=provider_efetivo,
    )


def _avisar_provider_desconhecido(provider: str) -> None:
    logger.warning(
        "classify_provider_desconhecido",
        extra={
            "router": {
                "event": "classify_provider_desconhecido",
                "provider": provider,
            }
        },
    )


async def _classify_heuristica_llm(
    message: str,
    recent_messages: list[str],
    strategy: str,
    llm_client: LLMClient | None,
    provider: str,
    ultima_resposta: str | None,
) -> ClassificationResult:
    if provider != "heuristica_llm" and strategy != "llm":
        _avisar_provider_desconhecido(provider)

    # Atalho rápido por palavras-chave
    atalho = _classify_por_palavras_chave(message, "heuristica_llm")
    if atalho is not None:
        return atalho

    # Chamadas legadas que passam explicitamente strategy="heuristic"
    if strategy == "heuristic":
        return _classify_heuristic_fallback(
            message, recent_messages, provider_efetivo="heuristica_llm"
        )

    if llm_client is None:
        raise ValueError("llm_client é obrigatório quando strategy='llm'")

    return await _classify_with_llm(
        message,
        recent_messages,
        llm_client,
        ultima_resposta=ultima_resposta,
        provider_efetivo="heuristica_llm",
    )


async def classify(
    message: str,
    recent_messages: list[str] | None = None,
    strategy: str = "heuristic",
    llm_client: LLMClient | None = None,
    provider: str = DEFAULT_INTENT_ROUTER_PROVIDER,
    external_client: IntentClassifierClient | None = None,
    ultima_resposta: str | None = None,
) -> ClassificationResult:
    recent_messages = recent_messages or []

    # Saudação/cortesia pura: resolve sem LLM (local ou Jev) e sem RAG — o
    # orchestrator trata `fora_escopo` + `baixa` como local (playbook de
    # cortesia), nunca escalando por `rag_vazio`.
    if _is_cortesia(message):
        return ClassificationResult(
            domain="fora_escopo",
            complexity="baixa",
            confidence=1.0,
            provider_efetivo="regras",
        )

    if provider == "jev_openrouter":
        return await _classify_with_jev(message, recent_messages, external_client, ultima_resposta)

    # 1. Modo Heurística Pura (provider="heuristica")
    if provider == "heuristica":
        return _classify_por_palavras_chave(message, "heuristica") or _classify_heuristic_fallback(
            message, recent_messages, provider_efetivo="heuristica"
        )

    # 2. Modo Heurística + LLM Local (provider="heuristica_llm" ou legado com strategy)
    return await _classify_heuristica_llm(
        message, recent_messages, strategy, llm_client, provider, ultima_resposta
    )
