"""Custo de composição a partir dos itens (insumos e composições auxiliares).

Regra do SINAPI, confirmada contra todas as 6.379 composições com custo do SINAPI-PI 11/2026:
cada item vale coeficiente × preço truncado em 2 casas, e o custo é a soma dos itens.
"""

from dataclasses import dataclass
from decimal import Decimal

from hnobra.nucleo.dinheiro import Modo, arredondar


@dataclass(frozen=True)
class ItemCusto:
    coeficiente: Decimal
    preco: Decimal


@dataclass(frozen=True)
class RegraCusto:
    casas_item: int
    modo_item: Modo


REGRA_SINAPI = RegraCusto(casas_item=2, modo_item=Modo.TRUNCAR)


def custo_item(item: ItemCusto, regra: RegraCusto) -> Decimal:
    return arredondar(item.coeficiente * item.preco, regra.casas_item, regra.modo_item)


def custo_composicao(itens: list[ItemCusto], regra: RegraCusto) -> Decimal:
    total = sum((custo_item(i, regra) for i in itens), Decimal("0"))
    return arredondar(total, regra.casas_item, regra.modo_item)
