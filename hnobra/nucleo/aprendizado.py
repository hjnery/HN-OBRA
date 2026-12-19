"""Aprendizado da produtividade da equipe HN pelo tempo real das tarefas (regra pura, sem banco).

A tarefa tem as horas da mão de obra que comanda o serviço (já com a produtividade HN que valia) e a equipe.
Pela base, levaria horas ÷ (fator da obra × equipe × horas do dia) dias cheios. Se levou outros dias úteis
efetivos (descontados sábado curto e chuva), a equipe rendeu essa razão: a sugestão é a produtividade que valia
multiplicada por ela. Supõe que a equipe foi a planejada. Nada vale sem a aprovação do usuário (regra 7).
"""
from decimal import Decimal

from hnobra.nucleo.base_hn import PRODUTIVIDADE_MAX, PRODUTIVIDADE_MIN
from hnobra.nucleo.dinheiro import Modo, arredondar


def rendimento_medido(horas: Decimal, equipe: int, horas_dia: Decimal, fator_obra: Decimal,
                      dias_efetivos: Decimal) -> Decimal:
    """Quanto a equipe rendeu em relação ao planejado (1,25 = fez em 80% do tempo), com 4 casas."""
    if dias_efetivos <= 0 or equipe <= 0 or horas_dia <= 0 or fator_obra <= 0:
        raise ValueError("sem dias reais de trabalho não há medida")
    previstos = horas / (fator_obra * equipe * horas_dia)
    return arredondar(previstos / dias_efetivos, 4, Modo.ARREDONDAR)


def produtividade_sugerida(atual_pct: Decimal, fator_obra: Decimal, rendimento: Decimal) -> Decimal:
    """Produtividade nova da composição, em % da base, inteira e dentro da faixa aceita."""
    pct = arredondar(atual_pct * fator_obra * rendimento, 0, Modo.ARREDONDAR)
    return min(max(pct, PRODUTIVIDADE_MIN), PRODUTIVIDADE_MAX)
