"""Planejamento de curto prazo (regras puras): semanas do horizonte, prontidão da tarefa pelas restrições,
PPC (percentual do planejado concluído) e motivos de não conclusão.

PPC da semana = compromissos cumpridos ÷ compromissos fechados. Compromisso ainda aberto não entra na conta.
Tarefa “pronta” = sem restrição aberta; com restrição aberta e prazo vencido, “vencida”.
"""

from collections import Counter
from datetime import date, timedelta
from decimal import Decimal

from hnobra.nucleo.dinheiro import Modo, arredondar

CEM = Decimal(100)
PPC_OK = Decimal(80)
PPC_ATENCAO = Decimal(60)


def segunda(dia: date) -> date:
    return dia - timedelta(days=dia.weekday())


def semanas(inicio: date, quantas: int) -> list[tuple[date, date]]:
    """(segunda, domingo) de cada semana do horizonte, a partir da semana de `inicio`."""
    s = segunda(inicio)
    return [(s + timedelta(weeks=i), s + timedelta(weeks=i, days=6)) for i in range(quantas)]


def ppc(cumpridos: list[bool | None]) -> Decimal | None:
    fechados = [c for c in cumpridos if c is not None]
    if not fechados:
        return None
    return arredondar(Decimal(sum(1 for c in fechados if c)) / len(fechados) * CEM, 2, Modo.ARREDONDAR)


def situacao_ppc(valor: Decimal | None) -> str:
    """ok a partir de 80%, atenção de 60% a 80%, problema abaixo. Sem semana fechada ainda, ok."""
    if valor is None or valor >= PPC_OK:
        return "ok"
    return "atencao" if valor >= PPC_ATENCAO else "problema"


def prontidao(restricoes: list[dict], hoje: date) -> str:
    """pronta (nenhuma restrição aberta), restricao (aberta no prazo ou sem prazo) ou vencida (aberta e atrasada)."""
    abertas = [r for r in restricoes if not r.get("resolvida_em")]
    if not abertas:
        return "pronta"
    if any(r.get("prazo") and date.fromisoformat(r["prazo"]) < hoje for r in abertas):
        return "vencida"
    return "restricao"


def motivos(lista: list[str | None]) -> list[tuple[str, int]]:
    """Motivos de não conclusão do mais ao menos frequente (empate: ordem alfabética)."""
    c = Counter(m for m in lista if m)
    return sorted(c.items(), key=lambda x: (-x[1], x[0]))


def meta_ate(dias: list[date], pesos: list[Decimal], ate: date) -> Decimal:
    """% acumulado que o cronograma prevê para a tarefa até a data (pesos dos dias somam 1)."""
    total = sum(pesos, Decimal(0))
    if total <= 0:
        return Decimal("0.0")
    feito = sum((p for d, p in zip(dias, pesos) if d <= ate), Decimal(0))
    return min(CEM, feito / total * CEM).quantize(Decimal("0.1"))
