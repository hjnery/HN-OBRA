from decimal import Decimal

import pytest

from hnobra.nucleo.dinheiro import Modo, arredondar, para_decimal


def test_arredonda_meio_para_cima():
    assert arredondar(Decimal("10.125"), 2, Modo.ARREDONDAR) == Decimal("10.13")
    assert arredondar(Decimal("10.124"), 2, Modo.ARREDONDAR) == Decimal("10.12")


def test_trunca_sem_arredondar():
    assert arredondar(Decimal("10.129"), 2, Modo.TRUNCAR) == Decimal("10.12")


def test_negativos_simetricos():
    assert arredondar(Decimal("-10.125"), 2, Modo.ARREDONDAR) == Decimal("-10.13")
    assert arredondar(Decimal("-10.129"), 2, Modo.TRUNCAR) == Decimal("-10.12")


def test_casas_variaveis():
    assert arredondar(Decimal("0.123456"), 4, Modo.TRUNCAR) == Decimal("0.1234")


def test_para_decimal_aceita_texto_com_virgula():
    assert para_decimal("1.234,56") == Decimal("1234.56")
    assert para_decimal("1234.56") == Decimal("1234.56")
    assert para_decimal(7) == Decimal("7")


def test_para_decimal_recusa_float():
    with pytest.raises(TypeError):
        para_decimal(0.1)


def test_recusa_casas_negativas():
    with pytest.raises(ValueError):
        arredondar(Decimal("1"), -1, Modo.ARREDONDAR)
