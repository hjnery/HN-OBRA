from datetime import date
from decimal import Decimal as D

import pytest

from hnobra.nucleo.fisico import distribuir, duracao_por_mao_de_obra, periodo, pesos


def test_distribuir_fecha_no_centavo():
    assert distribuir(D("100.00"), [D(1), D(1), D(1)]) == [D("33.33"), D("33.34"), D("33.33")]
    assert distribuir(D("0.01"), [D(1)] * 4) == [D("0.00"), D("0.01"), D("0.00"), D("0.00")]  # acumulado 0,0025 · 0,005 · …
    partes = distribuir(D("26315.99"), [D("0.5"), D(3), D(7), D("2.5")])
    assert sum(partes) == D("26315.99")
    assert distribuir(D("50"), [D(0), D(2), D(0)]) == [D("0.00"), D("50.00"), D("0.00")]
    with pytest.raises(ValueError):
        distribuir(D("50"), [D(0), D(0)])


def test_pesos_por_curva():
    r = [D(1), D(1), D("0.5"), D(1)]
    assert pesos(r, "linear") == r
    assert pesos(r, "inicio") == [D(4), D(3), D(1), D(1)]  # rendimento × (4, 3, 2, 1)
    assert pesos(r, "fim") == [D(1), D(2), D("1.5"), D(4)]
    with pytest.raises(ValueError):
        pesos(r, "outra")


def test_periodos():
    assert periodo(date(2026, 2, 17), "mensal") == (date(2026, 2, 1), date(2026, 2, 28), "02/2026")
    assert periodo(date(2026, 2, 15), "quinzenal") == (date(2026, 2, 1), date(2026, 2, 15), "1ª quinz. 02/2026")
    assert periodo(date(2026, 2, 16), "quinzenal") == (date(2026, 2, 16), date(2026, 2, 28), "2ª quinz. 02/2026")
    assert periodo(date(2026, 8, 19), "semanal") == (date(2026, 8, 17), date(2026, 8, 23), "17/08 a 23/08/2026")
    with pytest.raises(ValueError):
        periodo(date(2026, 1, 1), "anual")


def test_duracao_pela_mao_de_obra():
    # 142,6 m² × 0,73 h/m² = 104,098 h; 2 pedreiros × 8 h = 16 h/dia → 6,51 → 7 dias
    assert duracao_por_mao_de_obra(D("104.098"), 2, D(8)) == 7
    assert duracao_por_mao_de_obra(D("16"), 2, D(8)) == 1 and duracao_por_mao_de_obra(D("16.01"), 2, D(8)) == 2
    assert duracao_por_mao_de_obra(D("0.5"), 1, D(8)) == 1  # todo serviço ocupa pelo menos 1 dia
    assert duracao_por_mao_de_obra(D(0), 1, D(8)) == 1
    with pytest.raises(ValueError):
        duracao_por_mao_de_obra(D(10), 0, D(8))
