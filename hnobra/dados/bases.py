"""Esquema e gravação das bases oficiais em bases.sqlite.

Estrutura:
  pacote          um mês publicado de uma base (SINAPI 2026-11), com hash do arquivo de origem
  referencia      pacote × UF × regime (SD sem desoneração, CD com desoneração, SE sem encargos)
  insumo / composicao / composicao_item       cadastro do pacote (igual em todas as UF)
  insumo_preco / composicao_custo / composicao_mao_obra   valores por referência
  familia_coeficiente / manutencao
Valores decimais são gravados como texto, para não perder precisão.
"""

import hashlib
import sqlite3
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from hnobra.dados.banco import agora, novo_id
from hnobra.importadores.conferencia import Conferencia, conferir
from hnobra.importadores.sinapi import LAYOUT, REGIMES, PacoteSinapi, _sem_acento
from hnobra.nucleo.orcamento import repartir


def normalizar(texto: str) -> str:
    """Minúsculas e sem acento, para a busca não depender de acentuação nem de maiúsculas."""
    return _sem_acento(texto)

_P = "id TEXT PRIMARY KEY, criado_em TEXT NOT NULL, alterado_em TEXT NOT NULL, excluido_em TEXT"

ESQUEMA = f"""
CREATE TABLE IF NOT EXISTS pacote ({_P}, base TEXT NOT NULL, mes TEXT NOT NULL, emissao TEXT,
    layout TEXT NOT NULL, arquivo TEXT, hash TEXT NOT NULL, UNIQUE (base, mes));
CREATE TABLE IF NOT EXISTS referencia ({_P}, pacote_id TEXT NOT NULL REFERENCES pacote(id), uf TEXT NOT NULL,
    regime TEXT NOT NULL, conferidas INTEGER NOT NULL, UNIQUE (pacote_id, uf, regime));
CREATE TABLE IF NOT EXISTS insumo ({_P}, pacote_id TEXT NOT NULL REFERENCES pacote(id), codigo INTEGER NOT NULL,
    classificacao TEXT, descricao TEXT NOT NULL, unidade TEXT NOT NULL, busca TEXT NOT NULL,
    UNIQUE (pacote_id, codigo));
CREATE TABLE IF NOT EXISTS composicao ({_P}, pacote_id TEXT NOT NULL REFERENCES pacote(id), codigo INTEGER NOT NULL,
    grupo TEXT, descricao TEXT NOT NULL, unidade TEXT NOT NULL, situacao TEXT, busca TEXT NOT NULL,
    UNIQUE (pacote_id, codigo));
CREATE TABLE IF NOT EXISTS composicao_item ({_P}, pacote_id TEXT NOT NULL REFERENCES pacote(id),
    composicao INTEGER NOT NULL, tipo TEXT NOT NULL, item INTEGER NOT NULL, coeficiente TEXT NOT NULL, situacao TEXT);
CREATE TABLE IF NOT EXISTS insumo_preco ({_P}, referencia_id TEXT NOT NULL REFERENCES referencia(id),
    codigo INTEGER NOT NULL, preco TEXT, origem TEXT, atribuido_sp INTEGER NOT NULL DEFAULT 0,
    UNIQUE (referencia_id, codigo));
CREATE TABLE IF NOT EXISTS composicao_custo ({_P}, referencia_id TEXT NOT NULL REFERENCES referencia(id),
    codigo INTEGER NOT NULL, custo TEXT, pct_as TEXT, pct_mao_obra TEXT, UNIQUE (referencia_id, codigo));
CREATE TABLE IF NOT EXISTS familia_coeficiente ({_P}, pacote_id TEXT NOT NULL REFERENCES pacote(id),
    familia INTEGER NOT NULL, insumo INTEGER NOT NULL, categoria TEXT, uf TEXT NOT NULL, coeficiente TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS manutencao ({_P}, pacote_id TEXT NOT NULL REFERENCES pacote(id), referencia TEXT,
    tipo TEXT, codigo INTEGER, descricao TEXT, manutencao TEXT);
CREATE INDEX IF NOT EXISTS ix_item_comp ON composicao_item (pacote_id, composicao);
CREATE INDEX IF NOT EXISTS ix_insumo_desc ON insumo (pacote_id, descricao);
CREATE INDEX IF NOT EXISTS ix_comp_desc ON composicao (pacote_id, descricao);
"""


class ImportacaoRecusada(Exception):
    """Conferência falhou ou referência já importada; nada foi gravado."""


@dataclass
class ResultadoImportacao:
    base: str
    mes: str
    ufs: tuple[str, ...]
    conferencias: list[Conferencia]


def criar_esquema(con: sqlite3.Connection) -> None:
    con.executescript(ESQUEMA)


def hash_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def _linhas(dados):
    momento = agora()
    return [(novo_id(), momento, momento, *d) for d in dados]


