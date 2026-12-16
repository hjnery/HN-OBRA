"""Curva ABC: ordena por valor, acumula e classifica.

Faixa pelo % acumulado depois de somar o item: até o limite A (80%) é A, até o limite B (95%) é B,
o resto é C. O primeiro item é sempre A, mesmo que sozinho passe do limite.
"""

from dataclasses import dataclass
from decimal import Decimal

from hnobra.nucleo.dinheiro import Modo, arredondar


@dataclass(frozen=True)
class LinhaABC:
    chave: object
    valor: Decimal
    percentual: Decimal  # % do total, 2 casas
    acumulado: Decimal  # % acumulado, 2 casas
    faixa: str


def classificar(itens: list[tuple[object, Decimal]], limite_a: Decimal = Decimal(80),
                limite_b: Decimal = Decimal(95)) -> list[LinhaABC]:
    total = sum((v for _, v in itens), Decimal(0))
    ordenados = sorted(itens, key=lambda par: par[1], reverse=True)
    saida: list[LinhaABC] = []
    soma = Decimal(0)
    for chave, valor in ordenados:
        soma += valor
        if total == 0:
            saida.append(LinhaABC(chave, valor, Decimal("0.00"), Decimal("0.00"), "C"))
            continue
        acumulado = soma * 100 / total
        faixa = "A" if not saida or acumulado <= limite_a else "B" if acumulado <= limite_b else "C"
        saida.append(LinhaABC(chave, valor, arredondar(valor * 100 / total, 2, Modo.ARREDONDAR),
                              arredondar(acumulado, 2, Modo.ARREDONDAR), faixa))
    return saida
