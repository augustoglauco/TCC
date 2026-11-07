"""Audita cada `.md` do corpus contra o PDF de origem (Fase 10, R4).

A rodada de RAG de documentos com a nova ingestão (`DocsGeral`, 2026-11-07)
mostrou que, em 55% das perguntas, a resposta esperada não está no `.md` — e o
gabarito sai dos PDFs. Antes de reconverter, este script mede, por par
`<nome>.md` / `<nome>.pdf` na mesma pasta:

- **condensação**: quantos números do PDF (valores técnicos: `12 V`, `115200`,
  `192.168.0.128`) não aparecem no `.md`;
- **invenção**: quantos números do `.md` não aparecem em lugar nenhum do PDF.
  Texto descrevendo figuras do PDF (diagramas) também cai aqui, porque o texto
  extraído não contém a figura; por isso o resultado separa "número ausente do
  PDF" (suspeito) de uma conclusão — a conferência final é humana ou com visão.

Só lê arquivos (sem GPU, Qdrant ou rede). Resultado em
`auditoria_conversao.json`. PDF sem texto extraível é marcado `pdf_sem_texto`
(precisa de OCR, não de comparação).

    cd backend
    .venv/bin/python eval/rag_ingestion/auditar_conversao.py
"""

import json
import logging
import re
import unicodedata
from pathlib import Path

import pdfplumber

RAIZ_REPO = Path(__file__).resolve().parents[3]
CORPUS = RAIZ_REPO / "docs" / "Manuais_fornecedor" / "ControlId"
SAIDA = Path(__file__).parent / "auditoria_conversao.json"
MIN_CHARS_PDF = 200
_NUMERO_RE = re.compile(r"\d+(?:[.,]\d+)*")


def _normalizar(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()


def numeros(texto: str) -> set[str]:
    """Números do texto sem separadores ("1.000" e "1000" são o mesmo valor)."""
    achados = {re.sub(r"[.,]", "", n) for n in _NUMERO_RE.findall(texto)}
    return {n for n in achados if len(n) > 1 or n in "0123456789"}


def texto_do_pdf(pdf: Path) -> str:
    with pdfplumber.open(pdf) as doc:
        return " ".join((pagina.extract_text() or "") for pagina in doc.pages)


def auditar_par(md: Path, pdf: Path) -> dict:
    texto_pdf = texto_do_pdf(pdf)
    texto_md = md.read_text(encoding="utf-8", errors="ignore")
    base = {
        "documento": str(md.relative_to(CORPUS)),
        "chars_md": len(texto_md),
        "chars_pdf": len(texto_pdf),
    }
    if len(texto_pdf.strip()) < MIN_CHARS_PDF:
        return {**base, "veredito": "pdf_sem_texto"}
    nums_pdf, nums_md = numeros(texto_pdf), numeros(texto_md)
    faltam = nums_pdf - nums_md
    inventados = nums_md - nums_pdf
    razao = len(texto_md) / len(texto_pdf)
    return {
        **base,
        "razao_chars": round(razao, 3),
        "numeros_pdf": len(nums_pdf),
        "numeros_md": len(nums_md),
        "cobertura_numeros": round(1 - len(faltam) / len(nums_pdf), 3) if nums_pdf else None,
        "numeros_so_no_md": len(inventados),
        "exemplos_so_no_md": sorted(inventados)[:8],
        "veredito": _veredito(razao, faltam, nums_pdf, inventados, nums_md),
    }


def _veredito(razao, faltam, nums_pdf, inventados, nums_md) -> str:
    condensado = razao < 0.5 or (nums_pdf and len(faltam) / len(nums_pdf) > 0.5)
    suspeito = nums_md and len(inventados) / len(nums_md) > 0.2
    if condensado and suspeito:
        return "condensado_e_suspeito"
    if condensado:
        return "condensado"
    return "numeros_suspeitos" if suspeito else "ok"


def main() -> None:
    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    pares = [(md, md.with_suffix(".pdf")) for md in sorted(CORPUS.rglob("*.md"))]
    pares = [(md, pdf) for md, pdf in pares if pdf.exists()]
    registros = []
    for indice, (md, pdf) in enumerate(pares, 1):
        registro = auditar_par(md, pdf)
        registros.append(registro)
        marca = f"[{indice}/{len(pares)}] {registro['documento']}"
        print(f"{marca}: {registro['veredito']}", flush=True)
    contagem: dict[str, int] = {}
    for r in registros:
        contagem[r["veredito"]] = contagem.get(r["veredito"], 0) + 1
    SAIDA.write_text(
        json.dumps({"resumo": contagem, "documentos": registros}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(contagem, ensure_ascii=False))


if __name__ == "__main__":
    main()
