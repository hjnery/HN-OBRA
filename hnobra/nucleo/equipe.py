"""Composição da equipe: nome da função, o que é gente (e não encargo), horas espalhadas pelos dias e pessoas."""

import re
from decimal import ROUND_CEILING, Decimal

_ENCARGOS = ("EPI", "FERRAMENTAS", "ALIMENTACAO", "SEGURO", "EXAMES", "TRANSPORTE", "CURSO")
_SUFIXOS = re.compile(r"\s*(\((HORISTA|MENSALISTA)\)|COM ENCARGOS COMPLEMENTARES)\s*$", re.IGNORECASE)


def e_gente(descricao: str) -> bool:
    """Insumo de mão de obra que é um profissional; encargos complementares (EPI, alimentação…) não são."""
    nome = descricao.upper().strip()
    return "ENCARGOS COMPLEMENTARES)" not in nome and not nome.startswith(_ENCARGOS)


def funcao(descricao: str) -> str:
    """“PEDREIRO (HORISTA)” → “Pedreiro”: tira horista/mensalista e “com encargos complementares”."""
    nome = descricao.strip()
    while True:
        limpo = _SUFIXOS.sub("", nome).strip()
        if limpo == nome:
            break
        nome = limpo
    return nome[:1].upper() + nome[1:].lower()


def pessoas(horas: Decimal, horas_dia: Decimal) -> int:
    """Profissionais para fazer `horas` num dia de `horas_dia` horas, arredondado para cima."""
    if horas <= 0 or horas_dia <= 0:
        return 0
    return int((horas / horas_dia).to_integral_value(rounding=ROUND_CEILING))


def espalhar(horas: Decimal, pesos: list[Decimal]) -> list[Decimal]:
    """Reparte as horas na proporção dos pesos; a última parte fecha o total exato."""
    total = sum(pesos, Decimal(0))
    if total <= 0:
        return [horas] + [Decimal(0)] * (len(pesos) - 1) if pesos else []
    partes = [horas * p / total for p in pesos[:-1]]
    return partes + [horas - sum(partes, Decimal(0))]
