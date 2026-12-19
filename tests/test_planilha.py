"""Leitura de planilha orçamentária de terceiros (licitação, orçamento anterior): hnobra.nucleo.planilha."""

from decimal import Decimal as D

import pytest

from hnobra.nucleo import planilha

LINHAS = [
    ["PREFEITURA DE TERESINA", None, None, None, None, None, None],
    ["Planilha orçamentária - data-base SINAPI 11/2026", None, None, None, None, None, None],
    ["ITEM", "CÓDIGO", "BANCO", "DESCRIÇÃO", "UND", "QUANT.", "PREÇO UNIT. (R$)"],
    ["1", None, None, "SERVIÇOS PRELIMINARES", None, None, None],
    ["1.1", "87878", "SINAPI", "Chapisco", "m²", "1.234,50", "4,12"],
    ["1.2", "CPU-01", "PRÓPRIA", "Placa da obra", "un", 1, 850],
    ["2", None, None, "ESTRUTURA", None, None, None],
    ["2.1", "94971", "SINAPI", "Concreto", "m3", 4.35, "R$ 812,30"],
    [None, None, None, None, None, None, None],
    [None, None, None, "TOTAL GERAL", None, None, "12.345,67"],
]


def test_acha_o_cabecalho_e_sugere_as_colunas():
    mapa, inicio = planilha.sugerir_mapa(LINHAS)
    assert inicio == 3  # primeira linha depois do cabeçalho (contando do zero)
    assert mapa == {"item": 0, "codigo": 1, "base": 2, "descricao": 3, "unidade": 4, "quantidade": 5, "preco_unitario": 6}


def test_interpreta_etapas_itens_e_numeros_brasileiros():
    mapa, inicio = planilha.sugerir_mapa(LINHAS)
    r = planilha.interpretar(LINHAS, mapa, inicio)
    assert r.erros == []
    assert [g.descricao for g in r.etapas] == ["SERVIÇOS PRELIMINARES", "ESTRUTURA"]
    a, b, c = r.itens
    assert (a.linha, a.item, a.codigo, a.base, a.etapa) == (5, "1.1", "87878", "SINAPI", "SERVIÇOS PRELIMINARES")
    assert (a.quantidade, a.preco_unitario, a.total) == (D("1234.50"), D("4.12"), D("5086.14"))
    assert (b.codigo, b.quantidade, b.preco_unitario) == ("CPU-01", D("1"), D("850"))
    assert (c.etapa, c.quantidade, c.preco_unitario) == ("ESTRUTURA", D("4.35"), D("812.30"))
    assert r.total == D("5086.14") + D("850.00") + D("3533.51")
    assert r.ignoradas == [10]  # a linha de total não vira etapa


def test_quantidade_que_nao_e_numero_e_erro_claro_e_nao_some():
    linhas = LINHAS[:5] + [["1.2", "1", "", "Item torto", "m", "dez", "3"]]
    r = planilha.interpretar(linhas, *planilha.sugerir_mapa(linhas))
    assert r.erros == ["linha 6: quantidade “dez” não é número"]


def test_sem_descricao_ou_quantidade_no_mapa_e_recusado():
    with pytest.raises(ValueError, match="descrição"):
        planilha.interpretar(LINHAS, {"unidade": 4, "quantidade": 5}, 3)


def test_codigo_da_base_da_obra():
    assert planilha.codigo_da_base("87878", "SINAPI", "SINAPI") == 87878
    assert planilha.codigo_da_base("SINAPI 87878", "", "SINAPI") == 87878
    assert planilha.codigo_da_base("87878", "", "SINAPI") == 87878
    assert planilha.codigo_da_base("CPU-01", "PRÓPRIA", "SINAPI") is None
    assert planilha.codigo_da_base("1234", "ORSE", "SINAPI") is None
    assert planilha.codigo_da_base("87878.0", "SINAPI", "SINAPI") == 87878
