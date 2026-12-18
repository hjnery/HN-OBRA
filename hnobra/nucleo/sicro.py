"""Custo unitário de composição do SICRO (DNIT).

Regra conferida contra as 6.619 composições do SICRO-PI 07/2026 (todas as parcelas, 4 casas, meio para cima):
  A equipamentos   quantidade × (utilização operativa × custo produtivo + improdutiva × custo improdutivo), por hora
  B mão de obra    quantidade × custo horário
  execução         (A + B) / produção da equipe
  FIC              FIC × (B + Σ quantidade × custo improdutivo do equipamento) / produção
                   (a chuva para a equipe: incide sobre a mão de obra e o equipamento parado)
  C material       quantidade × preço; material sem preço na tabela conta zero (ex.: betuminosos, pagos à parte)
  D auxiliares     quantidade × custo unitário publicado (2 casas) da composição auxiliar
  E tempo fixo     quantidade (t) × custo da composição de carga e descarga
  adicional        algumas composições de canteiro têm uma linha "(10,00%)": percentual sobre a soma da seção
  custo            execução + FIC + C + D + E, arredondado em 2 casas
O momento de transporte (seção F) não entra no custo: é lançado à parte, conforme a distância.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Callable

from hnobra.nucleo.dinheiro import Modo, arredondar

CASAS_PARCELA = 4
CASAS_CUSTO = 2
SECOES = {"A": "Equipamentos", "B": "Mão de obra", "C": "Material", "D": "Atividades auxiliares", "E": "Tempo fixo",
          "F": "Momento de transporte"}


@dataclass(frozen=True)
class LinhaSicro:
    secao: str  # A, B, C, D ou E
    tipo: str  # "INSUMO" | "COMPOSICAO" | "ADICIONAL" (percentual sobre as linhas da seção; quantidade = 0,10)
    codigo: int
    quantidade: Decimal
    operativa: Decimal | None = None  # só equipamento
    improdutiva: Decimal | None = None
    codigo_improdutivo: int | None = None  # código do preço da hora improdutiva do equipamento


@dataclass(frozen=True)
class ComposicaoSicro:
    producao: Decimal
    fic: Decimal | None
    linhas: tuple[LinhaSicro, ...]


@dataclass
class CustoSicro:
    equipamento_horario: Decimal
    mao_obra_horario: Decimal
    execucao: Decimal
    fic: Decimal
    material: Decimal
    auxiliares: Decimal
    subtotal: Decimal
    tempo_fixo: Decimal
    custo: Decimal
    linhas: list[Decimal]  # custo de cada linha, na ordem da composição
    partes: dict[str, Decimal] = field(default_factory=dict)  # material, mao_obra, equipamento (sem arredondar)
    sem_preco: list[tuple[str, int]] = field(default_factory=list)


def _p4(valor: Decimal) -> Decimal:
    return arredondar(valor, CASAS_PARCELA, Modo.ARREDONDAR)


def custo_sicro(comp: ComposicaoSicro, preco_de: Callable[[str, int], Decimal | None],
                partes_de: Callable[[int], dict[str, Decimal]] | None = None) -> CustoSicro:
    """`preco_de(tipo, código)` devolve o preço do insumo ou o custo (2 casas) da composição auxiliar; None conta zero
    e é listado em `sem_preco`. `partes_de(código)` devolve a repartição por classe de uma composição auxiliar."""
    zero = Decimal(0)
    soma = {s: zero for s in "ABCDE"}
    parado = zero
    partes = {"material": zero, "mao_obra": zero, "equipamento": zero}
    linhas: list[Decimal] = []
    sem_preco: list[tuple[str, int]] = []
    fic = comp.fic or zero

    def preco(tipo: str, codigo: int) -> Decimal:
        valor = preco_de(tipo, codigo)
        if valor is None:
            sem_preco.append((tipo, codigo))
            return zero
        return valor

    def somar(secao: str, classe: str, valor: Decimal) -> None:
        partes[classe] = partes.get(classe, zero) + valor
        da_secao[secao][classe] = da_secao[secao].get(classe, zero) + valor

    da_secao: dict[str, dict[str, Decimal]] = {s: {} for s in "ABCDE"}
    for l in comp.linhas:
        if l.secao not in soma:
            raise ValueError(f"seção {l.secao!r} não entra no custo do SICRO")
        if l.tipo == "ADICIONAL":
            bruto = l.quantidade * soma[l.secao]
            for classe, valor in list(da_secao[l.secao].items()):
                partes[classe] += l.quantidade * valor
        elif l.secao == "A":
            produtivo, improdutivo = preco("INSUMO", l.codigo), preco("INSUMO", l.codigo_improdutivo)
            bruto = l.quantidade * ((l.operativa or zero) * produtivo + (l.improdutiva or zero) * improdutivo)
            parado += _p4(l.quantidade * improdutivo)
            somar("A", "equipamento", (bruto + fic * l.quantidade * improdutivo) / comp.producao)
        elif l.secao == "B":
            bruto = l.quantidade * preco("INSUMO", l.codigo)
            somar("B", "mao_obra", bruto * (1 + fic) / comp.producao)
        elif l.secao == "C":
            bruto = l.quantidade * preco("INSUMO", l.codigo)
            somar("C", "material", bruto)
        else:
            unitario = preco(l.tipo, l.codigo)
            bruto = l.quantidade * unitario
            repartido = partes_de(l.codigo) if partes_de and l.tipo == "COMPOSICAO" else None
            for classe, valor in (repartido or {"material": unitario}).items():
                somar(l.secao, classe, l.quantidade * valor)
        linhas.append(_p4(bruto))
        soma[l.secao] += linhas[-1]

    execucao = _p4((soma["A"] + soma["B"]) / comp.producao)
    custo_fic = _p4(fic * _p4((soma["B"] + parado) / comp.producao)) if comp.fic else zero
    subtotal = execucao + custo_fic + soma["C"] + soma["D"]
    return CustoSicro(equipamento_horario=soma["A"], mao_obra_horario=soma["B"], execucao=execucao, fic=custo_fic,
                      material=soma["C"], auxiliares=soma["D"], subtotal=subtotal, tempo_fixo=soma["E"],
                      custo=arredondar(subtotal + soma["E"], CASAS_CUSTO, Modo.ARREDONDAR), linhas=linhas,
                      partes=partes, sem_preco=sem_preco)


def coeficientes(comp: ComposicaoSicro) -> list[tuple[str, int, Decimal]]:
    """A composição em forma linear (tipo, código, coeficiente por unidade de serviço), para explodir em insumos:
    horas produtivas e improdutivas de equipamento (com o FIC), horas de mão de obra (com o FIC), materiais e
    composições auxiliares e de tempo fixo."""
    fic = comp.fic or Decimal(0)
    saida: list[tuple[str, int, Decimal]] = []
    fator = {s: 1 + sum((l.quantidade for l in comp.linhas if l.secao == s and l.tipo == "ADICIONAL"), Decimal(0))
             for s in "ABCDE"}
    for l in comp.linhas:
        f = fator[l.secao]
        if l.tipo == "ADICIONAL":
            continue
        if l.secao == "A":
            saida.append(("INSUMO", l.codigo, l.quantidade * (l.operativa or 0) * f / comp.producao))
            parada = l.quantidade * ((l.improdutiva or 0) + fic) * f / comp.producao
            if parada:
                saida.append(("INSUMO", l.codigo_improdutivo, parada))
        elif l.secao == "B":
            saida.append(("INSUMO", l.codigo, l.quantidade * (1 + fic) * f / comp.producao))
        else:
            saida.append((l.tipo, l.codigo, l.quantidade * f))
    return saida
