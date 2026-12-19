"""Resumo da obra e lucro desejado (hnobra.nucleo.resumo)."""

from decimal import Decimal as D

import pytest

from hnobra.nucleo.bdi import ComponentesBDI, calcular_bdi
from hnobra.nucleo.resumo import Parcela, lucro_para_bdi, lucro_para_margem, resumir

GERAL = ComponentesBDI(adm_central=D("4.00"), seguro_garantia=D("0.80"), risco=D("1.27"), despesas_financeiras=D("1.23"),
                       lucro=D("7.40"), pis=D("0.65"), cofins=D("3.00"), iss=D("2.50"))
FORNEC = ComponentesBDI(adm_central=D("3.45"), seguro_garantia=D("0.48"), risco=D("0.85"), despesas_financeiras=D("0.85"),
                        lucro=D("5.11"), pis=D("0.65"), cofins=D("3.00"))


def test_resumo_so_com_bdi_geral_e_meta_igual_a_venda():
    # custo 100.000, BDI 22,88% -> venda 122.880,00
    r = resumir([Parcela(GERAL, D("100000.00"), D("122880.00"))], custo_meta=D("100000.00"))
    assert r.preco_venda == D("122880.00")
    assert r.tributos == D("7557.12")            # 6,15% de 122.880,00
    assert r.lucro == r.preco_venda - r.tributos - r.custo_meta - r.despesas_indiretas
    assert r.lucro_pct == (r.lucro * 100 / r.preco_venda).quantize(D("0.01"))


def test_despesas_indiretas_pela_formula_do_tcu():
    r = resumir([Parcela(GERAL, D("100000.00"), D("122880.00"))], custo_meta=D("100000.00"))
    # (1 + 0,0607) x (1 + 0,0123) - 1 = 0,07374661 -> 7.374,66
    assert r.despesas_indiretas == D("7374.66")
    # lucro = 122.880,00 - 7.557,12 - 100.000,00 - 7.374,66 = 7.948,22 (6,47% da venda)
    assert (r.lucro, r.lucro_pct) == (D("7948.22"), D("6.47"))


def test_meta_mais_barato_aumenta_o_lucro_real():
    base = resumir([Parcela(GERAL, D("100000.00"), D("122880.00"))], custo_meta=D("100000.00"))
    barato = resumir([Parcela(GERAL, D("100000.00"), D("122880.00"))], custo_meta=D("90000.00"))
    assert barato.lucro - base.lucro == D("10000.00")


def test_sem_meta_usa_o_custo_da_venda_e_avisa():
    r = resumir([Parcela(GERAL, D("100000.00"), D("122880.00"))], custo_meta=None)
    assert r.custo_meta == D("100000.00") and r.meta_estimado is True


def test_bdi_diferenciado_entra_com_seus_proprios_tributos():
    r = resumir([Parcela(GERAL, D("100000.00"), D("122880.00")), Parcela(FORNEC, D("10000.00"), D("11528.00"))],
                custo_meta=D("110000.00"))
    assert r.tributos == D("7557.12") + D("420.77")  # 3,65% de 11.528,00
    assert r.preco_venda == D("134408.00")


def test_lucro_para_bdi_total_desejado():
    assert lucro_para_bdi(GERAL, D("25")) == D("9.2553")
    assert calcular_bdi(ComponentesBDI(**{**GERAL.__dict__, "lucro": D("9.2553")})) == D("25.00")


def test_lucro_para_margem_real_desejada():
    parcelas = [Parcela(GERAL, D("100000.00"), D("122880.00"))]
    lucro = lucro_para_margem(parcelas, custo_meta=D("100000.00"), margem=D("10"))
    novo = ComponentesBDI(**{**GERAL.__dict__, "lucro": lucro})
    venda = (D("100000.00") * (1 + calcular_bdi(novo) / 100)).quantize(D("0.01"))
    r = resumir([Parcela(novo, D("100000.00"), venda)], custo_meta=D("100000.00"))
    assert abs(r.lucro_pct - D("10")) <= D("0.02")


def test_margem_impossivel_e_recusada():
    with pytest.raises(ValueError, match="margem"):
        lucro_para_margem([Parcela(GERAL, D("100000.00"), D("122880.00"))], custo_meta=D("100000.00"), margem=D("94"))


def test_lucro_para_margem_com_desconto_linear_fecha_a_margem():
    lucro = lucro_para_margem([Parcela(GERAL, D("100000.00"), D("0"))], custo_meta=D("100000.00"), margem=D("10"),
                              desconto=D("10"))
    novo = ComponentesBDI(**{**GERAL.__dict__, "lucro": lucro})
    preco = (D("100000.00") * (1 + calcular_bdi(novo) / 100) * D("0.9")).quantize(D("0.01"))
    assert abs(resumir([Parcela(novo, D("100000.00"), preco)], custo_meta=D("100000.00")).lucro_pct - D("10")) <= D("0.01")
