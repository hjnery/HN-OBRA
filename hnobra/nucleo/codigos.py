"""Códigos das bases: guardados como inteiro, mostrados no formato de cada base.

SINAPI: o código já é um número.
SICRO: composição tem 7 dígitos com zeros à esquerda ("0307731"); insumo tem letra + 4 dígitos
("M0798" material, "P9821" mão de obra, "E9050" e "A9335" equipamento). O insumo vira letra × 10.000 + número;
a hora improdutiva do equipamento é um preço à parte, com código próprio (E → 4, A → 6).
"""

_PREFIXO = {"E": 1, "M": 2, "P": 3, "A": 5}
_LETRA = {1: "E", 2: "M", 3: "P", 4: "E", 5: "A", 6: "A"}
_IMPRODUTIVO = {1: 4, 5: 6}
CLASSIFICACAO_SICRO = {1: "Equipamento", 2: "Material", 3: "Mão de obra", 4: "Equipamento", 5: "Equipamento",
                       6: "Equipamento"}


def sicro_insumo(texto: str) -> int:
    texto = str(texto).strip().upper()
    if len(texto) != 5 or texto[0] not in _PREFIXO or not texto[1:].isdigit():
        raise ValueError(f"código de insumo do SICRO inválido: {texto!r}")
    return _PREFIXO[texto[0]] * 10000 + int(texto[1:])


def sicro_composicao(texto: str) -> int:
    texto = str(texto).strip()
    if len(texto) != 7 or not texto.isdigit():
        raise ValueError(f"código de composição do SICRO inválido: {texto!r}")
    return int(texto)


def sicro_improdutivo(codigo: int) -> int:
    """Código do preço da hora improdutiva de um equipamento."""
    return _IMPRODUTIVO[codigo // 10000] * 10000 + codigo % 10000


def eh_improdutivo(base: str, codigo) -> bool:
    return base == "SICRO" and isinstance(codigo, int) and codigo // 10000 in (4, 6)


def texto(base: str | None, codigo) -> str:
    """Código como a base publica."""
    if base != "SICRO" or not isinstance(codigo, int):
        return "" if codigo is None else str(codigo)
    if codigo < 100000:
        return f"{_LETRA.get(codigo // 10000, '?')}{codigo % 10000:04d}"
    return f"{codigo:07d}"


def numero(base: str | None, digitado: str) -> int | None:
    """Código digitado na busca → inteiro guardado; None se não parece um código da base."""
    digitado = digitado.strip()
    if base == "SICRO":
        try:
            return sicro_insumo(digitado) if digitado[:1].isalpha() else sicro_composicao(digitado.zfill(7))
        except ValueError:
            return None
    return int(digitado) if digitado.isdigit() else None