def gravar_sinapi(con: sqlite3.Connection, pacote: PacoteSinapi, arquivo: Path) -> ResultadoImportacao:
    """Confere e grava as UF do pacote. Tudo ou nada: qualquer divergência desfaz a gravação."""
    criar_esquema(con)
    conferencias = [conferir(pacote, uf, regime) for uf in pacote.ufs for regime in REGIMES]
    reprovadas = [c for c in conferencias if not c.aprovada]
    if reprovadas:
        detalhe = "; ".join(f"{c.uf}/{c.regime}: {len(c.divergentes)} divergências, {c.conferidas} conferidas"
                            for c in reprovadas)
        raise ImportacaoRecusada(f"conferência reprovada — {detalhe}")

    momento = agora()
    with con:  # transação única
        linha = con.execute("SELECT id FROM pacote WHERE base='SINAPI' AND mes=? AND excluido_em IS NULL",
                            (pacote.mes,)).fetchone()
        if linha:
            pacote_id = linha[0]
        else:
            pacote_id = novo_id()
            con.execute("INSERT INTO pacote VALUES (?,?,?,NULL,'SINAPI',?,?,?,?,?)",
                        (pacote_id, momento, momento, pacote.mes, pacote.emissao, LAYOUT, Path(arquivo).name,
                         hash_arquivo(arquivo)))
            con.executemany("INSERT INTO insumo VALUES (?,?,?,NULL,?,?,?,?,?,?)", _linhas(
                (pacote_id, c, *v, normalizar(v[1])) for c, v in pacote.insumos.items()))
            con.executemany("INSERT INTO composicao VALUES (?,?,?,NULL,?,?,?,?,?,?,?)", _linhas(
                (pacote_id, c, *v, normalizar(v[1])) for c, v in pacote.composicoes.items()))
            con.executemany("INSERT INTO composicao_item VALUES (?,?,?,NULL,?,?,?,?,?,?)", _linhas(
                (pacote_id, comp, tipo, item, str(coef), sit) for comp, tipo, item, coef, sit in pacote.itens))
            con.executemany("INSERT INTO manutencao VALUES (?,?,?,NULL,?,?,?,?,?,?)", _linhas(
                (pacote_id, *m) for m in pacote.manutencoes))

        for uf in pacote.ufs:
            if con.execute("SELECT 1 FROM referencia WHERE pacote_id=? AND uf=? AND excluido_em IS NULL",
                           (pacote_id, uf)).fetchone():
                raise ImportacaoRecusada(f"SINAPI {pacote.mes} {uf} já importado")
            con.executemany("INSERT INTO familia_coeficiente VALUES (?,?,?,NULL,?,?,?,?,?,?)", _linhas(
                (pacote_id, fam, ins, cat, uf, str(coefs[uf])) for fam, ins, cat, coefs in pacote.familias
                if uf in coefs))
            for regime in REGIMES:
                conf = next(c for c in conferencias if c.uf == uf and c.regime == regime)
                ref_id = novo_id()
                con.execute("INSERT INTO referencia VALUES (?,?,?,NULL,?,?,?,?)",
                            (ref_id, momento, momento, pacote_id, uf, regime, conf.conferidas))
                con.executemany("INSERT INTO insumo_preco VALUES (?,?,?,NULL,?,?,?,?,?)", _linhas(
                    (ref_id, c, None if p is None else str(p), o, int(sp))
                    for c, (p, o, sp) in pacote.precos[(uf, regime)].items()))
                mo = pacote.mao_de_obra.get((uf, regime), {})
                con.executemany("INSERT INTO composicao_custo VALUES (?,?,?,NULL,?,?,?,?,?)", _linhas(
                    (ref_id, c, None if v is None else str(v), str(pas),
                     None if mo.get(c) is None else str(mo[c]))
                    for c, (v, pas) in pacote.custos[(uf, regime)].items()))
    return ResultadoImportacao("SINAPI", pacote.mes, pacote.ufs, conferencias)


def listar_referencias(con: sqlite3.Connection) -> list[dict]:
    criar_esquema(con)
    sql = """SELECT p.base, p.mes, r.uf, r.regime, r.conferidas, r.criado_em FROM referencia r
             JOIN pacote p ON p.id = r.pacote_id WHERE r.excluido_em IS NULL ORDER BY p.mes DESC, r.uf, r.regime"""
    chaves = ("base", "mes", "uf", "regime", "conferidas", "importado_em")
    return [dict(zip(chaves, l)) for l in con.execute(sql)]


