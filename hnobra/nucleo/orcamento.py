"""Cálculo do orçamento: itens, BDI, etapas multiplicadas e totais.

Regras (as mesmas das fórmulas do Excel gerado em `hnobra.relatorios.excel`):
  custo unitário   = material + mão de obra + equipamento (já com 2 casas, vindos da base)
  preço unitário   = custo unitário × (1 + BDI do item) × (1 − desconto), em 2 casas
  (desconto linear do orçamento, ex.: proposta de licitação com 10% abaixo; 0 = sem desconto)
  custo total      = quantidade × custo unitário, em 2 casas
  preço total      = quantidade × preço unitário, em 2 casas
  etapa/grupo      = multiplicador × soma dos filhos
A parcela de mão de obra é calculada do mesmo jeito; material e equipamento ficam com o restante,
para as parcelas sempre fecharem com o total.
"""

from dataclasses import dataclass, field
from decimal import Decimal

from hnobra.nucleo import eap
from hnobra.nucleo.dinheiro import Modo, arredondar

_ZERO = Decimal("0.00")
_CEM = Decimal(100)
BDI_TIPOS = ("geral", "diferenciado", "nenhum")


@dataclass(frozen=True)
class Custos:
    material: Decimal = _ZERO
    mao_obra: Decimal = _ZERO
    equipamento: Decimal = _ZERO

    @property
    def total(self) -> Decimal:
        return self.material + self.mao_obra + self.equipamento


@dataclass(frozen=True)
class Linha:
    """Entrada do cálculo: um nó da EAP."""
    id: str
    pai: str | None
    ordem: int
    tipo: str  # "grupo" | "item"
    multiplicador: Decimal = Decimal(1)  # só para grupo
    quantidade: Decimal = Decimal(0)  # só para item
    custos: Custos = Custos()
    bdi_tipo: str = "geral"


@dataclass
class LinhaCalculada:
    id: str
    pai: str | None
    tipo: str
    numero: str
    nivel: int
    multiplicador: Decimal
    quantidade: Decimal
    bdi_tipo: str
    bdi: Decimal  # % aplicado ao item
    custo_unitario: Decimal = _ZERO
    preco_unitario: Decimal = _ZERO
    preco_unitario_mao_obra: Decimal = _ZERO
    custo_total: Decimal = _ZERO
    custo_total_mao_obra: Decimal = _ZERO
    preco_total: Decimal = _ZERO
    preco_total_mao_obra: Decimal = _ZERO

    @property
    def preco_total_material(self) -> Decimal:
        """Material e equipamento: o que não é mão de obra."""
        return self.preco_total - self.preco_total_mao_obra

    @property
    def custo_total_material(self) -> Decimal:
        return self.custo_total - self.custo_total_mao_obra


_SOMAS = ("custo_total", "custo_total_mao_obra", "preco_total", "preco_total_mao_obra")


@dataclass
class Resultado:
    linhas: list[LinhaCalculada] = field(default_factory=list)
    custo_total: Decimal = _ZERO
    custo_total_mao_obra: Decimal = _ZERO
    preco_total: Decimal = _ZERO
    preco_total_mao_obra: Decimal = _ZERO

    @property
    def valor_bdi(self) -> Decimal:
        return self.preco_total - self.custo_total

    @property
    def preco_total_material(self) -> Decimal:
        return self.preco_total - self.preco_total_mao_obra


def calcular(linhas: list[Linha], bdi: dict[str, Decimal], modo: Modo, desconto: Decimal = Decimal(0)) -> Resultado:
    """`bdi`: % por tipo ("geral", "diferenciado"); itens "nenhum" não levam BDI. `desconto`: % sobre todos os preços."""
    if not Decimal(0) <= desconto < _CEM:
        raise ValueError("o desconto precisa ficar entre 0 e 100%")
    reduz = 1 - desconto / _CEM
    def arr(valor: Decimal) -> Decimal:
        return arredondar(valor, 2, modo)

    nos = [eap.No(l.id, l.pai, l.ordem, l.tipo) for l in linhas]
    numeros = eap.numerar(nos)
    entrada = {l.id: l for l in linhas}
    calc: dict[str, LinhaCalculada] = {}
    resultado = Resultado()

    for no in eap.em_ordem(nos):
        l = entrada[no.id]
        pct = Decimal(0) if l.tipo == "grupo" or l.bdi_tipo == "nenhum" else bdi[l.bdi_tipo]
        c = LinhaCalculada(id=l.id, pai=l.pai, tipo=l.tipo, numero=numeros[l.id], nivel=numeros[l.id].count(".") + 1,
                           multiplicador=l.multiplicador, quantidade=l.quantidade, bdi_tipo=l.bdi_tipo, bdi=pct)
        if l.tipo == "item":
            fator = (1 + pct / _CEM) * reduz
            c.custo_unitario = l.custos.total
            c.preco_unitario = arr(c.custo_unitario * fator)
            c.preco_unitario_mao_obra = arr(l.custos.mao_obra * fator)
            c.custo_total = arr(l.quantidade * c.custo_unitario)
            c.custo_total_mao_obra = arr(l.quantidade * l.custos.mao_obra)
            c.preco_total = arr(l.quantidade * c.preco_unitario)
            c.preco_total_mao_obra = arr(l.quantidade * c.preco_unitario_mao_obra)
        calc[l.id] = c
        resultado.linhas.append(c)

    # sobe os totais: do último para o primeiro, cada linha já está fechada quando soma no pai
    for c in reversed(resultado.linhas):
        if c.tipo == "grupo":
            for campo in _SOMAS:
                setattr(c, campo, arr(c.multiplicador * getattr(c, campo)))
        destino = calc[c.pai] if c.pai is not None else resultado
        for campo in _SOMAS:
            setattr(destino, campo, getattr(destino, campo) + getattr(c, campo))
    return resultado


def repartir(custo: Decimal, brutos: dict[str, Decimal]) -> Custos:
    """Divide o custo publicado de uma composição em material, mão de obra e equipamento.

    `brutos` são as somas coeficiente × preço dos insumos de cada classe, sem truncar. Mão de obra e
    equipamento saem na proporção; o material recebe o restante, para a soma dar exatamente `custo`.
    """
    total = sum(brutos.values(), Decimal(0))
    if total == 0:
        return Custos(material=custo)
    mo = arredondar(custo * brutos.get("mao_obra", 0) / total, 2, Modo.ARREDONDAR)
    eq = arredondar(custo * brutos.get("equipamento", 0) / total, 2, Modo.ARREDONDAR)
    return Custos(material=custo - mo - eq, mao_obra=mo, equipamento=eq)
