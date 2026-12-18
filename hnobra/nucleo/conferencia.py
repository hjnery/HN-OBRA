"""Conferência do orçamento contra a base oficial: por que o custo de um item difere (ou não) do publicado."""

from decimal import Decimal

TOLERANCIA = Decimal("0.01")
SITUACOES = ("confere", "arredondamento", "preco_trocado", "propria", "sem_referencia", "diverge")


def classificar(custo_item: Decimal, custo_oficial: Decimal | None, propria: bool = False, trocado: bool = False) -> str:
    if propria:
        return "propria"
    if custo_oficial is None:
        return "sem_referencia"
    if custo_item == custo_oficial:
        return "confere"
    if trocado:
        return "preco_trocado"
    return "arredondamento" if abs(custo_item - custo_oficial) <= TOLERANCIA else "diverge"
