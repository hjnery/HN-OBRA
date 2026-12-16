from decimal import Decimal as D

from hnobra.nucleo.composicao import REGRA_SINAPI, ItemCusto, custo_composicao
from hnobra.nucleo.dinheiro import Modo


def test_regra_sinapi_trunca_cada_item_e_soma():
    # Regra confirmada contra 6.379 composições do SINAPI-PI 11/2026 (100% de acerto):
    # cada item = coeficiente × preço truncado em 2 casas; custo = soma dos itens.
    itens = [ItemCusto(D("1.279"), D("24.37")), ItemCusto(D("0.3333"), D("10.00"))]
    # 1.279 × 24.37 = 31.16923 -> 31.16 ; 0.3333 × 10 = 3.333 -> 3.33
    assert custo_composicao(itens, REGRA_SINAPI) == D("34.49")


def test_regra_sinapi_nao_e_arredondamento_da_soma():
    itens = [ItemCusto(D("1"), D("0.005")), ItemCusto(D("1"), D("0.005"))]
    assert custo_composicao(itens, REGRA_SINAPI) == D("0.00")


def test_composicao_vazia_custa_zero():
    assert custo_composicao([], REGRA_SINAPI) == D("0.00")


def test_regra_configuravel():
    from hnobra.nucleo.composicao import RegraCusto

    regra = RegraCusto(casas_item=2, modo_item=Modo.ARREDONDAR)
    itens = [ItemCusto(D("1"), D("0.005")), ItemCusto(D("1"), D("0.005"))]
    assert custo_composicao(itens, regra) == D("0.02")
