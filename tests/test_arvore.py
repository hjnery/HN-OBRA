"""Custo de composição recalculado pela árvore (troca de preço de insumo e composição própria HN)."""

from decimal import Decimal as D

from hnobra.nucleo.composicao import REGRA_SINAPI, ItemArvore, custo_em_arvore
from hnobra.nucleo.conferencia import classificar

# Alvenaria (fictícia, para conta à mão):
#   bloco      27,0638 un × 1,09           = 29,499… → 29,49
#   pedreiro    1,6100 h  × 29,47          = 47,446… → 47,44
#   argamassa   0,0140 m³ × custo(arg)
# Argamassa: cimento 300 kg × 0,80 = 240,00 · areia 1,2 m³ × 95,00 = 114,00 · betoneira 0,5 h × 2,39 = 1,195 → 1,19
#   custo(arg) = 355,19 ; 0,0140 × 355,19 = 4,97266 → 4,97
#   alvenaria = 29,49 + 47,44 + 4,97 = 81,90
ITENS = {
    100: [ItemArvore("INSUMO", 1, D("27.0638")), ItemArvore("INSUMO", 2, D("1.61")), ItemArvore("COMPOSICAO", 200, D("0.014"))],
    200: [ItemArvore("INSUMO", 3, D("300")), ItemArvore("INSUMO", 4, D("1.2")), ItemArvore("INSUMO", 5, D("0.5"))],
}
PRECOS = {1: (D("1.09"), "material"), 2: (D("29.47"), "mao_obra"), 3: (D("0.80"), "material"), 4: (D("95.00"), "material"),
          5: (D("2.39"), "equipamento")}


def _calc(raiz, precos=PRECOS):
    return custo_em_arvore(raiz, ITENS.__getitem__, lambda c: precos.get(c, (None, "material")), REGRA_SINAPI)


def test_custo_recalculado_trunca_em_cada_nivel():
    custo, brutos = _calc(ITENS[100])
    assert custo == D("81.90")
    assert brutos["mao_obra"] == D("1.61") * D("29.47")
    assert brutos["equipamento"] == D("0.014") * D("0.5") * D("2.39")


def test_troca_de_preco_de_insumo_propaga_pela_composicao_auxiliar():
    # cimento a 0,95: argamassa = 285,00 + 114,00 + 1,19 = 400,19 → 0,014 × 400,19 = 5,60266 → 5,60 → alvenaria 82,53
    custo, _ = _calc(ITENS[100], PRECOS | {3: (D("0.95"), "material")})
    assert custo == D("82.53")


def test_item_livre_com_preco_proprio_e_coeficiente_alterado():
    # composição HN: pedreiro com produtividade melhor (1,40 h) e bloco cotado a 0,98 (preço próprio)
    raiz = [ItemArvore("LIVRE", None, D("27.0638"), D("0.98"), "material"), ItemArvore("INSUMO", 2, D("1.40")),
            ItemArvore("COMPOSICAO", 200, D("0.014"))]
    custo, brutos = _calc(raiz)
    assert custo == D("26.52") + D("41.25") + D("4.97")  # 26,5225… ; 41,258 ; 4,97
    assert brutos["material"] > D("26.52")


def test_sem_preco_em_algum_insumo_nao_ha_custo():
    assert _calc(ITENS[100], {k: v for k, v in PRECOS.items() if k != 4})[0] is None


def test_classificacao_da_conferencia_contra_a_base():
    assert classificar(D("108.34"), D("108.34")) == "confere"
    assert classificar(D("108.35"), D("108.34")) == "arredondamento"
    assert classificar(D("108.36"), D("108.34")) == "diverge"
    assert classificar(D("95.00"), D("108.34"), propria=True) == "propria"
    assert classificar(D("95.00"), D("108.34"), trocado=True) == "preco_trocado"
    assert classificar(D("108.34"), D("108.34"), trocado=True) == "confere"
    assert classificar(D("95.00"), None) == "sem_referencia"
