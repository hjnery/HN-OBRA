"""Colar do Excel: lê linhas copiadas de uma planilha e acha, em cada uma, o código do serviço e a quantidade.

Cada linha colada vem com as células separadas por tabulação (ou ponto e vírgula, se veio de um CSV). O código é a
primeira célula que parece um código da base; a quantidade é a última célula numérica que não é o código. Número
com vírgula segue o Excel em português (1.234,56); sem vírgula, o ponto é decimal (12.5).
"""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from hnobra.nucleo import codigos

_NUMERO = re.compile(r"^-?\d[\d.]*(,\d+)?$|^-?\d+(\.\d+)?$")


@dataclass(frozen=True)
class LinhaColada:
    n: int  # número da linha no texto colado (linhas em branco contam)
    codigo: int | None
    quantidade: Decimal | None
    problema: str  # vazio quando a linha pode entrar
    texto: str = ""


def _numero(celula: str) -> Decimal | None:
    celula = celula.strip()
    if not _NUMERO.match(celula):
        return None
    try:
        return Decimal(celula.replace(".", "").replace(",", ".") if "," in celula else celula)
    except InvalidOperation:
        return None


def ler(texto: str, base: str) -> list[LinhaColada]:
    saida = []
    for n, linha in enumerate(texto.replace("\r\n", "\n").replace("\r", "\n").split("\n"), 1):
        if not linha.strip():
            continue
        celulas = [c.strip() for c in linha.split("\t" if "\t" in linha else ";")]
        resumo = " · ".join(c for c in celulas if c)[:80]
        onde = next((i for i, c in enumerate(celulas) if c and codigos.numero(base, c) is not None), None)
        if onde is None:
            saida.append(LinhaColada(n, None, None, "sem código de composição ou insumo", resumo))
            continue
        codigo = codigos.numero(base, celulas[onde])
        numeros = [q for i, c in enumerate(celulas) if i != onde and (q := _numero(c)) is not None]
        if not numeros:
            saida.append(LinhaColada(n, codigo, None, "sem quantidade", resumo))
        elif numeros[-1] <= 0:
            saida.append(LinhaColada(n, codigo, None, "quantidade precisa ser maior que zero", resumo))
        else:
            saida.append(LinhaColada(n, codigo, numeros[-1], "", resumo))
    return saida
