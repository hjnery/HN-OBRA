"""Comparativo entre duas situações de um orçamento (revisões congeladas ou a situação atual).

Cada situação é a lista de linhas gravada na cópia da revisão (valores como texto decimal).
Só os itens entram; as etapas mudam por consequência.
"""

from dataclasses import dataclass
from decimal import Decimal

_CAMPOS = ("descricao", "unidade", "quantidade", "preco_unitario", "preco_total")


@dataclass(frozen=True)
class Diferenca:
    id: str
    situacao: str  # "incluido" | "excluido" | "alterado"
    antes: dict | None
    depois: dict | None
    dif_quantidade: Decimal
    dif_preco: Decimal
    dif_total: Decimal


def _d(linha: dict | None, campo: str) -> Decimal:
    return Decimal(linha[campo]) if linha else Decimal(0)


def comparar(antes: list[dict], depois: list[dict]) -> list[Diferenca]:
    a = {l["id"]: l for l in antes if l["tipo"] == "item"}
    d = {l["id"]: l for l in depois if l["tipo"] == "item"}
    saida = []
    for id in list(d) + [i for i in a if i not in d]:  # ordem da situação nova; excluídos no fim
        la, ld = a.get(id), d.get(id)
        if la and ld and all(Decimal(la[c]) == Decimal(ld[c]) if c not in ("descricao", "unidade") else la[c] == ld[c]
                             for c in _CAMPOS):
            continue
        saida.append(Diferenca(
            id=id, situacao="alterado" if la and ld else "incluido" if ld else "excluido", antes=la, depois=ld,
            dif_quantidade=_d(ld, "quantidade") - _d(la, "quantidade"),
            dif_preco=_d(ld, "preco_unitario") - _d(la, "preco_unitario"),
            dif_total=_d(ld, "preco_total") - _d(la, "preco_total")))
    return saida
