"""Base HN: regras puras do banco de preços da HN (obra particular).

O esqueleto continua o da base oficial (as composições e os coeficientes do SINAPI); a Base HN troca o preço dos
insumos pelo que a HN paga: cotação, nota fiscal, compra ou, na mão de obra, a diária ou o salário com os encargos
da empresa. Nada aqui grava nada: `hnobra.dados.base_hn` guarda e aplica.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from hnobra.nucleo.dinheiro import Modo, arredondar

FORMAS = ("hora", "diaria", "mensal")
HORAS_DIA = Decimal("8.8")  # 44 h por semana em 5 dias
HORAS_MES = Decimal("220")  # jornada mensal da CLT


def custo_mao_obra(forma: str, valor: Decimal, encargos: Decimal, unidade: str,
                   horas_dia: Decimal = HORAS_DIA, horas_mes: Decimal = HORAS_MES) -> Decimal:
    """Custo do insumo de mão de obra da base (unidade H ou MES) pelo que a HN paga.

    `forma`: "hora" (valor por hora), "diaria" (valor por dia) ou "mensal" (salário do mês). `encargos` em %
    sobre o valor pago (0 para diarista ou empreiteiro sem registro). Resultado com 2 casas.
    """
    if forma not in FORMAS:
        raise ValueError(f"forma de pagamento desconhecida: {forma} (use hora, diária ou mensal)")
    if valor <= 0:
        raise ValueError("informe o valor pago, maior que zero")
    if encargos < 0:
        raise ValueError("os encargos não podem ser negativos")
    if horas_dia <= 0 or horas_mes <= 0:
        raise ValueError("a jornada precisa ser maior que zero")
    unidade = unidade.strip().upper()
    if unidade not in ("H", "MES"):
        raise ValueError(f"insumo de mão de obra com unidade {unidade}: só H (hora) ou MES (mês) têm cálculo")
    por_hora = {"hora": valor, "diaria": valor / horas_dia, "mensal": valor / horas_mes}[forma]
    custo = por_hora * (1 + encargos / 100)
    return arredondar(custo if unidade == "H" else custo * horas_mes, 2, Modo.ARREDONDAR)


@dataclass(frozen=True)
class PrecoHN:
    id: str
    preco: Decimal
    data: date
    situacao: str  # "aprovado" | "proposto" (sugerido pelo assistente, espera aprovação)
    validade: date | None = None


def vigente(precos: list[PrecoHN]) -> PrecoHN | None:
    """O preço que vale: o aprovado de data mais recente. Proposto não vale até ser aprovado."""
    aprovados = [p for p in precos if p.situacao == "aprovado"]
    return max(aprovados, key=lambda p: p.data) if aprovados else None


def vencido(p: PrecoHN, hoje: date) -> bool:
    """Passou da validade: continua valendo, mas a tela avisa para cotar de novo."""
    return p.validade is not None and p.validade < hoje


def e_mao_de_obra(material: Decimal, mao_obra: Decimal, equipamento: Decimal) -> bool:
    """Uma composição auxiliar é mão de obra quando mais da metade do custo dela é mão de obra
    (ex.: "pedreiro com encargos complementares", que leva também EPI e ferramentas)."""
    total = material + mao_obra + equipamento
    return total > 0 and mao_obra * 2 > total


PRODUTIVIDADE_MIN = Decimal(50)
PRODUTIVIDADE_MAX = Decimal(300)


def coeficiente_produtivo(coeficiente: Decimal, produtividade: Decimal) -> Decimal:
    """Coeficiente de mão de obra (h por unidade do serviço) com a produtividade da equipe HN, em % da base:
    125 = a equipe faz o serviço em 80% das horas da base. Coeficiente com até 7 casas, como a base publica."""
    if not PRODUTIVIDADE_MIN <= produtividade <= PRODUTIVIDADE_MAX:
        raise ValueError(f"produtividade de {PRODUTIVIDADE_MIN} a {PRODUTIVIDADE_MAX}% da base "
                         "(100 = igual à base; 125 = rende um quarto a mais)")
    return (coeficiente * 100 / produtividade).quantize(Decimal("0.0000001")).normalize()
