"""Pontuação do executor do conjunto de banco (`eval/rag_banco/run_eval.py`).

A medição é determinística, sem juiz: um erro aqui vira número errado na
Seção 9 do TCC sem nenhum aviso, então cada tipo de caso tem seu teste.
"""

import importlib.util
from decimal import Decimal
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def executor():
    caminho = RAIZ / "eval" / "rag_banco" / "run_eval.py"
    spec = importlib.util.spec_from_file_location("run_eval_banco", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _caso(tipo, bruto, resposta_esperada=""):
    return {"tipo": tipo, "gabarito_bruto": bruto, "resposta_esperada": resposta_esperada}


def test_numeros_em_formato_brasileiro(executor):
    achados = executor.numeros_do_texto("Custa R$ 1.220,67; são 20 unidades; 2.880,00 no outro.")

    assert {Decimal("1220.67"), Decimal("20"), Decimal("2880.00")} <= achados


def test_milhar_sem_decimais_e_inteiro(executor):
    assert Decimal("1220") in executor.numeros_do_texto("Há 1.220 unidades")


def test_preco_aceita_virgula_e_ponto_de_milhar(executor):
    caso = _caso("preco", {"preco": "1220.67"})

    assert executor.pontuar(caso, "O preço é R$ 1.220,67.")
    assert executor.pontuar(caso, "R$ 1220,67")
    assert not executor.pontuar(caso, "O preço é R$ 1.220,00.")


def test_estoque_total_positivo_e_zerado(executor):
    positivo = _caso("estoque_total", {"estoque_total": 39})
    zerado = _caso("estoque_total", {"estoque_total": 0})

    assert executor.pontuar(positivo, "Sim, temos 39 unidades.")
    assert not executor.pontuar(positivo, "Sim, temos 40 unidades.")
    assert executor.pontuar(zerado, "Não há unidades disponíveis.")
    assert not executor.pontuar(zerado, "Sim, temos bastante.")


def test_estoque_por_cd_exige_o_centro_e_a_quantidade(executor):
    caso = _caso("estoque_cd", {"centro_distribuicao": "CD-Matriz", "quantidade": 20})

    assert executor.pontuar(caso, "No CD-Matriz há 20 unidades.")
    assert executor.pontuar(caso, "No cd matriz há 20 unidades.")
    assert not executor.pontuar(caso, "No CD-RJ há 20 unidades.")
    assert not executor.pontuar(caso, "No CD-Matriz há 7 unidades.")


def test_comparacao_exige_os_dois_precos_e_o_veredito(executor):
    bruto = {"preco_a": "2880.00", "preco_b": "1103.76", "mais_caro": "A"}
    sim = _caso("comparacao_preco", bruto, "Sim: A custa R$ 2880,00 e B custa R$ 1103,76.")
    nao = _caso("comparacao_preco", bruto, "Não: A custa R$ 2880,00 e B custa R$ 1103,76.")

    assert executor.pontuar(sim, "Sim, A (R$ 2.880,00) é mais caro que B (R$ 1.103,76).")
    assert not executor.pontuar(sim, "Não, A (R$ 2.880,00) e B (R$ 1.103,76).")
    assert executor.pontuar(nao, "Não, A custa R$ 2.880,00 e B custa R$ 1.103,76.")
    assert not executor.pontuar(sim, "Sim, A é mais caro.")


def test_categoria_aceita_nome_ou_sku_de_todos_os_produtos(executor):
    caso = _caso(
        "categoria",
        {"produtos": ["Cartão A (RFID/A)", "Cartão B (RFID/B)"]},
    )

    assert executor.pontuar(caso, "Temos Cartão A (RFID/A) e Cartão B (RFID/B).")
    assert executor.pontuar(caso, "Os códigos RFID/A e RFID/B.")
    assert not executor.pontuar(caso, "Só temos o Cartão A (RFID/A).")


def test_categoria_aceita_o_nome_sem_o_sku_final(executor):
    caso = _caso("categoria", {"produtos": ["Fonte 12V 2A (FONTE12V/2A)"]})

    assert executor.pontuar(caso, "- Fonte 12V 2A: R$ 50,00 (20 unidades)")
    assert not executor.pontuar(caso, "- Fonte 24V: R$ 60,00")


def test_tipo_desconhecido_levanta(executor):
    with pytest.raises(ValueError):
        executor.pontuar(_caso("prazo", {"dias": 10}), "10 dias")


def test_wilson_com_total_zero_nao_divide(executor):
    assert executor.wilson(0, 0)["total"] == 0
    assert 0 < executor.wilson(8, 10)["ic_inf"] < 0.8 < executor.wilson(8, 10)["ic_sup"] < 1
