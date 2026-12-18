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


# ---------------------------------------------------------------- composição recalculada pela árvore

@dataclass(frozen=True)
class ItemArvore:
    """Linha de composição para recálculo: insumo da base, composição auxiliar ou item livre com preço próprio."""
    tipo: str  # "INSUMO" | "COMPOSICAO" | "LIVRE"
    codigo: int | None
    coeficiente: Decimal
    preco: Decimal | None = None  # só para LIVRE
    classe: str = "material"  # só para LIVRE: material | mao_obra | equipamento


def custo_em_arvore(itens: list[ItemArvore], itens_de, preco_de, regra: RegraCusto,
                    memo: dict | None = None, custo_de=None) -> tuple[Decimal | None, dict[str, Decimal]]:
    """Custo de uma lista de itens, descendo pelas composições auxiliares com a regra da base em cada nível.

    `itens_de(código)` devolve os itens de uma composição auxiliar; `preco_de(código)` devolve (preço, classe) de um
    insumo, já com eventual troca de preço. Devolve (custo, somas brutas por classe); custo None se faltar preço.
    Usado quando o preço de um insumo é trocado e nas composições próprias HN. `memo` guarda as auxiliares já
    calculadas e pode ser reaproveitado entre chamadas com os mesmos preços. `custo_de(código)`, quando dado,
    resolve a composição auxiliar no lugar da descida — (custo, somas por classe) — para bases cuja regra não é
    coeficiente × preço (SICRO).
    """
    memo = {} if memo is None else memo

    def calcular(linhas: list[ItemArvore], caminho: tuple[int, ...]) -> tuple[Decimal | None, dict[str, Decimal]]:
        custos: list[ItemCusto] = []
        brutos: dict[str, Decimal] = {}
        falta = False
        for l in linhas:
            if l.tipo == "COMPOSICAO":
                if l.codigo in caminho:
                    raise ValueError(f"composição {l.codigo} depende dela mesma")
                if custo_de is not None:
                    preco, partes = custo_de(l.codigo)
                else:
                    if l.codigo not in memo:
                        memo[l.codigo] = calcular(itens_de(l.codigo), caminho + (l.codigo,))
                    preco, partes = memo[l.codigo]
            elif l.tipo == "INSUMO":
                preco, classe = preco_de(l.codigo)
                partes = {classe: preco} if preco is not None else {}
            else:
                preco, partes = l.preco, ({l.classe: l.preco} if l.preco is not None else {})
            if preco is None:
                falta = True
                continue
            custos.append(ItemCusto(l.coeficiente, preco))
            for classe, valor in partes.items():
                brutos[classe] = brutos.get(classe, Decimal(0)) + l.coeficiente * valor
        return (None if falta else custo_composicao(custos, regra)), brutos

    return calcular(itens, ())
