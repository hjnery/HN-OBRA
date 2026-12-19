"""Núcleo do acompanhamento: valor planejado, valor agregado, índices e duração restante."""
from datetime import date
from decimal import Decimal as D

import pytest

from hnobra.nucleo.acompanhamento import indicadores, planejado_ate, restante, situacao


def test_planejado_ate_soma_os_pesos_ate_o_corte():
    dias = [date(2027, 1, 4), date(2027, 1, 5), date(2027, 1, 6), date(2027, 1, 7)]
    pesos = [D("0.25")] * 4
    assert planejado_ate(D("1000"), dias, pesos, date(2027, 1, 5)) == D("500.00")
    assert planejado_ate(D("1000"), dias, pesos, date(2027, 1, 1)) == D("0.00")
    assert planejado_ate(D("1000"), dias, pesos, date(2027, 2, 1)) == D("1000.00")


def test_indicadores_de_prazo_e_custo():
    r = indicadores(bac=D("10000"), pv=D("4000"), ev=D("3000"), ac=D("3600"))
    assert r["idp"] == D("0.75") and r["idc"] == D("0.83")
    assert r["fisico_previsto"] == D("40.00") and r["fisico_real"] == D("30.00")
    assert r["custo_final"] == D("12000.00")       # 10.000 ÷ (3.000/3.600)
    assert r["variacao_prazo"] == D("-1000.00") and r["variacao_custo"] == D("-600.00")


def test_indicadores_sem_gasto_ou_sem_planejado_nao_dividem_por_zero():
    r = indicadores(bac=D("10000"), pv=D("0"), ev=D("0"), ac=D("0"))
    assert r["idp"] is None and r["idc"] is None and r["custo_final"] is None


@pytest.mark.parametrize("indice, esperado", [(D("1.02"), "ok"), (D("0.95"), "ok"), (D("0.90"), "atencao"),
                                              (D("0.70"), "problema"), (None, "ok")])
def test_situacao_do_indice(indice, esperado):
    assert situacao(indice) == esperado


def test_restante_arredonda_para_cima_e_nunca_zera_tarefa_em_andamento():
    assert restante(10, D("35")) == 7
    assert restante(10, D("99")) == 1
    assert restante(10, D("100")) == 0
    assert restante(10, D("0")) == 10
