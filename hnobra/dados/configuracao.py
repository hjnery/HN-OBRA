"""Configurações gravadas no banco das obras (viajam com o backup): pares chave → valor em JSON."""

import json
import sqlite3

from decimal import Decimal, InvalidOperation

from hnobra.dados.banco import agora, novo_id
from hnobra.nucleo.bdi import FAIXAS

LIMITES_PADRAO = {"mercado_ok": "10", "mercado_atencao": "25", "mercado_meses": 6, "abc_a": "80", "abc_b": "95"}
_ROTULO = {"mercado_ok": "limite verde do mercado", "mercado_atencao": "limite amarelo do mercado",
           "mercado_meses": "meses de validade do preço de mercado", "abc_a": "limite A da curva ABC",
           "abc_b": "limite B da curva ABC"}


class ConfiguracaoInvalida(ValueError):
    pass


def ler(con: sqlite3.Connection, chave: str, padrao=None):
    linha = con.execute("SELECT valor FROM configuracao WHERE chave=? AND excluido_em IS NULL", (chave,)).fetchone()
    return json.loads(linha[0]) if linha else padrao


def gravar(con: sqlite3.Connection, chave: str, valor) -> None:
    momento, texto = agora(), json.dumps(valor, ensure_ascii=False)
    with con:
        if con.execute("UPDATE configuracao SET valor=?, alterado_em=?, excluido_em=NULL WHERE chave=?",
                       (texto, momento, chave)).rowcount == 0:
            con.execute("INSERT INTO configuracao (id, criado_em, alterado_em, chave, valor) VALUES (?,?,?,?,?)",
                        (novo_id(), momento, momento, chave, texto))


def _numero(valor, rotulo: str) -> Decimal:
    try:
        d = Decimal(str(valor).strip().replace(",", "."))
    except (InvalidOperation, ValueError) as erro:
        raise ConfiguracaoInvalida(f"{rotulo}: “{valor}” não é um número") from erro
    if not d.is_finite() or d < 0:
        raise ConfiguracaoInvalida(f"{rotulo}: valor inválido ({valor})")
    return d


def limites(con: sqlite3.Connection) -> dict:
    """Limites de alerta do mercado (% e meses) e da curva ABC (% acumulado), com os padrões da especificação."""
    return LIMITES_PADRAO | (ler(con, "limites", {}) or {})


def salvar_limites(con: sqlite3.Connection, dados: dict) -> dict:
    if dados.get("padrao"):
        gravar(con, "limites", {})
        return limites(con)
    novo = limites(con)
    for campo, valor in dados.items():
        if campo not in LIMITES_PADRAO:
            raise ConfiguracaoInvalida(f"limite desconhecido: {campo}")
        if campo == "mercado_meses":
            if isinstance(valor, bool) or not str(valor).strip().isdigit() or not 1 <= int(valor) <= 60:
                raise ConfiguracaoInvalida(f"{_ROTULO[campo]}: informe de 1 a 60 meses")
            novo[campo] = int(valor)
        else:
            novo[campo] = format(_numero(valor, _ROTULO[campo]).normalize(), "f")
    ok, atencao, a, b = (Decimal(novo[c]) for c in ("mercado_ok", "mercado_atencao", "abc_a", "abc_b"))
    if ok >= atencao:
        raise ConfiguracaoInvalida("o limite verde do mercado precisa ser menor que o limite amarelo")
    if a >= b:
        raise ConfiguracaoInvalida("o limite A da curva ABC precisa ser menor que o limite B")
    if b > 100:
        raise ConfiguracaoInvalida("o limite B da curva ABC não pode passar de 100%")
    gravar(con, "limites", novo)
    return novo


def faixas_bdi(con: sqlite3.Connection) -> dict[str, dict[str, tuple[Decimal, Decimal, Decimal]]]:
    """Faixas de referência do BDI por perfil: as do Acórdão TCU 2622/2013, trocadas pelas que o usuário gravou."""
    proprias = ler(con, "faixas_bdi", {}) or {}
    return {perfil: {nome: tuple(Decimal(v) for v in proprias.get(perfil, {}).get(nome, ())) or faixa
                     for nome, faixa in faixas.items()} for perfil, faixas in FAIXAS.items()}


def faixas_bdi_dict(con: sqlite3.Connection) -> dict:
    proprias = ler(con, "faixas_bdi", {}) or {}
    saida: dict = {perfil: {nome: [format(v, "f") for v in faixa] for nome, faixa in faixas.items()}
                   for perfil, faixas in faixas_bdi(con).items()}
    saida["proprias"] = sorted(f"{perfil}.{nome}" for perfil, nomes in proprias.items() for nome in nomes)
    return saida


def salvar_faixas_bdi(con: sqlite3.Connection, dados: dict) -> dict:
    if dados.get("padrao"):
        gravar(con, "faixas_bdi", {})
        return faixas_bdi_dict(con)
    proprias = ler(con, "faixas_bdi", {}) or {}
    for perfil, nomes in dados.items():
        if perfil not in FAIXAS or not isinstance(nomes, dict):
            raise ConfiguracaoInvalida(f"perfil de BDI desconhecido: {perfil} (use {', '.join(FAIXAS)})")
        for nome, valores in nomes.items():
            if nome not in FAIXAS[perfil]:
                raise ConfiguracaoInvalida(f"{perfil}: componente desconhecido: {nome}")
            if valores is None:  # volta este componente à faixa do TCU
                proprias.get(perfil, {}).pop(nome, None)
                continue
            if not isinstance(valores, list) or len(valores) != 3:
                raise ConfiguracaoInvalida(f"{perfil}.{nome}: informe mínimo, médio e máximo")
            faixa = [_numero(v, f"{perfil}.{nome}") for v in valores]
            if not faixa[0] <= faixa[1] <= faixa[2]:
                raise ConfiguracaoInvalida(f"{perfil}.{nome}: mínimo, médio e máximo precisam estar em ordem crescente")
            proprias.setdefault(perfil, {})[nome] = [format(v.quantize(Decimal("0.01")), "f") for v in faixa]
    gravar(con, "faixas_bdi", {p: n for p, n in proprias.items() if n})
    return faixas_bdi_dict(con)
