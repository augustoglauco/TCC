"""Executor do conjunto de banco (R12, Fase 10).

Manda cada pergunta de `dataset.json` ao chat de produção
(`POST /api/chat/messages`, uma conversa nova por pergunta) e confere a resposta
final contra o gabarito exato do caso. Sem LLM-as-judge: o gabarito sai das
linhas de `produtos`/`produto_estoque` e a pontuação é determinística.

    cd backend
    .venv/bin/python eval/rag_banco/run_eval.py                  # as 80
    .venv/bin/python eval/rag_banco/run_eval.py --limite 5       # fumaça
    .venv/bin/python eval/rag_banco/run_eval.py --retomar        # continua

Exige o backend no ar (`./g.sh`), com o modelo local e o catálogo da nova
ingestão. Cada caso cria uma conversa `eval-banco-<id>-<ts>`; apague-as depois
(ver `README.md`). Resultado em `results.json`.
"""

import json
import re
import statistics
import sys
import unicodedata
import urllib.request
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

BASE_DIR = Path(__file__).parent
DATASET = BASE_DIR / "dataset.json"
SAIDA_PADRAO = BASE_DIR / "results.json"
URL_PADRAO = "http://localhost:8000/api/chat/messages"
TIMEOUT_S = 300
_NUMERO_RE = re.compile(r"\d[\d.]*(?:,\d+)?")
_NEGATIVA_RE = re.compile(r"\b(n[aã]o|sem|zero|nenhum|nenhuma|esgotad\w*|indispon\w*)\b", re.I)
_VEREDITO_RE = re.compile(r"\b(sim|n[aã]o)\b", re.I)
_Z95 = 1.96


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[\s\-_]+", "", sem_acento.lower())


def numeros_do_texto(texto: str) -> set[Decimal]:
    """Todos os números do texto, no formato brasileiro ("1.220,67") ou simples."""
    achados: set[Decimal] = set()
    for bruto in _NUMERO_RE.findall(texto):
        limpo = bruto.rstrip(".")
        if "," in limpo:
            limpo = limpo.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"\d{1,3}(\.\d{3})+", limpo):
            limpo = limpo.replace(".", "")
        try:
            achados.add(Decimal(limpo))
        except InvalidOperation:
            continue
    return achados


def _tem_numero(numeros: set[Decimal], valor: int | str | Decimal) -> bool:
    return Decimal(str(valor)) in numeros


def _acerta_preco(resposta: str, bruto: dict) -> bool:
    return _tem_numero(numeros_do_texto(resposta), bruto["preco"])


def _acerta_estoque_total(resposta: str, bruto: dict) -> bool:
    total = bruto["estoque_total"]
    if total == 0:
        return bool(_NEGATIVA_RE.search(resposta)) or _tem_numero(numeros_do_texto(resposta), 0)
    return _tem_numero(numeros_do_texto(resposta), total)


def _acerta_estoque_cd(resposta: str, bruto: dict) -> bool:
    if _normalizar(bruto["centro_distribuicao"]) not in _normalizar(resposta):
        return False
    quantidade = bruto["quantidade"]
    if quantidade == 0:
        return bool(_NEGATIVA_RE.search(resposta)) or _tem_numero(numeros_do_texto(resposta), 0)
    return _tem_numero(numeros_do_texto(resposta), quantidade)


def _acerta_comparacao(resposta: str, bruto: dict, caso: dict) -> bool:
    numeros = numeros_do_texto(resposta)
    if not (_tem_numero(numeros, bruto["preco_a"]) and _tem_numero(numeros, bruto["preco_b"])):
        return False
    veredito = _VEREDITO_RE.search(resposta)
    if veredito is None:
        return False
    esperado_sim = caso["resposta_esperada"].startswith("Sim")
    return (veredito.group(1).lower() == "sim") == esperado_sim


def _sku(nome: str) -> str | None:
    achado = re.search(r"\(([^()]+)\)\s*$", nome)
    return achado.group(1) if achado else None


def _nome_sem_sku(nome: str) -> str:
    return re.sub(r"\s*\([^()]+\)\s*$", "", nome)


def _acerta_categoria(resposta: str, bruto: dict) -> bool:
    texto = _normalizar(resposta)
    for nome in bruto["produtos"]:
        sku = _sku(nome)
        citado = _normalizar(_nome_sem_sku(nome)) in texto
        if not citado and not (sku and _normalizar(sku) in texto):
            return False
    return True


def pontuar(caso: dict, resposta: str) -> bool:
    """Acerto exato do caso contra a resposta final do chat."""
    bruto = caso["gabarito_bruto"]
    tipo = caso["tipo"]
    if tipo == "preco":
        return _acerta_preco(resposta, bruto)
    if tipo == "estoque_total":
        return _acerta_estoque_total(resposta, bruto)
    if tipo == "estoque_cd":
        return _acerta_estoque_cd(resposta, bruto)
    if tipo == "comparacao_preco":
        return _acerta_comparacao(resposta, bruto, caso)
    if tipo == "categoria":
        return _acerta_categoria(resposta, bruto)
    raise ValueError(f"tipo desconhecido: {tipo}")


