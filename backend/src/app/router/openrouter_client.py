import asyncio
import base64
import json
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.ocr.image_processor import detect_image_format
from app.router.classifier import DOMAIN_CRITERIA
from app.router.llm_client import LLMResponse, LLMStreamChunk, VisionModelIndisponivelError

__all__ = ["OpenRouterClient", "VisionModelIndisponivelError", "VisionResult"]

_VALID_DOMAINS = {"vendas", "suporte", "atendimento", "agendamento", "fora_escopo"}

# MVP: status transitórios (limite de taxa / instabilidade do provedor) do
# modelo de visão ganham algumas tentativas com backoff curto antes de
# desistir — modelos `:free` do OpenRouter compartilham um pool com rate
# limit apertado e picos de 429 são comuns mesmo com a chamada correta.
_VISION_RETRY_STATUS = {429, 500, 502, 503, 504}
_VISION_RETRY_DELAYS_S = (0.5, 1.5)


class VisionResult(str):
    """Subclasse de str que preserva o texto retornado e carrega telemetria de tokens e custos."""

    content: str
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    cost_prompt_usd: float
    cost_completion_usd: float
    estimated_cost_usd: float
    model_name: str | None

    def __new__(
        cls,
        content: str,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
        total_tokens: int | None = None,
        cost_prompt_usd: float = 0.0,
        cost_completion_usd: float = 0.0,
        estimated_cost_usd: float = 0.0,
        model_name: str | None = None,
    ):
        obj = super().__new__(cls, content)
        obj.content = content
        obj.prompt_tokens = prompt_tokens
        obj.completion_tokens = completion_tokens
        obj.total_tokens = total_tokens
        obj.cost_prompt_usd = cost_prompt_usd
        obj.cost_completion_usd = cost_completion_usd
        obj.estimated_cost_usd = estimated_cost_usd
        obj.model_name = model_name
        return obj


