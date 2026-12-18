from decimal import Decimal as D

from hnobra.nucleo.bdi import FAIXAS, ComponentesBDI, alertas, calcular_bdi

# Conta de referência feita à mão (fórmula do Acórdão TCU 2622/2013):
# (1 + 0,04 + 0,008 + 0,0127) × (1 + 0,0123) × (1 + 0,074) / (1 − 0,0565) − 1
# = 1,0607 × 1,0123 × 1,074 / 0,9435 − 1 = 1,1532038591 / 0,9435 − 1 = 0,22226… → 22,23%
REFERENCIA = ComponentesBDI(adm_central=D("4.00"), seguro_garantia=D("0.80"), risco=D("1.27"),
                            despesas_financeiras=D("1.23"), lucro=D("7.40"),
                            pis=D("0.65"), cofins=D("3.00"), iss=D("2.00"), cprb=D("0"))


def test_formula_tcu_com_valores_conhecidos():
    assert calcular_bdi(REFERENCIA) == D("22.23")


def test_cprb_entra_nos_tributos():
    # desonerado: CPRB 4,5% → tributos 10,15% → 1,1532038591 / 0,8985 − 1 = 0,28347… → 28,35%
    from dataclasses import replace
    assert calcular_bdi(replace(REFERENCIA, cprb=D("4.50"))) == D("28.35")


def test_tudo_zero_da_bdi_zero():
    assert calcular_bdi(ComponentesBDI()) == D("0.00")


def test_tributos_de_100_por_cento_e_recusado():
    import pytest
    with pytest.raises(ValueError):
        calcular_bdi(ComponentesBDI(iss=D("100")))


def test_dentro_da_faixa_nao_alerta():
    assert all(a.estado == "ok" for a in alertas(REFERENCIA, "edificios"))


def test_alerta_dispara_fora_da_faixa():
    from dataclasses import replace
    fora = replace(REFERENCIA, lucro=D("12.00"))  # faixa de edifícios: 6,16 a 8,96
    por_nome = {a.componente: a for a in alertas(fora, "edificios")}
    assert por_nome["lucro"].estado == "atencao"
    assert (por_nome["lucro"].minimo, por_nome["lucro"].maximo) == (D("6.16"), D("8.96"))
    assert por_nome["adm_central"].estado == "ok"
    assert por_nome["bdi"].estado == "erro"  # BDI final 27,46% > 25,00%
    assert por_nome["bdi"].valor == calcular_bdi(fora)


def test_faixa_de_fornecimento_e_menor():
    assert FAIXAS["fornecimento"]["bdi"][2] < FAIXAS["edificios"]["bdi"][0]
