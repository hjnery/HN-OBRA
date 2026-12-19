"""Aprender a produtividade da equipe HN pelo tempo real das tarefas concluídas."""
from decimal import Decimal as D

import pytest

from hnobra.nucleo import aprendizado as a


def test_equipe_que_termina_antes_rende_mais():
    # 160 h de pedreiro, 2 pedreiros, 8 h/dia = 10 dias pela base; levou 8 dias úteis cheios
    assert a.rendimento_medido(D(160), 2, D(8), D(1), D(8)) == D("1.25")


def test_produtividade_sugerida_parte_da_que_ja_vale():
    # a composição já estava em 120% e a obra em 100%; a equipe rendeu 10% acima do planejado
    assert a.produtividade_sugerida(D(120), D(1), D("1.1")) == D(132)
    # o fator da obra também entra: 100% na composição × 1,2 da obra × 1,0 medido = 120%
    assert a.produtividade_sugerida(D(100), D("1.2"), D(1)) == D(120)


def test_sugestao_fora_da_faixa_fica_no_limite_e_avisa():
    assert a.produtividade_sugerida(D(100), D(1), D(5)) == D(300)
    assert a.produtividade_sugerida(D(100), D(1), D("0.2")) == D(50)


def test_sem_dias_reais_nao_ha_medida():
    with pytest.raises(ValueError):
        a.rendimento_medido(D(160), 2, D(8), D(1), D(0))
