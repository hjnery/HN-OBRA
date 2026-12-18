from datetime import date
from decimal import Decimal as D

from hnobra.nucleo.mercado import Fonte, comparar, pode_usar_mercado

HOJE = date(2026, 12, 17)


def _f(preco, tipo="cotacao", data=date(2026, 11, 20)):
    return Fonte(D(preco), tipo, data)


def test_mediana_e_diferenca_contra_o_oficial():
    # cimento: oficial 38,00; cotações 40,00, 44,00 e 41,50 → mediana 41,50 → +9,21% (verde)
    c = comparar(D("38.00"), [_f("40.00"), _f("44.00"), _f("41.50")], HOJE)
    assert (c.mediana, c.fontes, c.dif_pct, c.estado) == (D("41.50"), 3, D("9.21"), "ok")
    assert c.utilizavel and not c.indicativa and not c.desatualizado
    assert c.mais_recente == date(2026, 11, 20)


def test_numero_par_de_fontes_usa_a_media_das_duas_do_meio():
    c = comparar(D("100.00"), [_f("110.00", "nf"), _f("121.00", "nf")], HOJE)
    assert c.mediana == D("115.50") and c.dif_pct == D("15.50") and c.estado == "atencao"


def test_faixas_de_estado_e_limites_configuraveis():
    assert comparar(D("100"), [_f("90.00", "nf")], HOJE).estado == "ok"  # −10% ainda é verde
    assert comparar(D("100"), [_f("125.00", "nf")], HOJE).estado == "atencao"  # 25% ainda é amarelo
    assert comparar(D("100"), [_f("74.99", "nf")], HOJE).estado == "erro"
    assert comparar(D("100"), [_f("108.00", "nf")], HOJE, limite_ok=D(5), limite_atencao=D(7)).estado == "erro"


def test_web_vale_como_preco_e_sai_da_mediana_quando_ha_nota_ou_cotacao():
    """Decisão do usuário (18/12/2026): preço da internet com link é referência válida e pode ir para o orçamento."""
    so_web = comparar(D("100"), [_f("150.00", "web"), _f("160.00", "web")], HOJE)
    assert so_web.indicativa and so_web.utilizavel and so_web.motivo == "" and so_web.mediana == D("155.00")
    mista = comparar(D("100"), [_f("150.00", "web"), _f("104.00", "nf")], HOJE)
    assert mista.mediana == D("104.00") and not mista.indicativa and mista.fontes == 1 and mista.fontes_web == 1


def test_uma_fonte_basta_seja_nota_cotacao_ou_internet():
    assert comparar(D("100"), [_f("101.00")], HOJE).utilizavel
    assert comparar(D("100"), [_f("101.00", "nf")], HOJE).utilizavel
    assert comparar(D("100"), [_f("101.00", "web")], HOJE).utilizavel


def test_preco_com_mais_de_seis_meses_e_desatualizado():
    assert comparar(D("100"), [_f("101.00", "nf", date(2026, 6, 16))], HOJE).desatualizado
    assert not comparar(D("100"), [_f("101.00", "nf", date(2026, 6, 17))], HOJE).desatualizado
    # basta uma fonte recente para o preço não estar desatualizado
    assert not comparar(D("100"), [_f("90.00", "nf", date(2025, 1, 5)), _f("101.00", "nf", date(2026, 12, 1))], HOJE).desatualizado


def test_sem_fonte_e_sem_oficial():
    vazio = comparar(D("100"), [], HOJE)
    assert (vazio.mediana, vazio.estado, vazio.fontes, vazio.utilizavel) == (None, None, 0, False)
    sem_oficial = comparar(None, [_f("50.00", "nf")], HOJE)
    assert sem_oficial.mediana == D("50.00") and sem_oficial.dif_pct is None and sem_oficial.estado is None


def test_modo_licitacao_bloqueia_troca_de_preco_oficial_por_mercado():
    """Art. 23, § 2º, da Lei 14.133/2021: referência oficial primeiro; mercado só cobre item sem referência."""
    ok, motivo = pode_usar_mercado("licitacao", "venda", tem_oficial=True, fontes=5)
    assert not ok and "14.133" in motivo
    # sem referência oficial: só com 3 fontes documentadas
    assert not pode_usar_mercado("licitacao", "venda", tem_oficial=False, fontes=2)[0]
    assert pode_usar_mercado("licitacao", "venda", tem_oficial=False, fontes=3)[0]
    # obra privada e orçamento meta (custo real da HN) podem
    assert pode_usar_mercado("privado", "venda", tem_oficial=True, fontes=1)[0]
    assert pode_usar_mercado("licitacao", "meta", tem_oficial=True, fontes=1)[0]
