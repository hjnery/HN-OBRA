"""Comparação do preço oficial com o mercado e regra de uso do preço de mercado.

Fontes fortes: nota fiscal (base própria HN) e cotação de fornecedor. Pesquisa web é fraca: só entra na
mediana quando não há fonte forte, e então o resultado é apenas indicativo.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from hnobra.nucleo.dinheiro import Modo, arredondar

TIPOS_FONTE = ("nf", "cotacao", "web")
MINIMO_COTACOES = 3
MINIMO_FONTES_LICITACAO = 3


@dataclass(frozen=True)
class Fonte:
    preco: Decimal
    tipo: str  # "nf" | "cotacao" | "web"
    data: date


@dataclass(frozen=True)
class Comparacao:
    mediana: Decimal | None
    fontes: int  # fontes usadas na mediana
    fontes_web: int
    mais_recente: date | None
    dif_pct: Decimal | None  # (mediana − oficial) ÷ oficial, em %
    estado: str | None  # "ok" (verde) | "atencao" (amarelo) | "erro" (vermelho)
    desatualizado: bool  # a fonte mais recente tem mais de `meses` meses
    indicativa: bool  # só pesquisa web
    utilizavel: bool  # pode virar preço de orçamento: 1 nota fiscal ou 3 cotações
    motivo: str  # por que não é utilizável


def _meses_atras(dia: date, meses: int) -> date:
    total = dia.year * 12 + dia.month - 1 - meses
    ano, mes = divmod(total, 12)
    ultimo = [31, 29 if ano % 4 == 0 and (ano % 100 != 0 or ano % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mes]
    return date(ano, mes + 1, min(dia.day, ultimo))


def mediana(precos: list[Decimal]) -> Decimal:
    ordenados = sorted(precos)
    meio = len(ordenados) // 2
    if len(ordenados) % 2:
        return ordenados[meio]
    return arredondar((ordenados[meio - 1] + ordenados[meio]) / 2, 2, Modo.ARREDONDAR)


def comparar(oficial: Decimal | None, fontes: list[Fonte], hoje: date, limite_ok: Decimal = Decimal(10),
             limite_atencao: Decimal = Decimal(25), meses: int = 6) -> Comparacao:
    fortes = [f for f in fontes if f.tipo != "web"]
    web = [f for f in fontes if f.tipo == "web"]
    usadas = fortes or web
    if not usadas:
        return Comparacao(None, 0, 0, None, None, None, False, False, False, "sem preço de mercado")
    med = mediana([f.preco for f in usadas])
    dif = estado = None
    if oficial:
        dif = arredondar((med - oficial) * 100 / oficial, 2, Modo.ARREDONDAR)
        estado = "ok" if abs(dif) <= limite_ok else "atencao" if abs(dif) <= limite_atencao else "erro"
    recente = max(f.data for f in usadas)
    notas = sum(1 for f in fortes if f.tipo == "nf")
    cotacoes = len(fortes) - notas
    if not fortes:
        motivo = "só há pesquisa web, que é apenas indicativa"
    elif notas == 0 and cotacoes < MINIMO_COTACOES:
        motivo = f"são necessárias {MINIMO_COTACOES} cotações (há {cotacoes}) ou uma nota fiscal"
    else:
        motivo = ""
    return Comparacao(med, len(usadas), len(web), recente, dif, estado, recente < _meses_atras(hoje, meses),
                      not fortes, not motivo, motivo)


def pode_usar_mercado(modo: str, tipo_orcamento: str, tem_oficial: bool, fontes: int) -> tuple[bool, str]:
    """Se o preço de mercado pode entrar no orçamento. O meta é o custo real da HN e sempre pode.

    No orçamento de venda em modo licitação vale o art. 23, § 2º, da Lei 14.133/2021: a referência é a base
    oficial; mercado só cobre item sem referência, com pelo menos 3 fontes documentadas.
    """
    if tipo_orcamento == "meta" or modo != "licitacao":
        return True, ""
    if tem_oficial:
        return False, ("modo licitação: o preço de referência é o da base oficial (art. 23, § 2º, da Lei 14.133/2021); "
                       "o preço de mercado é só informativo. Use-o no orçamento meta.")
    if fontes < MINIMO_FONTES_LICITACAO:
        return False, (f"modo licitação: item sem referência oficial precisa de {MINIMO_FONTES_LICITACAO} fontes "
                       f"documentadas (há {fontes})")
    return True, ""
