"""Físico-financeiro: duração pela mão de obra, pesos por curva, distribuição no centavo e períodos."""

import calendar
from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal

from hnobra.nucleo.dinheiro import Modo, arredondar

CURVAS = ("linear", "inicio", "fim")
PERIODOS = ("mensal", "quinzenal", "semanal")


def duracao_por_mao_de_obra(horas: Decimal, equipe: int, horas_dia: Decimal) -> int:
    """D = Σ(c_MO × Q) ÷ (n × h), arredondada para cima; todo serviço ocupa pelo menos 1 dia."""
    if equipe < 1 or horas_dia <= 0:
        raise ValueError("a equipe precisa ter pelo menos 1 profissional e o dia pelo menos 1 hora")
    return max(1, int((horas / (equipe * horas_dia)).to_integral_value(rounding=ROUND_CEILING)))


def pesos(rendimentos: list[Decimal], curva: str) -> list[Decimal]:
    """Peso de cada dia da tarefa: linear acompanha o rendimento do dia; início e fim carregados em rampa."""
    n = len(rendimentos)
    if curva == "linear":
        return list(rendimentos)
    if curva == "inicio":
        return [r * (n - i) for i, r in enumerate(rendimentos)]
    if curva == "fim":
        return [r * (i + 1) for i, r in enumerate(rendimentos)]
    raise ValueError(f"curva desconhecida: {curva}")


def distribuir(valor: Decimal, pesos: list[Decimal]) -> list[Decimal]:
    """Reparte `valor` na proporção dos pesos, em centavos, de modo que a soma das partes seja exatamente o valor
    (arredonda o acumulado e tira a diferença)."""
    total = sum(pesos, Decimal(0))
    if total <= 0:
        raise ValueError("não há peso para distribuir o valor")
    partes, corrido, anterior = [], Decimal(0), Decimal(0)
    for p in pesos:
        corrido += p
        acumulado = valor if corrido == total else arredondar(valor * corrido / total, 2, Modo.ARREDONDAR)
        partes.append(acumulado - anterior)
        anterior = acumulado
    return partes


def periodo(dia: date, tipo: str) -> tuple[date, date, str]:
    """(primeiro dia, último dia, rótulo) do período que contém `dia`."""
    if tipo == "mensal":
        return dia.replace(day=1), dia.replace(day=calendar.monthrange(dia.year, dia.month)[1]), f"{dia:%m/%Y}"
    if tipo == "quinzenal":
        if dia.day <= 15:
            return dia.replace(day=1), dia.replace(day=15), f"1ª quinz. {dia:%m/%Y}"
        return dia.replace(day=16), dia.replace(day=calendar.monthrange(dia.year, dia.month)[1]), f"2ª quinz. {dia:%m/%Y}"
    if tipo == "semanal":
        segunda = dia - timedelta(days=dia.weekday())
        domingo = segunda + timedelta(days=6)
        return segunda, domingo, f"{segunda:%d/%m} a {domingo:%d/%m/%Y}"
    raise ValueError(f"período desconhecido: {tipo}")
