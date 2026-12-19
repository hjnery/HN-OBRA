"""Esquema e gravação das bases oficiais em bases.sqlite.

Estrutura:
  pacote          um mês publicado de uma base (SINAPI 2026-11), com hash do arquivo de origem; o SICRO publica um
                  pacote por UF, então lá o pacote também guarda a UF
  sicro_composicao / sicro_item    estrutura própria do SICRO (produção da equipe, FIC, seções A a F)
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
from hnobra.importadores import sicro as importador_sicro
from hnobra.importadores.sinapi import LAYOUT, REGIMES, PacoteSinapi, _sem_acento
from hnobra.nucleo import codigos
from hnobra.nucleo import sicro as regra_sicro
from hnobra.nucleo.orcamento import repartir


def normalizar(texto: str) -> str:
    """Minúsculas e sem acento, para a busca não depender de acentuação nem de maiúsculas."""
    return _sem_acento(texto)

_P = "id TEXT PRIMARY KEY, criado_em TEXT NOT NULL, alterado_em TEXT NOT NULL, excluido_em TEXT"

ESQUEMA = f"""
CREATE TABLE IF NOT EXISTS pacote ({_P}, base TEXT NOT NULL, mes TEXT NOT NULL, emissao TEXT,
    layout TEXT NOT NULL, arquivo TEXT, hash TEXT NOT NULL, uf TEXT NOT NULL DEFAULT '', UNIQUE (base, mes, uf));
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
CREATE TABLE IF NOT EXISTS sicro_composicao ({_P}, pacote_id TEXT NOT NULL REFERENCES pacote(id),
    codigo INTEGER NOT NULL, producao TEXT NOT NULL, fic TEXT, UNIQUE (pacote_id, codigo));
CREATE TABLE IF NOT EXISTS sicro_item ({_P}, pacote_id TEXT NOT NULL REFERENCES pacote(id), composicao INTEGER NOT NULL,
    ordem INTEGER NOT NULL, secao TEXT NOT NULL, tipo TEXT NOT NULL, item INTEGER NOT NULL, quantidade TEXT NOT NULL,
    operativa TEXT, improdutiva TEXT, item_improdutivo INTEGER, descricao TEXT, ln INTEGER, rp INTEGER, pav INTEGER,
    fe INTEGER);
CREATE INDEX IF NOT EXISTS ix_sicro_item ON sicro_item (pacote_id, composicao);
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
    _migrar_pacote(con)
    con.executescript(ESQUEMA)


