"""Comparativo venda × meta: margem por item, por etapa e total.

Margem = preço de venda − custo meta; % sobre o preço de venda. As linhas do meta apontam para a linha de
venda correspondente em `venda_id`. O que só existe de um lado aparece marcado.
"""

from dataclasses import dataclass
from decimal import Decimal

from hnobra.nucleo.dinheiro import Modo, arredondar

_ZERO = Decimal("0.00")


@dataclass(frozen=True)
class LinhaMargem:
    venda_id: str | None
    meta_id: str | None
    tipo: str
    numero: str
    descricao: str
    venda: Decimal
    meta: Decimal
    margem: Decimal
    margem_pct: Decimal | None
    situacao: str  # "ok" | "so_venda" | "so_meta"


@dataclass(frozen=True)
class Margem:
    linhas: list[LinhaMargem]
    venda: Decimal
    meta: Decimal
    margem: Decimal
    margem_pct: Decimal | None


def _pct(margem: Decimal, venda: Decimal) -> Decimal | None:
    return arredondar(margem * 100 / venda, 2, Modo.ARREDONDAR) if venda else None


def comparar_venda_meta(venda: list[dict], meta: list[dict], total_venda: Decimal, total_meta: Decimal) -> Margem:
    """`venda` e `meta`: linhas de orçamentos montados (venda usa `preco_total`; meta usa `custo_total`)."""
    ids_venda = {l["id"] for l in venda}
    do_meta = {l["venda_id"]: l for l in meta if l.get("venda_id") in ids_venda}
    # linhas só do meta entram logo depois da linha de venda que corresponde à linha anterior do meta
    extras: dict[str | None, list[dict]] = {}
    ancora = None
    for l in meta:
        if l.get("venda_id") in ids_venda:
            ancora = l["venda_id"]
        else:
            extras.setdefault(ancora, []).append(l)

    linhas: list[LinhaMargem] = []

    def so_meta(ancora: str | None) -> None:
        for m in extras.get(ancora, []):
            custo = Decimal(m["custo_total"])
            linhas.append(LinhaMargem(None, m["id"], m["tipo"], m["numero"], m["descricao"], _ZERO, custo, -custo, None, "so_meta"))

    so_meta(None)
    for v in venda:
        preco = Decimal(v["preco_total"])
        m = do_meta.get(v["id"])
        custo = Decimal(m["custo_total"]) if m else _ZERO
        linhas.append(LinhaMargem(v["id"], m["id"] if m else None, v["tipo"], v["numero"], v["descricao"], preco, custo,
                                  preco - custo, _pct(preco - custo, preco), "ok" if m else "so_venda"))
        so_meta(v["id"])
    return Margem(linhas, total_venda, total_meta, total_venda - total_meta, _pct(total_venda - total_meta, total_venda))
