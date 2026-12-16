"""Valores monetários e quantidades: sempre Decimal, arredondamento centralizado.

Cada base de preços tem sua regra (arredondar ou truncar, número de casas). Todo arredondamento do
programa passa por `arredondar`, para que o total bata com a base oficial ao centavo.
"""

from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from enum import Enum


class Modo(str, Enum):
    ARREDONDAR = "arredondar"  # meio para cima (0,125 -> 0,13)
    TRUNCAR = "truncar"  # descarta as casas excedentes (0,129 -> 0,12)


_ROUNDING = {Modo.ARREDONDAR: ROUND_HALF_UP, Modo.TRUNCAR: ROUND_DOWN}


def arredondar(valor: Decimal, casas: int, modo: Modo) -> Decimal:
    if casas < 0:
        raise ValueError("casas não pode ser negativo")
    quantum = Decimal(1).scaleb(-casas)
    return valor.quantize(quantum, rounding=_ROUNDING[modo])


def para_decimal(valor: str | int | Decimal) -> Decimal:
    """Converte texto (aceita '1.234,56' ou '1234.56'), int ou Decimal. Float é recusado."""
    if isinstance(valor, float):
        raise TypeError("use texto ou Decimal; float perde precisão em dinheiro")
    if isinstance(valor, Decimal):
        return valor
    if isinstance(valor, int):
        return Decimal(valor)
    texto = valor.strip()
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    return Decimal(texto)
