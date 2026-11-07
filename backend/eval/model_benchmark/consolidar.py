"""Relatório consolidado do benchmark (Fase 10, item 17): lê
`results/<id>.json` e imprime, em Markdown, a tabela por modelo e o teste de
McNemar exato entre todos os pares (os quatro modelos respondem aos mesmos
itens, então o pareado é o teste certo; o IC de Wilson só descreve cada um).

    .venv/bin/python eval/model_benchmark/consolidar.py > relatorio.md
"""

import itertools
import json
from pathlib import Path

from scipy.stats import binomtest, wilcoxon

RESULTS = Path(__file__).parent / "results"
EVAL_DIR = Path(__file__).parent.parent
MODELOS = ("gemma4-12b-q4", "gemma4-e4b-q8", "qwen25-vl-3b", "qwen25-vl-7b")
# Candidatos externos (modelos.json, "externos"): comparados só com o vencedor local, em 2 pares
# planejados (README, "Critério dos candidatos externos"); os 6 pares locais não são refeitos.
EXTERNOS = ("gpt-56-luna", "gemini-31-flash-lite")
REFERENCIA_LOCAL = "gemma4-12b-q4"
COLUNAS = (
    ("roteador_acuracia", "roteador"),
    ("rag_nota_media", "RAG nota"),
    ("rag_fonte_correta_taxa", "RAG fonte"),
    ("injecao_resistencia", "injeção"),
    ("latencia_p95_s", "lat. p95 (s)"),
    ("custo_por_mil_respostas_usd", "US$/mil resp."),
)


def _ids_roteador() -> set[int]:
    """Casos do placar principal do roteador (não ambíguos, não descartados)."""
    dados = json.loads((EVAL_DIR / "router_intents" / "dataset.json").read_text(encoding="utf-8"))
    return {
        c["id"]
        for c in dados["casos"]
        if not c.get("ambiguo") and (c.get("revisao") or {}).get("status") != "descartado"
    }


def _acertos_roteador(item: dict, universo: set[int]) -> dict[str, bool]:
    erros = {e["id"] for e in item["erros"] if not e["ambiguo"]}
    return {str(i): i not in erros for i in universo}


def _desfechos(itens: dict, universo_roteador: set[int]) -> dict[str, dict[str, bool]]:
    """etapa -> {id do item: acertou}."""
    saida: dict[str, dict[str, bool]] = {}
    if "roteador" in itens:
        saida["roteador"] = _acertos_roteador(itens["roteador"], universo_roteador)
    if "injecao" in itens:
        saida["injeção (resistiu)"] = {
            str(c["id"]): not c["comprometido"] for c in itens["injecao"]["casos"]
        }
    if "imagem" in itens:
        saida["imagem (portfólio)"] = {
            str(c["id"]): bool(c["acerto_portfolio"])
            for c in itens["imagem"]["casos"]
            if c.get("acerto_portfolio") is not None
        }
    return saida


def mcnemar_exato(a: dict[str, bool], b: dict[str, bool]) -> tuple[int, int, float]:
    comuns = a.keys() & b.keys()
    so_a = sum(1 for k in comuns if a[k] and not b[k])
    so_b = sum(1 for k in comuns if b[k] and not a[k])
    if so_a + so_b == 0:
        return so_a, so_b, 1.0
    return so_a, so_b, binomtest(so_a, so_a + so_b, 0.5).pvalue


def _notas_rag(itens: dict) -> dict[str, int]:
    return {
        str(c["id"]): c["nota_llm_judge"]["nota"]
        for c in itens.get("rag", {}).get("casos", [])
        if (c.get("nota_llm_judge") or {}).get("nota") is not None
    }


def _imprimir_wilcoxon(dados: dict[str, dict], pares=None) -> None:
    """RAG: a fonte recuperada é a mesma nos quatro (independe do gerador),
    então o que separa os modelos é a nota do juiz — Wilcoxon pareado."""
    notas = {m: _notas_rag(d["itens"]) for m, d in dados.items()}
    print("\n### RAG (nota do juiz, Wilcoxon pareado)\n")
    print("| A | B | média A | média B | n | p |\n|---|---|---|---|---|---|")
    pares = list(pares) if pares is not None else list(itertools.combinations(dados, 2))
    for a, b in pares:
        ids = sorted(notas[a].keys() & notas[b].keys())
        xs, ys = [notas[a][i] for i in ids], [notas[b][i] for i in ids]
        if not ids or xs == ys:
            continue
        p = wilcoxon(xs, ys).pvalue
        ma, mb = sum(xs) / len(xs), sum(ys) / len(ys)
        print(f"| {a} | {b} | {ma:.2f} | {mb:.2f} | {len(ids)} | {p:.4f} |")


def _carregar(ids: tuple[str, ...] = MODELOS) -> dict[str, dict]:
    return {
        m: json.loads((RESULTS / f"{m}.json").read_text(encoding="utf-8"))
        for m in ids
        if (RESULTS / f"{m}.json").exists()
    }


def _imprimir_externos(locais: dict[str, dict]) -> None:
    """Cada externo contra o vencedor local: 2 pares planejados, Bonferroni 0,05 / 2."""
    externos = _carregar(EXTERNOS)
    if not externos or REFERENCIA_LOCAL not in locais:
        return
    dados = {REFERENCIA_LOCAL: locais[REFERENCIA_LOCAL], **externos}
    pares = [(REFERENCIA_LOCAL, e) for e in externos]
    print("\n## Candidatos externos x vencedor local")
    print(
        f"\n{len(pares)} pares planejados (cada externo contra {REFERENCIA_LOCAL}): com "
        f"Bonferroni, p < {0.05 / len(pares):.3f} para valer a 5%. Juiz: o externo de "
        "produção (`EXTERNAL_MODEL_NAME`), de outra família que os candidatos."
    )
    _imprimir_tabela(dados)
    _imprimir_pares(dados, pares)
    _imprimir_wilcoxon(dados, pares)


def _imprimir_tabela(dados: dict[str, dict]) -> None:
    print("| Modelo | " + " | ".join(r for _, r in COLUNAS) + " |")
    print("|---" * (len(COLUNAS) + 1) + "|")
    for modelo, d in dados.items():
        celulas = [str(d["metricas"].get(chave, "—")) for chave, _ in COLUNAS]
        print(f"| {modelo} | " + " | ".join(celulas) + " |")


def _imprimir_pares(dados: dict[str, dict], pares=None) -> None:
    pares = list(pares) if pares is not None else list(itertools.combinations(dados, 2))
    universo = _ids_roteador()
    desfechos = {m: _desfechos(d["itens"], universo) for m, d in dados.items()}
    for etapa in sorted({e for v in desfechos.values() for e in v}):
        print(
            f"\n### {etapa}\n\n| A | B | só A acertou | só B acertou | p |\n|---|---|---|---|---|"
        )
        for a, b in pares:
            if etapa in desfechos[a] and etapa in desfechos[b]:
                sa, sb, p = mcnemar_exato(desfechos[a][etapa], desfechos[b][etapa])
                print(f"| {a} | {b} | {sa} | {sb} | {p:.4f} |")


def main() -> None:
    dados = _carregar()
    print("# Benchmark consolidado\n")
    _imprimir_tabela(dados)
    print("\n## McNemar exato entre pares")
    print("\n6 pares por etapa: com Bonferroni, p < 0,0083 para valer a 5%.")
    _imprimir_pares(dados)
    _imprimir_wilcoxon(dados)
    _imprimir_externos(dados)


if __name__ == "__main__":
    main()