class OpenRouterClient:
    """Cliente para o backend externo via OpenRouter (docs/ARCHITECTURE.md §2).

    Diferente do Ollama, a API do OpenRouter não devolve breakdown de
    load/eval duration — total_duration_ms é medido no lado do cliente,
    conforme a metodologia de docs/EVALUATION.md #3. `is_model_ready`
    sempre devolve `True` — não existe conceito de "modelo descarregado"
    numa API externa (ver
    docs/superpowers/specs/2026-09-17-chat-streaming-sse-design.md).
    """

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout_s: float = 30.0,
        price_per_1k_input_tokens: float = 0.0,
        price_per_1k_output_tokens: float = 0.0,
        client: httpx.AsyncClient | None = None,
        vision_model: str = "",
        price_per_1k_vision_input_tokens: float = 0.0,
        price_per_1k_vision_output_tokens: float = 0.0,
        jev_model: str = "",
        jev_timeout_s: float = 10.0,
        extra_body: dict[str, Any] | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._timeout_s = timeout_s
        self._price_in = price_per_1k_input_tokens
        self._price_out = price_per_1k_output_tokens
        self._price_vision_in = price_per_1k_vision_input_tokens
        self._price_vision_out = price_per_1k_vision_output_tokens
        self._client = client or httpx.AsyncClient()
        # Modelo multimodal usado só no fluxo de identificação de imagem
        # (R6, Fase 3) — separado do modelo de texto (`_model`), ajustável em
        # runtime. Vazio = fallback externo de visão desligado.
        self._vision_model = vision_model
        # Modelo do classificador estruturado TypeSafe Jev (R3, Fase 1,
        # além do MVP — ver docs/ARCHITECTURE.md §5).
        # MVP: nome do modelo só configurável via env/restart (JEV_MODEL_NAME),
        # diferente de `vision_model` acima, que é editável em runtime pelo
        # admin — não há caso de uso que justifique trocar o modelo do Jev
        # sem redeploy. Vazio = provedor "jev_openrouter" no admin fica sem
        # efeito prático (classify_intent_jev levanta erro, capturado pelo
        # fallback gracioso do classificador).
        self._jev_model = jev_model
        # Orçamento de timeout PRÓPRIO do Jev (achado da revisão final):
        # compartilhar `timeout_s`/`external_llm_timeout_s` (30s default, do
        # LLM de chat) faria uma chamada travada ao Jev — um modelo "System
        # One" anunciado como rápido, sub-segundo — custar até 30s ao
        # visitante antes do fallback gracioso disparar. Não editável em
        # runtime pelo admin (mesmo padrão de `jev_model`, só `JEV_TIMEOUT_S`
        # via env/restart).
        self._jev_timeout_s = jev_timeout_s
        # Campos extras do corpo de `generate` (ex.: `provider` fixo, `reasoning` desligado).
        # Só o benchmark de candidatos externos usa; produção passa None. Nunca sobrescreve
        # `model` nem `messages`.
        self._extra_body = extra_body or {}

    @property
    def model(self) -> str:
        return self._model

    @model.setter
    def model(self, value: str) -> None:
        self._model = value

    @property
    def timeout_s(self) -> float:
        return self._timeout_s

    @timeout_s.setter
    def timeout_s(self, value: float) -> None:
        self._timeout_s = value

    @property
    def vision_model(self) -> str:
        return self._vision_model

    @vision_model.setter
    def vision_model(self, value: str) -> None:
        self._vision_model = value

    async def is_model_ready(self) -> bool:
        return True

    def _custo_detalhado(
        self, prompt_tokens: int | None, completion_tokens: int | None
    ) -> tuple[float, float, float]:
        cost_prompt = (prompt_tokens / 1000.0 * self._price_in) if prompt_tokens else 0.0
        cost_completion = (
            (completion_tokens / 1000.0 * self._price_out) if completion_tokens else 0.0
        )
        return cost_prompt, cost_completion, cost_prompt + cost_completion

    def _custo_detalhado_visao(
        self, prompt_tokens: int | None, completion_tokens: int | None
    ) -> tuple[float, float, float]:
        if self._price_vision_in > 0 or self._price_vision_out > 0:
            price_in = self._price_vision_in
            price_out = self._price_vision_out
        elif ":free" in (self._vision_model or ""):
            price_in = 0.0
            price_out = 0.0
        else:
            price_in = self._price_in
            price_out = self._price_out

        cost_prompt = (prompt_tokens / 1000.0 * price_in) if prompt_tokens else 0.0
        cost_completion = (completion_tokens / 1000.0 * price_out) if completion_tokens else 0.0
        return cost_prompt, cost_completion, cost_prompt + cost_completion

    def _custo(self, prompt_tokens: int | None, completion_tokens: int | None) -> float:
        _, _, cost_total = self._custo_detalhado(prompt_tokens, completion_tokens)
        return cost_total

    async def generate(self, prompt: str) -> LLMResponse:
        started_at = time.monotonic()
        response = await self._client.post(
            f"{self._base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self._api_key}"},
            json={
                **self._extra_body,
                "model": self._model,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=self._timeout_s,
        )
        response.raise_for_status()
        elapsed_ms = (time.monotonic() - started_at) * 1000
        data = response.json()
        usage = data.get("usage", {})
        prompt_tokens = usage.get("prompt_tokens")
        completion_tokens = usage.get("completion_tokens")
        cost_prompt, cost_completion, cost_total = self._custo_detalhado(
            prompt_tokens, completion_tokens
        )

        # MVP: assume o formato bem-formado da resposta do OpenRouter — sem
        # checagem defensiva contra `choices` vazio/ausente (um payload
        # malformado vira KeyError/IndexError, tratado pelo orchestrator como
        # falha do backend externo).
        return LLMResponse(
            text=data["choices"][0]["message"]["content"],
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_duration_ms=elapsed_ms,
            load_duration_ms=None,
            prompt_eval_duration_ms=None,
            eval_duration_ms=None,
            cost_prompt_usd=cost_prompt,
            cost_completion_usd=cost_completion,
            estimated_cost_usd=cost_total,
            model_name=self._model,
        )

    async def describe_image(self, image_bytes: bytes, prompt: str) -> str:
        """Envia uma imagem + prompt a um modelo de visão e devolve o texto cru.

        Usado pelo motor de identificação de produto (R6, Fase 3). A imagem
        vai como data URI base64 no formato multimodal OpenAI-compatible
        (`image_url`). Levanta `VisionModelIndisponivelError` se o modelo de
        visão não estiver configurado ou a chamada falhar — o chamador trata
        isso como "não identificado", sem escalar erro ao usuário.
        """
        if not self._vision_model:
            raise VisionModelIndisponivelError("EXTERNAL_VISION_MODEL_NAME não configurado.")

        fmt = detect_image_format(image_bytes)
        if fmt is None:
            raise VisionModelIndisponivelError("Formato de imagem não reconhecido.")
        mime = f"image/{fmt.lower()}"
        b64 = base64.b64encode(image_bytes).decode("ascii")
        data_uri = f"data:{mime};base64,{b64}"

        payload = self._payload_visao(prompt, data_uri)

        last_exc: Exception = VisionModelIndisponivelError("Falha desconhecida na visão externa.")
        for delay in (0.0, *_VISION_RETRY_DELAYS_S):
            if delay:
                await asyncio.sleep(delay)
            try:
                response = await self._client.post(
                    f"{self._base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json=payload,
                    timeout=self._timeout_s,
                )
                response.raise_for_status()
                return self._resultado_visao(response.json(), prompt)
            except httpx.HTTPStatusError as exc:
                last_exc = exc
                if exc.response.status_code not in _VISION_RETRY_STATUS:
                    raise VisionModelIndisponivelError(str(exc)) from exc
                continue
            except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
                raise VisionModelIndisponivelError(str(exc)) from exc

        raise VisionModelIndisponivelError(str(last_exc)) from last_exc

    def _payload_visao(self, prompt: str, data_uri: str) -> dict[str, Any]:
        return {
            "model": self._vision_model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": data_uri}},
                    ],
                }
            ],
        }

    @staticmethod
    def _tokens_visao(usage: dict[str, Any], prompt: str, content: str) -> tuple[int, int, int]:
        usage = usage or {}
        reported_prompt = usage.get("prompt_tokens")
        reported_completion = usage.get("completion_tokens")
        total_tokens = usage.get("total_tokens")
        if total_tokens is None:
            total_tokens = (reported_prompt or 0) + (reported_completion or 0)

        # Fallback de estimativa caso o provedor omita usage (ex.: certos modelos gratuitos)
        prompt_tokens = reported_prompt or max(1, len(prompt) // 4) + 500
        completion_tokens = reported_completion or max(1, len(content) // 4)
        total_tokens = total_tokens or prompt_tokens + completion_tokens
        return prompt_tokens, completion_tokens, total_tokens

    def _resultado_visao(self, data: Any, prompt: str) -> VisionResult:
        content = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {}) if isinstance(data, dict) else {}
        prompt_tokens, completion_tokens, total_tokens = self._tokens_visao(usage, prompt, content)

        cost_prompt, cost_completion, cost_total = self._custo_detalhado_visao(
            prompt_tokens, completion_tokens
        )
        return VisionResult(
            content=content,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cost_prompt_usd=cost_prompt,
            cost_completion_usd=cost_completion,
            estimated_cost_usd=cost_total,
            model_name=self._vision_model,
        )

    async def generate_stream(self, prompt: str) -> AsyncIterator[LLMStreamChunk]:
        """`stream: true` no formato OpenAI-compatible — a resposta já vem
        em SSE (`data: {...}\\n\\n`, terminando em `data: [DONE]\\n\\n`).
        `stream_options.include_usage` faz o penúltimo chunk (antes de
        `[DONE]`) trazer `usage` com a contagem de tokens, usada pro chunk
        final (`done=True`) com custo estimado.

        # MVP: o OpenRouter agrega vários provedores — nem todos respeitam
        # `include_usage` de forma consistente. Se o stream terminar sem
        # nenhum chunk trazer `usage`, sintetiza um chunk final "vazio"
        # (só com `total_duration_ms` medido no cliente) em vez de nunca
        # emitir `done=True` — o orchestrator depende de sempre receber um
        # chunk final para fechar a resposta.
        """
        started_at = time.monotonic()
        chunk_final_emitido = False
        async with self._client.stream(
            "POST",
            f"{self._base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self._api_key}"},
            json={
                "model": self._model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": True,
                "stream_options": {"include_usage": True},
            },
            timeout=None,
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.startswith("data:"):
                    continue
                raw = line[len("data:") :].strip()
                if raw == "[DONE]":
                    break
                data = json.loads(raw)
                texto = self._texto_do_delta(data)
                if texto:
                    yield LLMStreamChunk(text=texto)
                usage = data.get("usage")
                if usage:
                    chunk_final_emitido = True
                    yield self._chunk_final(usage, started_at)

        if not chunk_final_emitido:
            yield LLMStreamChunk(
                done=True,
                total_duration_ms=(time.monotonic() - started_at) * 1000,
                cost_prompt_usd=0.0,
                cost_completion_usd=0.0,
                estimated_cost_usd=0.0,
                model_name=self._model,
            )

    @staticmethod
    def _texto_do_delta(data: dict[str, Any]) -> str:
        # MVP: `choices` pode vir PRESENTE mas VAZIO (ex.: o chunk de
        # `usage` com `stream_options.include_usage=true` costuma vir
        # como `{"choices": [], "usage": {...}}`) — `.get("choices",
        # [{}])` só cobre a chave ausente, não a lista vazia, então
        # `or [{}]` é necessário para não estourar IndexError.
        choices = data.get("choices") or [{}]
        delta = choices[0].get("delta") or {}
        return delta.get("content") or ""

    def _chunk_final(self, usage: dict[str, Any], started_at: float) -> LLMStreamChunk:
        elapsed_ms = (time.monotonic() - started_at) * 1000
        prompt_tokens = usage.get("prompt_tokens")
        completion_tokens = usage.get("completion_tokens")
        cost_prompt, cost_completion, cost_total = self._custo_detalhado(
            prompt_tokens, completion_tokens
        )
        return LLMStreamChunk(
            done=True,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_duration_ms=elapsed_ms,
            cost_prompt_usd=cost_prompt,
            cost_completion_usd=cost_completion,
            estimated_cost_usd=cost_total,
            model_name=self._model,
        )

    async def _perguntar_systemone_jev(
        self,
        message: str,
        recent_messages: list[str] | None,
        question_key: str,
        question: dict,
    ) -> tuple[dict, dict[str, Any] | None]:
        """Faz uma pergunta tipada via TypeSafe Jev, endpoint dedicado do
        OpenRouter (`/systemone`, não `/chat/completions`) — devolve a
        decisão tipada (`answers[question_key]`) e, junto, os metadados de
        uso da resposta (`model`/`usage.input_tokens`/`usage.output_tokens`/
        `usage.cost`, ou `None` quando a resposta não trouxer `usage` —
        achado de 2026-10-08: até aqui esses campos existiam na resposta
        real e eram descartados, zerando qualquer métrica de uso do Jev).
        Compartilhado por `classify_intent_jev` (pergunta `choice`) e
        `classify_tone_jev` (pergunta `noul`, R8) — acha review
        (2026-09-24): as duas duplicavam a mesma chamada HTTP.
        """
        if not self._jev_model:
            raise ValueError("jev_model não configurado (JEV_MODEL_NAME).")

        contexto = "\n".join(recent_messages) if recent_messages else "(nenhum)"
        response = await self._client.post(
            f"{self._base_url}/systemone",
            headers={"Authorization": f"Bearer {self._api_key}"},
            json={
                "model": self._jev_model,
                "state": f"Contexto prévio:\n{contexto}\n\nMensagem: {message}",
                "questions": {question_key: question},
            },
            timeout=self._jev_timeout_s,
        )
        response.raise_for_status()
        data = response.json()
        usage_raw = data.get("usage")
        usage_info = (
            {
                "model": data.get("model"),
                "input_tokens": usage_raw.get("input_tokens"),
                "output_tokens": usage_raw.get("output_tokens"),
                "cost": usage_raw.get("cost"),
            }
            if isinstance(usage_raw, dict)
            else None
        )
        return data["answers"][question_key], usage_info

    async def classify_intent_jev(
        self, message: str, recent_messages: list[str] | None = None
    ) -> tuple[str, float, dict[str, Any] | None]:
        """Classifica o domínio via TypeSafe Jev — ver `_perguntar_systemone_jev`."""
        answer, usage_info = await self._perguntar_systemone_jev(
            message,
            recent_messages,
            "dominio",
            {
                "type": "choice",
                "instructions": (
                    "Classifique a mensagem do cliente em um dos domínios de atendimento."
                ),
                "criteria": DOMAIN_CRITERIA,
            },
        )
        choice = str(answer.get("choice", "fora_escopo")).lower().strip()
        confidence = float(answer.get("confidence", 0.5))
        if choice not in _VALID_DOMAINS:
            choice = "fora_escopo"
        return choice, confidence, usage_info

    async def classify_tone_jev(
        self, message: str, recent_messages: list[str] | None = None
    ) -> tuple[bool, float, dict[str, Any] | None]:
        """Avalia urgência/insatisfação via TypeSafe Jev (R8, Fase 4B) —
        mesmo endpoint dedicado de `classify_intent_jev` (`/systemone`), mas
        com uma pergunta do tipo `noul` (sim/não com probabilidade
        calibrada) em vez de `choice` — ver
        docs/superpowers/specs/2026-09-23-monitor-de-tom-design.md §3.2.
        """
        answer, usage_info = await self._perguntar_systemone_jev(
            message,
            recent_messages,
            "escalar",
            {
                "type": "noul",
                "instructions": (
                    "O cliente está demonstrando urgência ou insatisfação forte "
                    "que justifique transferência para atendimento humano?"
                ),
                "criteria": {
                    "true": (
                        "Mensagem com tom de urgência, raiva, ameaça de "
                        "cancelamento/processo, ou insatisfação explícita e forte."
                    ),
                    "false": (
                        "Tom neutro ou normal de atendimento, mesmo com dúvida ou reclamação leve."
                    ),
                },
            },
        )
        # Achado no code-review (2026-09-24): sem `.get()` defensivo (ao
        # contrário do irmão `classify_intent_jev` acima), uma resposta sem
        # a chave "noul" levantava KeyError cru em vez de degradar — o
        # chamador (`tone_monitor._analyze_with_jev`) captura qualquer
        # exceção e já degrada com segurança, mas o default aqui evita
        # depender só disso. Default `0.0` (não escala) é o lado seguro,
        # mesmo espírito de `_classify_heuristic_fallback`.
        noul = float(answer.get("noul", 0.0))
        return noul >= 0.5, noul, usage_info
