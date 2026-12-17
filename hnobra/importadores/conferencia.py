"""Conferência pós-importação: recalcula as composições a partir dos itens e compara com o custo publicado.

Só entram na conferência composições com custo publicado e com preço/custo em todos os itens.
Qualquer divergência bloqueia a importação.
"""

from dataclasses import dataclass, field
from decimal import Decimal

from hnobra.importadores.sinapi import PacoteSinapi
from hnobra.nucleo.composicao import REGRA_SINAPI, ItemCusto, custo_composicao


@dataclass
class Conferencia:
    uf: str
    regime: str
    conferidas: int = 0
    sem_dados: int = 0
    divergentes: list[tuple[int, Decimal, Decimal]] = field(default_factory=list)  # (código, publicado, recalculado)
    calculado: bool = False  # regime sem custo publicado pela base: custos calculados pelo programa

    @property
    def aprovada(self) -> bool:
        return (self.calculado or self.conferidas > 0) and not self.divergentes


def conferir(pacote: PacoteSinapi, uf: str, regime: str) -> Conferencia:
    precos = pacote.precos[(uf, regime)]
    custos = pacote.custos[(uf, regime)]
    itens_por_comp: dict[int, list[tuple[str, int, Decimal]]] = {}
    for comp, tipo, cod, coef, _ in pacote.itens:
        itens_por_comp.setdefault(comp, []).append((tipo, cod, coef))

    resultado = Conferencia(uf=uf, regime=regime)
    for comp, itens in itens_por_comp.items():
        publicado = custos.get(comp, (None, None))[0]
        if not publicado:
            resultado.sem_dados += 1
            continue
        calculo = []
        for tipo, cod, coef in itens:
            preco = precos.get(cod, (None, "", False))[0] if tipo == "INSUMO" else custos.get(cod, (None, None))[0]
            if preco is None:
                calculo = None
                break
            calculo.append(ItemCusto(coef, preco))
        if calculo is None:
            resultado.sem_dados += 1
            continue
        recalculado = custo_composicao(calculo, REGRA_SINAPI)
        resultado.conferidas += 1
        if recalculado != publicado:
            resultado.divergentes.append((comp, publicado, recalculado))
    return resultado
