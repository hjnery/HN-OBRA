"""Regras puras da Base HN: custo da mão de obra da HN, preço vigente e o que é mão de obra numa composição."""

from datetime import date
from decimal import Decimal

import pytest

from hnobra.nucleo import base_hn as regra


def test_diaria_sem_encargos_vira_custo_por_hora():
    # diarista a R$ 180 por dia de 8,8 h (44 h por semana em 5 dias)
    assert regra.custo_mao_obra("diaria", Decimal("180"), Decimal("0"), "H") == Decimal("20.45")


def test_salario_mensal_com_encargos_da_empresa():
    # R$ 2.500 por mês, 70% de encargos, 220 h por mês
    assert regra.custo_mao_obra("mensal", Decimal("2500"), Decimal("70"), "H") == Decimal("19.32")


def test_insumo_mensalista_recebe_o_custo_do_mes():
    assert regra.custo_mao_obra("hora", Decimal("25"), Decimal("100"), "MES") == Decimal("11000.00")
    assert regra.custo_mao_obra("mensal", Decimal("3000"), Decimal("50"), "MES") == Decimal("4500.00")


def test_jornada_informada_muda_a_conta():
    assert regra.custo_mao_obra("diaria", Decimal("160"), Decimal("0"), "H", horas_dia=Decimal("8")) == Decimal("20.00")


@pytest.mark.parametrize("forma, valor, encargos, unidade", [
    ("semanal", "100", "0", "H"), ("diaria", "0", "0", "H"), ("diaria", "100", "-5", "H"), ("diaria", "100", "0", "M2")])
def test_dados_invalidos_dao_erro_claro(forma, valor, encargos, unidade):
    with pytest.raises(ValueError):
        regra.custo_mao_obra(forma, Decimal(valor), Decimal(encargos), unidade)


def _p(id, data, situacao="aprovado", validade=None):
    return regra.PrecoHN(id=id, preco=Decimal("10"), data=date.fromisoformat(data), situacao=situacao,
                         validade=date.fromisoformat(validade) if validade else None)


def test_vigente_e_o_aprovado_mais_recente():
    precos = [_p("a", "2026-10-01"), _p("b", "2026-12-01"), _p("c", "2026-12-10", situacao="proposto")]
    assert regra.vigente(precos).id == "b"
    assert regra.vigente([_p("c", "2026-12-10", situacao="proposto")]) is None
    assert regra.vigente([]) is None


def test_preco_vencido_e_marcado_mas_continua_vigente():
    p = _p("a", "2026-01-01", validade="2026-06-30")
    assert regra.vigente([p]).id == "a"
    assert regra.vencido(p, date(2026, 12, 18))
    assert not regra.vencido(p, date(2026, 6, 30))
    assert not regra.vencido(_p("b", "2026-01-01"), date(2030, 1, 1))


def test_mao_de_obra_numa_composicao_auxiliar():
    # "pedreiro com encargos complementares": quase tudo mão de obra, com EPI e ferramentas
    assert regra.e_mao_de_obra(Decimal("3.10"), Decimal("28.40"), Decimal("0.20"))
    assert not regra.e_mao_de_obra(Decimal("50"), Decimal("10"), Decimal("0"))
    assert not regra.e_mao_de_obra(Decimal("0"), Decimal("0"), Decimal("0"))


# ---------------------------------------------------------------- produtividade HN (fase 3)

def test_produtividade_divide_o_coeficiente_da_mao_de_obra():
    from hnobra.nucleo.base_hn import coeficiente_produtivo
    # equipe HN rende 125% da base: 1,0 h/m² vira 0,8 h/m²
    assert coeficiente_produtivo(Decimal("1"), Decimal("125")) == Decimal("0.8")
    # rende 80%: mais horas
    assert coeficiente_produtivo(Decimal("0.5"), Decimal("80")) == Decimal("0.625")
    # 100% não muda
    assert coeficiente_produtivo(Decimal("0.3333"), Decimal("100")) == Decimal("0.3333")


def test_produtividade_fora_da_faixa_e_recusada():
    import pytest
    from hnobra.nucleo.base_hn import coeficiente_produtivo
    for ruim in ("0", "49", "301", "-10"):
        with pytest.raises(ValueError):
            coeficiente_produtivo(Decimal("1"), Decimal(ruim))