def buscar(con: sqlite3.Connection, termos: str, tipo: str, uf: str, regime: str, mes: str | None = None,
           limite: int = 200) -> list[dict]:
    """Busca por código ou por palavras (todas devem aparecer na descrição, sem importar a ordem)."""
    criar_esquema(con)
    if mes is None:
        linha = con.execute("""SELECT p.mes FROM referencia r JOIN pacote p ON p.id=r.pacote_id
                               WHERE r.uf=? AND r.regime=? AND r.excluido_em IS NULL ORDER BY p.mes DESC LIMIT 1""",
                            (uf, regime)).fetchone()
        if not linha:
            return []
        mes = linha[0]
    ref = con.execute("""SELECT r.id, p.id FROM referencia r JOIN pacote p ON p.id=r.pacote_id
                         WHERE p.base='SINAPI' AND p.mes=? AND r.uf=? AND r.regime=? AND r.excluido_em IS NULL""",
                      (mes, uf, regime)).fetchone()
    if not ref:
        return []
    ref_id, pacote_id = ref
    palavras = termos.split()
    if tipo == "insumo":
        base = """SELECT i.codigo, i.descricao, i.unidade, ip.preco, i.classificacao FROM insumo i
                  LEFT JOIN insumo_preco ip ON ip.codigo=i.codigo AND ip.referencia_id=? WHERE i.pacote_id=?"""
        chaves = ("codigo", "descricao", "unidade", "valor", "classe")
        col = "i"
    else:
        base = """SELECT c.codigo, c.descricao, c.unidade, cc.custo, c.grupo FROM composicao c
                  LEFT JOIN composicao_custo cc ON cc.codigo=c.codigo AND cc.referencia_id=? WHERE c.pacote_id=?"""
        chaves = ("codigo", "descricao", "unidade", "valor", "classe")
        col = "c"
    params: list = [ref_id, pacote_id]
    if len(palavras) == 1 and palavras[0].isdigit():
        base += f" AND {col}.codigo=?"
        params.append(int(palavras[0]))
    else:
        for p in palavras:
            base += f" AND {col}.busca LIKE ?"
            params.append(f"%{normalizar(p)}%")
    base += f" ORDER BY {col}.descricao LIMIT ?"
    params.append(limite)
    return [dict(zip(chaves, l)) | {"mes": mes, "uf": uf, "regime": regime} for l in con.execute(base, params)]


def itens_composicao(con: sqlite3.Connection, codigo: int, uf: str, regime: str, mes: str) -> list[dict]:
    """Abertura analítica de uma composição, com preço/custo de cada item na referência."""
    ref = con.execute("""SELECT r.id, p.id FROM referencia r JOIN pacote p ON p.id=r.pacote_id
                         WHERE p.mes=? AND r.uf=? AND r.regime=? AND r.excluido_em IS NULL""",
                      (mes, uf, regime)).fetchone()
    if not ref:
        return []
    ref_id, pacote_id = ref
    sql = """SELECT ci.tipo, ci.item, COALESCE(i.descricao, c.descricao), COALESCE(i.unidade, c.unidade),
                    ci.coeficiente, COALESCE(ip.preco, cc.custo), COALESCE(ip.atribuido_sp, 0)
             FROM composicao_item ci
             LEFT JOIN insumo i ON ci.tipo='INSUMO' AND i.pacote_id=ci.pacote_id AND i.codigo=ci.item
             LEFT JOIN insumo_preco ip ON ci.tipo='INSUMO' AND ip.referencia_id=? AND ip.codigo=ci.item
             LEFT JOIN composicao c ON ci.tipo='COMPOSICAO' AND c.pacote_id=ci.pacote_id AND c.codigo=ci.item
             LEFT JOIN composicao_custo cc ON ci.tipo='COMPOSICAO' AND cc.referencia_id=? AND cc.codigo=ci.item
             WHERE ci.pacote_id=? AND ci.composicao=? ORDER BY ci.rowid"""
    chaves = ("tipo", "codigo", "descricao", "unidade", "coeficiente", "preco", "atribuido_sp")
    return [dict(zip(chaves, l)) for l in con.execute(sql, (ref_id, ref_id, pacote_id, codigo))]


# ---------------------------------------------------------------- consultas para o orçamento

def _referencia(con: sqlite3.Connection, base: str, uf: str, regime: str, mes: str) -> tuple[str, str] | None:
    """(id da referência, id do pacote) ou None se o mês/UF/regime não foi importado."""
    return con.execute("""SELECT r.id, p.id FROM referencia r JOIN pacote p ON p.id=r.pacote_id
                          WHERE p.base=? AND p.mes=? AND r.uf=? AND r.regime=? AND r.excluido_em IS NULL""",
                       (base, mes, uf, regime)).fetchone()


def classe_insumo(classificacao: str | None) -> str:
    """Classe de custo do insumo pela classificação do SINAPI."""
    c = normalizar(classificacao or "")
    if c.startswith("mao de obra") or c.startswith("encargos complementares"):
        return "mao_obra"
    if c.startswith("equipamento"):
        return "equipamento"
    return "material"


