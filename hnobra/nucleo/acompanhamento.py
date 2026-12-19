"""Acompanhamento da obra (regras puras): valor planejado até a data de corte, valor agregado pelo avanço físico,
índices de prazo (IDP) e de custo (IDC), custo final projetado e duração restante de uma tarefa em andamento.

Valor planejado (VP): o que a linha de base previa executar até a data. Valor agregado (VA): o custo meta de cada
tarefa × % executado. Custo real (CR): o que foi gasto. IDP = VA ÷ VP; IDC = VA ÷ CR; custo final = meta ÷ IDC.
"""

from datetime import date
from decimal import ROUND_CEILING, Decimal

from hnobra.nucleo.dinheiro import Modo, arredondar

CEM = Decimal(100)
LIMITE_OK = Decimal("0.95")
LIMITE_ATENCAO = Decimal("0.85")


def _r(valor: Decimal) -> Decimal:
    return arredondar(valor, 2, Modo.ARREDONDAR)


def planejado_ate(valor: Decimal, dias: list[date], pesos: list[Decimal], corte: date) -> Decimal:
    """Parte do valor de uma tarefa prevista até a data de corte, pelos pesos dos dias dela (somam 1)."""
    return _r(valor * sum((p for d, p in zip(dias, pesos) if d <= corte), Decimal(0)))


def indicadores(bac: Decimal, pv: Decimal, ev: Decimal, ac: Decimal) -> dict:
    """Índices do valor agregado. Sem base para a conta, o índice fica None (nunca divide por zero)."""
    idp = arredondar(ev / pv, 2, Modo.ARREDONDAR) if pv > 0 else None
    idc = arredondar(ev / ac, 2, Modo.ARREDONDAR) if ac > 0 and ev > 0 else None
    return {"meta": _r(bac), "planejado": _r(pv), "agregado": _r(ev), "real": _r(ac), "idp": idp, "idc": idc,
            "fisico_previsto": _r(pv / bac * CEM) if bac > 0 else Decimal("0.00"),
            "fisico_real": _r(ev / bac * CEM) if bac > 0 else Decimal("0.00"),
            "variacao_prazo": _r(ev - pv), "variacao_custo": _r(ev - ac),
            "custo_final": _r(bac * ac / ev) if ac > 0 and ev > 0 else None}


def situacao(indice: Decimal | None) -> str:
    """Estado do índice: ok (≥ 0,95), atenção (≥ 0,85) ou problema. Sem índice ainda, ok."""
    if indice is None or indice >= LIMITE_OK:
        return "ok"
    return "atencao" if indice >= LIMITE_ATENCAO else "problema"


def restante(duracao: int, percentual: Decimal) -> int:
    """Dias que faltam numa tarefa com `percentual` executado (para cima; em andamento falta pelo menos 1)."""
    if percentual >= CEM:
        return 0
    falta = (Decimal(duracao) * (CEM - percentual) / CEM).to_integral_value(rounding=ROUND_CEILING)
    return max(int(falta), 1 if duracao > 0 else 0)
