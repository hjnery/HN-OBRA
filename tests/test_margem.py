"""Margem venda × meta sobre a casa térrea de tests/test_orcamento.py.

Venda (com BDI 22,23%): 1.1 concreto 3.654,22 · 2.1 alvenaria 18.883,09 · 2.2 chapisco 2.022,07 · total 24.559,38.
Meta (custo HN, sem BDI): concreto 4,35 × 650,00 = 2.827,50 · alvenaria 142,60 × 95,00 = 13.547,00 · chapisco retirado
do meta (a HN não vai executar) · meta ganhou "administração local" 1.500,00 que não existe na venda.
"""

from decimal import Decimal as D

from hnobra.nucleo.margem import comparar_venda_meta


def _l(id, tipo, numero, total, venda_id=None, descricao="x"):
    return {"id": id, "tipo": tipo, "numero": numero, "descricao": descricao, "preco_total": total, "custo_total": total,
            "venda_id": venda_id}


VENDA = [_l("e1", "grupo", "1", "3654.22"), _l("v11", "item", "1.1", "3654.22"),
         _l("e2", "grupo", "2", "20905.16"), _l("v21", "item", "2.1", "18883.09"), _l("v22", "item", "2.2", "2022.07")]
META = [_l("m1", "grupo", "1", "2827.50", "e1"), _l("m11", "item", "1.1", "2827.50", "v11"),
        _l("m2", "grupo", "2", "15047.00", "e2"), _l("m21", "item", "2.1", "13547.00", "v21"),
        _l("m23", "item", "2.2", "1500.00", None, "administração local")]


def test_margem_por_item_e_por_etapa():
    r = comparar_venda_meta(VENDA, META, D("24559.38"), D("17874.50"))
    por = {(l.venda_id or l.meta_id): l for l in r.linhas}
    # concreto: 3.654,22 − 2.827,50 = 826,72 → 22,62% do preço
    assert (por["v11"].venda, por["v11"].meta, por["v11"].margem, por["v11"].margem_pct) == (
        D("3654.22"), D("2827.50"), D("826.72"), D("22.62"))
    # alvenaria: 18.883,09 − 13.547,00 = 5.336,09 → 28,26%
    assert (por["v21"].margem, por["v21"].margem_pct, por["v21"].situacao) == (D("5336.09"), D("28.26"), "ok")
    # etapa 2: 20.905,16 − 15.047,00 = 5.858,16 → 28,02%
    assert (por["e2"].margem, por["e2"].margem_pct, por["e2"].tipo) == (D("5858.16"), D("28.02"), "grupo")
    # total: 24.559,38 − 17.874,50 = 6.684,88 → 27,22%
    assert (r.venda, r.meta, r.margem, r.margem_pct) == (D("24559.38"), D("17874.50"), D("6684.88"), D("27.22"))


def test_item_so_na_venda_e_item_so_no_meta():
    r = comparar_venda_meta(VENDA, META, D("24559.38"), D("17874.50"))
    por = {(l.venda_id or l.meta_id): l for l in r.linhas}
    assert (por["v22"].situacao, por["v22"].meta, por["v22"].margem) == ("so_venda", D("0.00"), D("2022.07"))
    assert (por["m23"].situacao, por["m23"].venda, por["m23"].margem, por["m23"].margem_pct) == (
        "so_meta", D("0.00"), D("-1500.00"), None)
    # ordem da venda; o que só existe no meta entra logo depois do irmão anterior
    assert [l.venda_id or l.meta_id for l in r.linhas] == ["e1", "v11", "e2", "v21", "m23", "v22"]


def test_margem_negativa_e_venda_zero():
    r = comparar_venda_meta([_l("e", "grupo", "1", "100.00"), _l("v", "item", "1.1", "100.00")],
                            [_l("me", "grupo", "1", "130.00", "e"), _l("m", "item", "1.1", "130.00", "v")],
                            D("100.00"), D("130.00"))
    assert (r.margem, r.margem_pct) == (D("-30.00"), D("-30.00"))
    assert comparar_venda_meta([], [], D("0.00"), D("0.00")).margem_pct is None