def explodir(con: sqlite3.Connection, base: str, uf: str, regime: str, mes: str, codigo: int) -> dict[int, Decimal]:
    """Insumos de uma composição, descendo pelas auxiliares: código do insumo -> coeficiente total."""
    ref = _referencia(con, base, uf, regime, mes)
    if not ref:
        return {}
    pacote_id = ref[1]
    memo: dict[int, dict[int, Decimal]] = {}

    def descer(comp: int, caminho: tuple[int, ...]) -> dict[int, Decimal]:
        if comp in memo:
            return memo[comp]
        if comp in caminho:
            raise ValueError(f"composição {comp} depende dela mesma")
        total: dict[int, Decimal] = {}
        for tipo, item, coef in con.execute(
                "SELECT tipo, item, coeficiente FROM composicao_item WHERE pacote_id=? AND composicao=?",
                (pacote_id, comp)).fetchall():
            coef = Decimal(coef)
            parcela = {item: Decimal(1)} if tipo == "INSUMO" else descer(item, caminho + (comp,))
            for insumo, c in parcela.items():
                total[insumo] = total.get(insumo, Decimal(0)) + coef * c
        memo[comp] = total
        return total

    return descer(codigo, ())


def insumos_da_referencia(con: sqlite3.Connection, base: str, uf: str, regime: str, mes: str,
                          codigos: set[int]) -> dict[int, dict]:
    """Descrição, unidade, classe e preço dos insumos pedidos."""
    ref = _referencia(con, base, uf, regime, mes)
    if not ref or not codigos:
        return {}
    marcas = ",".join("?" * len(codigos))
    sql = f"""SELECT i.codigo, i.descricao, i.unidade, i.classificacao, ip.preco FROM insumo i
              LEFT JOIN insumo_preco ip ON ip.codigo=i.codigo AND ip.referencia_id=?
              WHERE i.pacote_id=? AND i.codigo IN ({marcas})"""
    return {c: {"descricao": d, "unidade": u, "classe": classe_insumo(cl), "preco": None if p is None else Decimal(p)}
            for c, d, u, cl, p in con.execute(sql, (ref[0], ref[1], *codigos))}


def servico(con: sqlite3.Connection, base: str, uf: str, regime: str, mes: str, tipo: str, codigo: int) -> dict | None:
    """Composição ou insumo pronto para entrar num orçamento: descrição, unidade e custo unitário repartido.

    Devolve None se o código não existe na referência; `custos` é None quando não há preço publicado.
    """
    ref = _referencia(con, base, uf, regime, mes)
    if not ref:
        return None
    if tipo == "INSUMO":
        achado = insumos_da_referencia(con, base, uf, regime, mes, {codigo}).get(codigo)
        if not achado:
            return None
        custos = None if achado["preco"] is None else repartir(achado["preco"], {achado["classe"]: Decimal(1)})
        return {"descricao": achado["descricao"], "unidade": achado["unidade"], "custos": custos}
    linha = con.execute("""SELECT c.descricao, c.unidade, cc.custo FROM composicao c
                           LEFT JOIN composicao_custo cc ON cc.codigo=c.codigo AND cc.referencia_id=?
                           WHERE c.pacote_id=? AND c.codigo=?""", (ref[0], ref[1], codigo)).fetchone()
    if not linha:
        return None
    descricao, unidade, custo = linha
    if not custo or Decimal(custo) == 0:
        return {"descricao": descricao, "unidade": unidade, "custos": None}
    coeficientes = explodir(con, base, uf, regime, mes, codigo)
    insumos = insumos_da_referencia(con, base, uf, regime, mes, set(coeficientes))
    brutos: dict[str, Decimal] = {}
    for cod, coef in coeficientes.items():
        dado = insumos.get(cod)
        if dado and dado["preco"] is not None:
            brutos[dado["classe"]] = brutos.get(dado["classe"], Decimal(0)) + coef * dado["preco"]
    return {"descricao": descricao, "unidade": unidade, "custos": repartir(Decimal(custo), brutos)}


def custo_unitario(con: sqlite3.Connection, base: str, uf: str, regime: str, mes: str, tipo: str,
                   codigo: int) -> Decimal | None:
    """Só o custo publicado (composição) ou o preço (insumo); None se não houver."""
    ref = _referencia(con, base, uf, regime, mes)
    if not ref:
        return None
    tabela, coluna = ("insumo_preco", "preco") if tipo == "INSUMO" else ("composicao_custo", "custo")
    linha = con.execute(f"SELECT {coluna} FROM {tabela} WHERE referencia_id=? AND codigo=?", (ref[0], codigo)).fetchone()
    return Decimal(linha[0]) if linha and linha[0] and Decimal(linha[0]) != 0 else None
