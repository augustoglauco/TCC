"""Reconverte os PDFs do corpus para Markdown fiel ao texto original (Fase 10, R4).

A auditoria de 2026-11-07 (`auditar_conversao.py`) mostrou que só 15 dos 94
`.md` do corpus são fiéis ao PDF: 58 estão condensados e com números que não
existem no original. Este script refaz a conversão **sem LLM**, então não há
como inventar conteúdo:

1. **Texto**: o texto de cada página, extraído com `pdfplumber`, na ordem do
   PDF. Páginas separadas por linha em branco.
2. **PDF sem texto extraível** (escaneado, 11 documentos): OCR com Tesseract
   (`por`) sobre cada página renderizada.

Fora desta etapa (decisão do dono de 2026-11-07, passos 1 e 2 de 3): descrição
de figuras e diagramas por modelo de visão. Ela virá marcada à parte
(`> [Figura: ...]`) para poder ser auditada separadamente.

# MVP: tabelas saem como texto corrido na ordem de leitura do PDF, não como
# tabela Markdown.

Os `.md` atuais **não são sobrescritos**: a saída vai para
`docs/Manuais_fornecedor/ControlId_reconvertido/`, espelhando as subpastas.
Idempotente (pula o que já foi convertido, por data de modificação). Não exige
GPU, Qdrant nem rede.

    cd backend
    .venv/bin/python eval/rag_ingestion/reconverter_corpus.py
    .venv/bin/python eval/rag_ingestion/reconverter_corpus.py --dry-run
"""

import argparse
import hashlib
import logging
import subprocess
import tempfile
from pathlib import Path

import pdfplumber

RAIZ_REPO = Path(__file__).resolve().parents[3]
CORPUS = RAIZ_REPO / "docs" / "Manuais_fornecedor" / "ControlId"
SAIDA = RAIZ_REPO / "docs" / "Manuais_fornecedor" / "ControlId_reconvertido"
MIN_CHARS_PDF = 200  # mesmo limiar de `auditar_conversao.py`
# A 200 dpi o Tesseract lia 129 mm como "1292 mm"; só `por+eng` a 600 dpi acerta "250g" e "12V".
RESOLUCAO_OCR = 600


def texto_das_paginas(pdf: Path) -> list[str]:
    with pdfplumber.open(pdf) as doc:
        return [(pagina.extract_text() or "").strip() for pagina in doc.pages]


def ocr_da_pagina(pagina) -> str:
    with tempfile.TemporaryDirectory() as pasta:
        imagem = Path(pasta) / "pagina.png"
        pagina.to_image(resolution=RESOLUCAO_OCR).original.convert("L").save(imagem)
        saida = subprocess.run(
            ["tesseract", str(imagem), "stdout", "-l", "por+eng", "--psm", "4"],
            capture_output=True,
            text=True,
            check=True,
        )
    return saida.stdout.strip()


def ocr_das_paginas(pdf: Path) -> list[str]:
    with pdfplumber.open(pdf) as doc:
        return [ocr_da_pagina(pagina) for pagina in doc.pages]


def converter(pdf: Path) -> tuple[str, str]:
    """Devolve (markdown, método): `texto` ou `ocr`."""
    paginas = texto_das_paginas(pdf)
    metodo = "texto"
    if sum(len(p) for p in paginas) < MIN_CHARS_PDF:
        paginas, metodo = ocr_das_paginas(pdf), "ocr"
    return "\n\n".join(p for p in paginas if p) + "\n", metodo


def destino(pdf: Path) -> Path:
    return SAIDA / pdf.relative_to(CORPUS).with_suffix(".md")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dry-run", action="store_true")
    dry_run = parser.parse_args().dry_run
    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    pdfs = sorted(CORPUS.rglob("*.pdf"))
    feitos = {"texto": 0, "ocr": 0, "pulado": 0, "duplicado": 0}
    vistos: dict[str, Path] = {}
    for indice, pdf in enumerate(pdfs, 1):
        # Decisão do dono de 2026-11-07: PDF idêntico a outro não é convertido de
        # novo (iDProx: `idprox-datasheet` = `idprox-slim-datasheet`), para não
        # gerar chunks repetidos na coleção.
        resumo = hashlib.sha256(pdf.read_bytes()).hexdigest()
        if resumo in vistos:
            feitos["duplicado"] += 1
            print(f"duplicado: {pdf.relative_to(CORPUS)} = {vistos[resumo].name}", flush=True)
            continue
        vistos[resumo] = pdf
        alvo = destino(pdf)
        if alvo.exists() and alvo.stat().st_mtime >= pdf.stat().st_mtime:
            feitos["pulado"] += 1
            continue
        if dry_run:
            print(f"[{indice}/{len(pdfs)}] converteria {pdf.relative_to(CORPUS)}")
            continue
        markdown, metodo = converter(pdf)
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_text(markdown, encoding="utf-8")
        feitos[metodo] += 1
        print(f"[{indice}/{len(pdfs)}] {pdf.relative_to(CORPUS)}: {metodo}", flush=True)
    print(feitos)


if __name__ == "__main__":
    main()