def _migrar_pacote(con: sqlite3.Connection) -> None:
    """Bancos criados antes do SICRO: o pacote passa a guardar a UF e a ser único por (base, mês, UF)."""
    colunas = [l[1] for l in con.execute("PRAGMA table_info(pacote)")]
    if not colunas or "uf" in colunas:
        return
    con.commit()
    chaves = con.execute("PRAGMA foreign_keys").fetchone()[0]
    con.execute("PRAGMA foreign_keys=OFF")  # recriar a tabela não pode apagar o que aponta para ela
    try:
        with con:
            con.execute(f"""CREATE TABLE pacote_novo ({_P}, base TEXT NOT NULL, mes TEXT NOT NULL, emissao TEXT,
                layout TEXT NOT NULL, arquivo TEXT, hash TEXT NOT NULL, uf TEXT NOT NULL DEFAULT '',
                UNIQUE (base, mes, uf))""")
            con.execute("INSERT INTO pacote_novo SELECT id, criado_em, alterado_em, excluido_em, base, mes, emissao, "
                        "layout, arquivo, hash, '' FROM pacote")
            con.execute("DROP TABLE pacote")
            con.execute("ALTER TABLE pacote_novo RENAME TO pacote")
    finally:
        con.execute(f"PRAGMA foreign_keys={'ON' if chaves else 'OFF'}")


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
            con.execute("INSERT INTO pacote VALUES (?,?,?,NULL,'SINAPI',?,?,?,?,?,'')",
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


def gravar_sicro(con: sqlite3.Connection, pacote: importador_sicro.PacoteSicro, arquivo: Path) -> ResultadoImportacao:
    """Confere e grava o pacote de uma UF do SICRO. Tudo ou nada: qualquer divergência impede a gravação.

    Além da estrutura própria do SICRO, grava cada composição em forma linear (coeficiente por unidade de serviço)
    em `composicao_item`, para que a explosão em insumos, a curva ABC e o mercado funcionem como no SINAPI.
    """
    criar_esquema(con)
    conferencias = importador_sicro.conferir(pacote)
    reprovadas = [c for c in conferencias if not c.aprovada]
    if reprovadas:
        detalhe = "; ".join(
            f"{c.uf}/{c.regime}: {len(c.divergentes)} divergências ({', '.join(codigos.texto('SICRO', d[0]) for d in c.divergentes[:5])}"
            f"{'…' if len(c.divergentes) > 5 else ''}), {c.conferidas} conferidas" for c in reprovadas)
        raise ImportacaoRecusada(f"conferência reprovada — {detalhe}")

    momento = agora()
    with con:  # transação única
        if con.execute("SELECT 1 FROM pacote WHERE base='SICRO' AND mes=? AND uf=? AND excluido_em IS NULL",
                       (pacote.mes, pacote.uf)).fetchone():
            raise ImportacaoRecusada(f"SICRO {pacote.mes} {pacote.uf} já importado")
        pacote_id = novo_id()
        con.execute("INSERT INTO pacote VALUES (?,?,?,NULL,'SICRO',?,?,?,?,?,?)",
                    (pacote_id, momento, momento, pacote.mes, pacote.emissao, importador_sicro.LAYOUT,
                     Path(arquivo).name, hash_arquivo(arquivo), pacote.uf))
        con.executemany("INSERT INTO insumo VALUES (?,?,?,NULL,?,?,?,?,?,?)", _linhas(
            (pacote_id, c, *v, normalizar(v[1])) for c, v in pacote.insumos.items()))
        con.executemany("INSERT INTO composicao VALUES (?,?,?,NULL,?,?,?,?,?,?,?)", _linhas(
            (pacote_id, c, *v, None, normalizar(v[1])) for c, v in pacote.composicoes.items()))
        con.executemany("INSERT INTO composicao_item VALUES (?,?,?,NULL,?,?,?,?,?,?)", _linhas(
            (pacote_id, comp, tipo, item, str(coef), None)
            for comp, estrutura in pacote.estrutura.items() for tipo, item, coef in regra_sicro.coeficientes(estrutura)))
        con.executemany("INSERT INTO sicro_composicao VALUES (?,?,?,NULL,?,?,?,?)", _linhas(
            (pacote_id, c, str(e.producao), None if e.fic is None else str(e.fic)) for c, e in pacote.estrutura.items()))
        itens = []
        for comp, e in pacote.estrutura.items():
            adicionais = iter(pacote.adicionais.get(comp, ()))
            for n, l in enumerate(e.linhas):
                itens.append((pacote_id, comp, n, l.secao, l.tipo, l.codigo, str(l.quantidade),
                              None if l.operativa is None else str(l.operativa),
                              None if l.improdutiva is None else str(l.improdutiva), l.codigo_improdutivo,
                              next(adicionais) if l.tipo == "ADICIONAL" else None, None, None, None, None))
            for n, (tipo, item, quantidade, ln, rp, pav, fe) in enumerate(pacote.transporte.get(comp, ()), len(e.linhas)):
                itens.append((pacote_id, comp, n, "F", tipo, item, str(quantidade), None, None, None, None, ln, rp, pav, fe))
        con.executemany("INSERT INTO sicro_item VALUES (?,?,?,NULL,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", _linhas(itens))
        for regime in importador_sicro.REGIMES:
            conf = next(c for c in conferencias if c.regime == regime)
            ref_id = novo_id()
            con.execute("INSERT INTO referencia VALUES (?,?,?,NULL,?,?,?,?)",
                        (ref_id, momento, momento, pacote_id, pacote.uf, regime, conf.conferidas))
            con.executemany("INSERT INTO insumo_preco VALUES (?,?,?,NULL,?,?,?,?,?)", _linhas(
                (ref_id, c, None if p is None else str(p), None, 0) for c, p in pacote.precos[regime].items()))
            con.executemany("INSERT INTO composicao_custo VALUES (?,?,?,NULL,?,?,?,?,?)", _linhas(
                (ref_id, c, None if v is None else str(v), "0", None) for c, v in pacote.custos[regime].items()))
    return ResultadoImportacao("SICRO", pacote.mes, pacote.ufs, conferencias)


def gravar_planilha(con: sqlite3.Connection, pacote, arquivo: Path) -> ResultadoImportacao:
    """Grava uma base vinda da planilha no modelo HN (`hnobra.importadores.planilha`), já lida e conferida.
    Tudo ou nada; a mesma base, mês e UF não entra duas vezes."""
    from hnobra.importadores import planilha as importador_planilha

    criar_esquema(con)
    momento = agora()
    with con:  # transação única
        existente = con.execute("""SELECT r.regime FROM pacote p JOIN referencia r ON r.pacote_id=p.id AND r.excluido_em IS NULL
                                   WHERE p.base=? AND p.mes=? AND p.uf=? AND p.excluido_em IS NULL""",
                                (pacote.base, pacote.mes, pacote.uf)).fetchone()
        if existente:
            raise ImportacaoRecusada(f"{pacote.base} {pacote.mes} {pacote.uf} já importado (regime {existente[0]}); "
                                     "para trocar, exclua a referência em Bases de preços e importe de novo")
        pacote_id, ref_id = novo_id(), novo_id()
        con.execute("INSERT INTO pacote VALUES (?,?,?,NULL,?,?,NULL,?,?,?,?)",
                    (pacote_id, momento, momento, pacote.base, pacote.mes, importador_planilha.LAYOUT, Path(arquivo).name,
                     hash_arquivo(arquivo), pacote.uf))
        con.executemany("INSERT INTO insumo VALUES (?,?,?,NULL,?,?,?,?,?,?)", _linhas(
            (pacote_id, c, *v, normalizar(v[1])) for c, v in pacote.insumos.items()))
        con.executemany("INSERT INTO composicao VALUES (?,?,?,NULL,?,?,?,?,?,?,?)", _linhas(
            (pacote_id, c, *v, None, normalizar(v[1])) for c, v in pacote.composicoes.items()))
        con.executemany("INSERT INTO composicao_item VALUES (?,?,?,NULL,?,?,?,?,?,?)", _linhas(
            (pacote_id, comp, tipo, item, str(coef), None) for comp, tipo, item, coef in pacote.itens))
        con.execute("INSERT INTO referencia VALUES (?,?,?,NULL,?,?,?,?)",
                    (ref_id, momento, momento, pacote_id, pacote.uf, pacote.regime, pacote.conferidas))
        con.executemany("INSERT INTO insumo_preco VALUES (?,?,?,NULL,?,?,?,?,?)", _linhas(
            (ref_id, c, None if p is None else str(p), None, 0) for c, p in pacote.precos.items()))
        con.executemany("INSERT INTO composicao_custo VALUES (?,?,?,NULL,?,?,?,?,?)", _linhas(
            (ref_id, c, None if v is None else str(v), "0", None) for c, v in pacote.custos.items()))
    conf = Conferencia(uf=pacote.uf, regime=pacote.regime, conferidas=pacote.conferidas,
                       sem_dados=sum(v is None for v in pacote.custos.values()), divergentes=[],
                       calculado=pacote.conferidas == 0)
    return ResultadoImportacao(pacote.base, pacote.mes, (pacote.uf,), [conf])


def listar_referencias(con: sqlite3.Connection) -> list[dict]:
    criar_esquema(con)
    sql = """SELECT p.base, p.mes, r.uf, r.regime, r.conferidas, r.criado_em FROM referencia r
             JOIN pacote p ON p.id = r.pacote_id WHERE r.excluido_em IS NULL
             ORDER BY p.mes DESC, p.base, r.uf, r.regime"""
    chaves = ("base", "mes", "uf", "regime", "conferidas", "importado_em")
    # SICRO com desoneração: o DNIT não publica as composições; os custos são calculados pelo programa
    return [dict(zip(chaves, l)) | {"calculado": l[0] == "SICRO" and l[3] == "CD"} for l in con.execute(sql)]


def buscar(con: sqlite3.Connection, termos: str, tipo: str, uf: str, regime: str, mes: str | None = None,
           limite: int = 200, base: str = "SINAPI") -> list[dict]:
    """Busca por código ou por palavras (todas devem aparecer na descrição, sem importar a ordem)."""
    criar_esquema(con)
    if mes is None:
        linha = con.execute("""SELECT p.mes FROM referencia r JOIN pacote p ON p.id=r.pacote_id
                               WHERE p.base=? AND r.uf=? AND r.regime=? AND r.excluido_em IS NULL
                               ORDER BY p.mes DESC LIMIT 1""", (base, uf, regime)).fetchone()
        if not linha:
            return []
        mes = linha[0]
    ref = _referencia(con, base, uf, regime, mes)
    if not ref:
        return []
    ref_id, pacote_id = ref
    palavras = termos.split()
    if tipo == "insumo":
        sql = """SELECT i.codigo, i.descricao, i.unidade, ip.preco, i.classificacao FROM insumo i
                  LEFT JOIN insumo_preco ip ON ip.codigo=i.codigo AND ip.referencia_id=? WHERE i.pacote_id=?"""
        chaves = ("codigo", "descricao", "unidade", "valor", "classe")
        col = "i"
    else:
        sql = """SELECT c.codigo, c.descricao, c.unidade, cc.custo, c.grupo FROM composicao c
                  LEFT JOIN composicao_custo cc ON cc.codigo=c.codigo AND cc.referencia_id=? WHERE c.pacote_id=?"""
        chaves = ("codigo", "descricao", "unidade", "valor", "classe")
        col = "c"
    params: list = [ref_id, pacote_id]
    codigo = codigos.numero(base, palavras[0]) if len(palavras) == 1 else None
    if codigo is not None:
        sql += f" AND {col}.codigo=?"
        params.append(codigo)
    else:
        for p in palavras:
            sql += f" AND {col}.busca LIKE ?"
            params.append(f"%{normalizar(p)}%")
    sql += f" ORDER BY {col}.descricao LIMIT ?"
    params.append(limite)
    return [dict(zip(chaves, l)) | {"base": base, "mes": mes, "uf": uf, "regime": regime}
            for l in con.execute(sql, params)]


def itens_composicao(con: sqlite3.Connection, codigo: int, uf: str, regime: str, mes: str,
                     base: str = "SINAPI") -> list[dict]:
    """Abertura analítica de uma composição, com preço/custo de cada item na referência."""
    if base == "SICRO":
        aberta = sicro_aberta(con, codigo, uf, regime, mes)
        return aberta["linhas"] if aberta else []
    ref = _referencia(con, base, uf, regime, mes)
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


# ---------------------------------------------------------------- SICRO: composição aberta

def sicro_estrutura(con: sqlite3.Connection, pacote_id: str, codigo: int) -> regra_sicro.ComposicaoSicro | None:
    cab = con.execute("SELECT producao, fic FROM sicro_composicao WHERE pacote_id=? AND codigo=?",
                      (pacote_id, codigo)).fetchone()
    if not cab:
        return None
    dec = lambda v: None if v is None else Decimal(v)  # noqa: E731
    linhas = tuple(regra_sicro.LinhaSicro(s, t, i, Decimal(q), dec(op), dec(imp), parado) for s, t, i, q, op, imp, parado
                   in con.execute("""SELECT secao, tipo, item, quantidade, operativa, improdutiva, item_improdutivo
                                     FROM sicro_item WHERE pacote_id=? AND composicao=? AND secao<>'F' ORDER BY ordem""",
                                  (pacote_id, codigo)))
    return regra_sicro.ComposicaoSicro(Decimal(cab[0]), dec(cab[1]), linhas)


def _descricoes(con: sqlite3.Connection, pacote_id: str, itens: set[tuple[str, int]]) -> dict[tuple[str, int], tuple[str, str]]:
    saida = {}
    for tipo, tabela in (("INSUMO", "insumo"), ("COMPOSICAO", "composicao")):
        cods = [c for t, c in itens if t == tipo]
        if cods:
            sql = f"SELECT codigo, descricao, unidade FROM {tabela} WHERE pacote_id=? AND codigo IN ({','.join('?' * len(cods))})"
            saida |= {(tipo, c): (d, u) for c, d, u in con.execute(sql, (pacote_id, *cods))}
    return saida


def sicro_aberta(con: sqlite3.Connection, codigo: int, uf: str, regime: str, mes: str, preco_de=None) -> dict | None:
    """Composição do SICRO como o DNIT publica: linhas por seção, parcelas (execução, FIC...) e o transporte.

    `preco_de(tipo, código)` troca a fonte dos preços (ex.: preços de insumo substituídos no orçamento); por padrão
    usa os preços e custos da referência. `sem_preco` lista o que entrou como zero (material sem preço na tabela).
    """
    ref = _referencia(con, "SICRO", uf, regime, mes)
    estrutura = sicro_estrutura(con, ref[1], codigo) if ref else None
    if estrutura is None:
        return None
    ref_id, pacote_id = ref

    def oficial(tipo: str, cod: int) -> Decimal | None:
        return custo_unitario(con, "SICRO", uf, regime, mes, tipo, cod)

    preco_de = preco_de or oficial
    usados: dict[tuple[str, int], Decimal | None] = {}

    def preco(tipo: str, cod: int) -> Decimal | None:
        usados[(tipo, cod)] = preco_de(tipo, cod)
        return usados[(tipo, cod)]

    r = regra_sicro.custo_sicro(estrutura, preco)
    extras = con.execute("""SELECT secao, tipo, item, quantidade, descricao, ln, rp, pav, fe FROM sicro_item
                            WHERE pacote_id=? AND composicao=? AND (secao='F' OR tipo='ADICIONAL') ORDER BY ordem""",
                         (pacote_id, codigo)).fetchall()
    nomes = _descricoes(con, pacote_id, {(l.tipo, l.codigo) for l in estrutura.linhas if l.tipo != "ADICIONAL"}
                        | {(t, i) for s, t, i, *_ in extras if s == "F"} | {t for t in r.sem_preco})
    adicionais = iter(e[4] for e in extras if e[1] == "ADICIONAL")
    texto = lambda v: None if v is None else str(v)  # noqa: E731
    linhas = []
    for l, total in zip(estrutura.linhas, r.linhas):
        if l.tipo == "ADICIONAL":
            linhas.append({"secao": l.secao, "tipo": "ADICIONAL", "codigo": 0, "descricao": next(adicionais),
                           "unidade": "%", "coeficiente": str(l.quantidade * 100), "preco": None, "atribuido_sp": 0,
                           "total": str(total)})
            continue
        descricao, unidade = nomes.get((l.tipo, l.codigo), ("", ""))
        linha = {"secao": l.secao, "tipo": l.tipo, "codigo": l.codigo, "descricao": descricao, "unidade": unidade,
                 "coeficiente": str(l.quantidade), "preco": texto(usados.get((l.tipo, l.codigo))), "atribuido_sp": 0,
                 "total": str(total)}
        if l.secao == "A":
            linha |= {"operativa": str(l.operativa), "improdutiva": str(l.improdutiva),
                      "codigo_improdutivo": l.codigo_improdutivo,
                      "preco_improdutivo": texto(usados.get(("INSUMO", l.codigo_improdutivo)))}
        linhas.append(linha)
    cab = con.execute("SELECT descricao, unidade FROM composicao WHERE pacote_id=? AND codigo=?",
                      (pacote_id, codigo)).fetchone()
    return {
        "codigo": codigo, "descricao": cab[0], "unidade": cab[1], "producao": str(estrutura.producao),
        "fic": texto(estrutura.fic), "linhas": linhas,
        "totais": {"equipamento_horario": str(r.equipamento_horario), "mao_obra_horario": str(r.mao_obra_horario),
                   "execucao": str(r.execucao), "fic": str(r.fic), "material": str(r.material),
                   "auxiliares": str(r.auxiliares), "subtotal": str(r.subtotal), "tempo_fixo": str(r.tempo_fixo),
                   "custo": str(r.custo)},
        "transporte": [{"tipo": t, "codigo": i, "descricao": nomes.get((t, i), ("", ""))[0], "quantidade": q,
                        "ln": ln, "rp": rp, "pav": pav, "fe": fe} for s, t, i, q, _, ln, rp, pav, fe in extras if s == "F"],
        "sem_preco": [{"tipo": t, "codigo": c, "descricao": nomes.get((t, c), ("", ""))[0]}
                      for t, c in dict.fromkeys(r.sem_preco)],
        "nao_incluso": _sicro_nao_incluso(con, uf, regime, mes, codigo),
    }


def _sicro_nao_incluso(con: sqlite3.Connection, uf: str, regime: str, mes: str, codigo: int) -> list[dict]:
    """Insumos sem preço na tabela do DNIT em qualquer nível da composição (ex.: o CAP dentro da usinagem do
    concreto asfáltico), com a quantidade por unidade do serviço. Entram como zero: têm de ser orçados à parte."""
    consumo = explodir(con, "SICRO", uf, regime, mes, codigo)
    dados = insumos_da_referencia(con, "SICRO", uf, regime, mes, set(consumo))
    return [{"codigo": c, "descricao": dados[c]["descricao"], "unidade": dados[c]["unidade"],
             "quantidade": str(q.quantize(Decimal("0.0000001")).normalize())}
            for c, q in consumo.items() if c in dados and dados[c]["preco"] is None]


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