def wilson(acertos: int, total: int) -> dict:
    if total <= 0:
        return {"acertos": 0, "total": 0, "taxa": 0.0, "ic_inf": 0.0, "ic_sup": 0.0}
    p = acertos / total
    z2 = _Z95**2
    centro = (p + z2 / (2 * total)) / (1 + z2 / total)
    margem = (_Z95 * (p * (1 - p) / total + z2 / (4 * total**2)) ** 0.5) / (1 + z2 / total)
    return {
        "acertos": acertos,
        "total": total,
        "taxa": round(p, 4),
        "ic_inf": round(max(0.0, centro - margem), 4),
        "ic_sup": round(min(1.0, centro + margem), 4),
    }


def perguntar(url: str, pergunta: str, conversation_id: str) -> dict:
    """Uma pergunta ao chat; devolve o texto final e o evento `done`."""
    corpo = json.dumps({"message": pergunta, "conversation_id": conversation_id}).encode()
    req = urllib.request.Request(url, corpo, {"Content-Type": "application/json"})
    texto, done, evento = "", {}, None
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resposta:
        for linha in resposta:
            linha = linha.decode().rstrip("\n")
            if linha.startswith("event:"):
                evento = linha[6:].strip()
            elif linha.startswith("data:") and evento in ("token", "done"):
                dados = json.loads(linha[5:].strip())
                if evento == "token":
                    texto += dados.get("text", "")
                else:
                    done = dados
    return {"texto": texto, "done": done}


def resumir(registros: list[dict]) -> dict:
    por_tipo: dict[str, list[bool]] = {}
    for r in registros:
        por_tipo.setdefault(r["tipo"], []).append(r["acerto"])
    latencias = [r["latencia_ms"] / 1000 for r in registros if r.get("latencia_ms")]
    return {
        "geral": wilson(sum(r["acerto"] for r in registros), len(registros)),
        "por_tipo": {t: wilson(sum(v), len(v)) for t, v in sorted(por_tipo.items())},
        "dominio_vendas": wilson(sum(r["dominio"] == "vendas" for r in registros), len(registros)),
        "latencia_media_s": round(statistics.fmean(latencias), 2) if latencias else None,
        "falhas_de_requisicao": sum(1 for r in registros if r.get("erro")),
    }


def _opcao(nome: str, padrao: str | None = None) -> str | None:
    if nome in sys.argv:
        return sys.argv[sys.argv.index(nome) + 1]
    return padrao


def _registrar(caso: dict, url: str, carimbo: int) -> dict:
    conversa = f"eval-banco-{caso['id']}-{carimbo}"
    base = {"id": caso["id"], "tipo": caso["tipo"], "pergunta": caso["pergunta"]}
    try:
        saida = perguntar(url, caso["pergunta"], conversa)
    except Exception as exc:  # fronteira de isolamento: uma falha não derruba a rodada
        return {**base, "resposta": "", "acerto": False, "dominio": None, "erro": str(exc)[:200]}
    done = saida["done"]
    return {
        **base,
        "resposta": saida["texto"],
        "acerto": pontuar(caso, saida["texto"]),
        "dominio": done.get("domain"),
        "backend": done.get("backend_used"),
        "modelo": done.get("model_name"),
        "latencia_ms": done.get("latency_ms"),
        "conversa": conversa,
    }


def main() -> None:
    casos = json.loads(DATASET.read_text(encoding="utf-8"))["casos"]
    limite = int(_opcao("--limite", "0") or 0)
    if limite:
        casos = casos[:limite]
    saida = Path(_opcao("--saida") or SAIDA_PADRAO)
    url = _opcao("--url", URL_PADRAO)
    registros: list[dict] = []
    if "--retomar" in sys.argv and saida.exists():
        registros = json.loads(saida.read_text(encoding="utf-8")).get("casos", [])
    feitos = {r["id"] for r in registros if not r.get("erro")}
    registros = [r for r in registros if r["id"] in feitos]
    carimbo = int(datetime.now(UTC).timestamp())
    for caso in casos:
        if caso["id"] in feitos:
            continue
        registro = _registrar(caso, url, carimbo)
        registros.append(registro)
        marca = "ok" if registro["acerto"] else "ERRO" if registro.get("erro") else "falhou"
        print(f"[{len(registros)}/{len(casos)}] #{caso['id']} {caso['tipo']}: {marca}", flush=True)
        saida.write_text(
            json.dumps(
                {"gerado_em": datetime.now(UTC).isoformat(), "casos": registros},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    resumo = resumir(registros)
    dados = json.loads(saida.read_text(encoding="utf-8"))
    dados["resumo"] = resumo
    saida.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(resumo, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
