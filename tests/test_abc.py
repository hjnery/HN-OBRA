from decimal import Decimal as D

from hnobra.nucleo.abc import classificar


def test_classificacao_em_conjunto_conhecido():
    # total 1.000; em ordem: 500, 250 | 80, 70, 50 | 30, 20 → acumulado 50, 75 | 83, 90, 95 | 98, 100
    entrada = [("g", D("20")), ("a", D("500")), ("d", D("80")), ("b", D("250")), ("c", D("50")), ("e", D("70")),
               ("f", D("30"))]
    r = classificar(entrada)
    assert [l.chave for l in r] == ["a", "b", "d", "e", "c", "f", "g"]
    assert [l.faixa for l in r] == ["A", "A", "B", "B", "B", "C", "C"]
    assert [l.acumulado for l in r] == [D("50.00"), D("75.00"), D("83.00"), D("90.00"), D("95.00"), D("98.00"),
                                        D("100.00")]
    assert r[0].percentual == D("50.00")


def test_primeiro_item_e_sempre_a():
    r = classificar([("x", D("900")), ("y", D("100"))])
    assert [l.faixa for l in r] == ["A", "C"]


def test_limites_configuraveis_e_lista_vazia():
    r = classificar([("x", D("60")), ("y", D("30")), ("z", D("10"))], limite_a=D("60"), limite_b=D("90"))
    assert [l.faixa for l in r] == ["A", "B", "C"]
    assert classificar([]) == []
    assert classificar([("x", D("0"))])[0].faixa == "C"
