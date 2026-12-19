"""Obras e orçamentos em obras.sqlite.

Estrutura:
  obra / local                      cadastro e locais (pavimento, bloco, unidade) com repetição
  orcamento / bdi                   orçamento de venda, data-base congelada e BDI (geral e diferenciado)
  item_eap / item_orcamento         árvore da EAP e o serviço de cada item, com a origem do preço
  quantidade_local                  quantidade do item distribuída pelos locais
  revisao                           cópia congelada (R00, R01…) em JSON
  historico_alteracao               o que mudou, de quanto para quanto
  composicao_hn / composicao_hn_item  composições próprias HN (criadas ou copiadas de uma oficial)
  substituicao_preco                preço de insumo trocado num orçamento, com a fonte (troca em lote)
  fornecedor / preco_mercado / cub  base própria de preços de mercado (ver `hnobra.dados.mercado`)
  preco_hn                          Base HN: preço que a HN paga, por insumo e UF (ver `hnobra.dados.base_hn`)
  produtividade_hn                  Base HN: produtividade da equipe HN por serviço, em % da base
  calendario / feriado / tarefa / tarefa_item / dependencia / linha_base   cronograma (ver `hnobra.dados.planejamento`)

O orçamento meta é outro `orcamento` da mesma obra (tipo "meta"), sem BDI; cada linha aponta a linha de venda
de que nasceu em `item_eap.venda_id`. Composições HN e trocas de preço ficam em `hnobra.dados.precos`.

As contas ficam em `hnobra.nucleo`; aqui só se lê, grava e monta a entrada do cálculo.
Valores decimais são gravados como texto. A numeração da EAP nunca é gravada: é calculada ao ler.
"""

import json
import sqlite3
import unicodedata
from dataclasses import asdict
from decimal import Decimal, InvalidOperation

from hnobra.dados import bases, configuracao
from hnobra.dados.banco import agora, novo_id
from hnobra.nucleo import abc, codigos, colar as regra_colar, eap, revisao
from hnobra.nucleo.bdi import CAMPOS as CAMPOS_BDI
from hnobra.nucleo.bdi import ComponentesBDI, alertas, calcular_bdi
from hnobra.nucleo.dinheiro import Modo, para_decimal
from hnobra.nucleo.margem import comparar_venda_meta
from hnobra.nucleo.orcamento import BDI_TIPOS, Custos, Linha, calcular

_P = "id TEXT PRIMARY KEY, criado_em TEXT NOT NULL, alterado_em TEXT NOT NULL, excluido_em TEXT"

ESQUEMA = f"""
CREATE TABLE IF NOT EXISTS obra ({_P}, nome TEXT NOT NULL, cliente TEXT, endereco TEXT, municipio TEXT, uf TEXT NOT NULL,
    tipologia TEXT NOT NULL, modo TEXT NOT NULL, situacao TEXT NOT NULL, area TEXT, pavimentos INTEGER, unidades INTEGER);
CREATE TABLE IF NOT EXISTS local ({_P}, obra_id TEXT NOT NULL REFERENCES obra(id), nome TEXT NOT NULL, tipo TEXT NOT NULL,
    ordem INTEGER NOT NULL, repeticao INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS orcamento ({_P}, obra_id TEXT NOT NULL REFERENCES obra(id), tipo TEXT NOT NULL,
    base TEXT NOT NULL, uf TEXT NOT NULL, mes TEXT NOT NULL, regime TEXT NOT NULL, arredondamento TEXT NOT NULL,
    encargos_horista TEXT, encargos_mensalista TEXT, pendente_revisao INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS bdi ({_P}, orcamento_id TEXT NOT NULL REFERENCES orcamento(id), tipo TEXT NOT NULL,
    adm_central TEXT NOT NULL, seguro_garantia TEXT NOT NULL, risco TEXT NOT NULL, despesas_financeiras TEXT NOT NULL,
    lucro TEXT NOT NULL, pis TEXT NOT NULL, cofins TEXT NOT NULL, iss TEXT NOT NULL, cprb TEXT NOT NULL,
    UNIQUE (orcamento_id, tipo));
CREATE TABLE IF NOT EXISTS item_eap ({_P}, orcamento_id TEXT NOT NULL REFERENCES orcamento(id),
    pai_id TEXT REFERENCES item_eap(id), ordem INTEGER NOT NULL, tipo TEXT NOT NULL, descricao TEXT NOT NULL,
    multiplicador TEXT NOT NULL DEFAULT '1');
CREATE TABLE IF NOT EXISTS item_orcamento ({_P}, item_eap_id TEXT NOT NULL UNIQUE REFERENCES item_eap(id),
    origem_tipo TEXT NOT NULL, base TEXT NOT NULL, uf TEXT NOT NULL, mes TEXT NOT NULL, regime TEXT NOT NULL,
    codigo INTEGER NOT NULL, unidade TEXT NOT NULL, quantidade TEXT NOT NULL, memoria TEXT,
    custo_material TEXT NOT NULL, custo_mao_obra TEXT NOT NULL, custo_equipamento TEXT NOT NULL,
    bdi_tipo TEXT NOT NULL DEFAULT 'geral', item_venda_id TEXT);
CREATE TABLE IF NOT EXISTS quantidade_local ({_P}, item_orcamento_id TEXT NOT NULL REFERENCES item_orcamento(id),
    local_id TEXT NOT NULL REFERENCES local(id), quantidade TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS revisao ({_P}, orcamento_id TEXT NOT NULL REFERENCES orcamento(id), numero INTEGER NOT NULL,
    data TEXT NOT NULL, motivo TEXT NOT NULL, custo_total TEXT NOT NULL, preco_total TEXT NOT NULL, copia TEXT NOT NULL,
    UNIQUE (orcamento_id, numero));
CREATE TABLE IF NOT EXISTS historico_alteracao ({_P}, orcamento_id TEXT NOT NULL REFERENCES orcamento(id),
    entidade TEXT NOT NULL, entidade_id TEXT, descricao TEXT, campo TEXT NOT NULL, antes TEXT, depois TEXT, motivo TEXT);
CREATE TABLE IF NOT EXISTS composicao_hn ({_P}, codigo TEXT NOT NULL UNIQUE, descricao TEXT NOT NULL, unidade TEXT NOT NULL,
    origem TEXT, motivo TEXT, justificativa TEXT);
CREATE TABLE IF NOT EXISTS composicao_hn_item ({_P}, composicao_hn_id TEXT NOT NULL REFERENCES composicao_hn(id),
    ordem INTEGER NOT NULL, tipo TEXT NOT NULL, codigo INTEGER, descricao TEXT NOT NULL, unidade TEXT NOT NULL,
    coeficiente TEXT NOT NULL, preco TEXT, classe TEXT, fonte TEXT);
CREATE TABLE IF NOT EXISTS substituicao_preco ({_P}, orcamento_id TEXT NOT NULL REFERENCES orcamento(id),
    insumo INTEGER NOT NULL, preco TEXT NOT NULL, fonte TEXT NOT NULL, motivo TEXT);
CREATE TABLE IF NOT EXISTS fornecedor ({_P}, nome TEXT NOT NULL, cnpj TEXT, cidade TEXT, contato TEXT, familias TEXT);
CREATE TABLE IF NOT EXISTS preco_mercado ({_P}, insumo INTEGER, descricao TEXT NOT NULL, unidade TEXT NOT NULL,
    preco TEXT NOT NULL, fonte_tipo TEXT NOT NULL, fornecedor_id TEXT REFERENCES fornecedor(id), fornecedor TEXT,
    cidade TEXT, data TEXT NOT NULL, documento TEXT, link TEXT, obra_id TEXT REFERENCES obra(id));
CREATE TABLE IF NOT EXISTS cub ({_P}, uf TEXT NOT NULL, mes TEXT NOT NULL, projeto TEXT NOT NULL, valor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS preco_hn ({_P}, base TEXT NOT NULL, insumo INTEGER NOT NULL, descricao TEXT NOT NULL,
    unidade TEXT NOT NULL, uf TEXT NOT NULL, preco TEXT NOT NULL, origem TEXT NOT NULL, data TEXT NOT NULL, validade TEXT,
    fonte TEXT NOT NULL, situacao TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_preco_hn ON preco_hn (base, insumo, uf);
CREATE TABLE IF NOT EXISTS produtividade_hn ({_P}, base TEXT NOT NULL, codigo INTEGER NOT NULL, descricao TEXT NOT NULL,
    unidade TEXT NOT NULL, produtividade TEXT NOT NULL, origem TEXT NOT NULL, data TEXT NOT NULL, fonte TEXT NOT NULL,
    situacao TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_produtividade_hn ON produtividade_hn (base, codigo);
CREATE TABLE IF NOT EXISTS calendario ({_P}, obra_id TEXT NOT NULL UNIQUE REFERENCES obra(id), inicio TEXT NOT NULL,
    jornada TEXT NOT NULL, chuva_meses TEXT NOT NULL, chuva_fator TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS feriado ({_P}, obra_id TEXT NOT NULL REFERENCES obra(id), data TEXT NOT NULL, nome TEXT NOT NULL,
    trabalha INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS tarefa ({_P}, obra_id TEXT NOT NULL REFERENCES obra(id), pai_id TEXT, ordem INTEGER NOT NULL,
    tipo TEXT NOT NULL, nome TEXT NOT NULL, duracao INTEGER NOT NULL, equipe INTEGER NOT NULL DEFAULT 1, horas TEXT,
    memoria TEXT, externa INTEGER NOT NULL DEFAULT 0, curva TEXT NOT NULL DEFAULT 'linear', nao_antes TEXT, limite TEXT,
    local_id TEXT);
CREATE TABLE IF NOT EXISTS tarefa_item ({_P}, obra_id TEXT NOT NULL REFERENCES obra(id), tarefa_id TEXT NOT NULL,
    item_eap_id TEXT NOT NULL, fracao TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS dependencia ({_P}, obra_id TEXT NOT NULL REFERENCES obra(id), predecessora_id TEXT NOT NULL,
    sucessora_id TEXT NOT NULL, tipo TEXT NOT NULL, defasagem INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS linha_base ({_P}, obra_id TEXT NOT NULL REFERENCES obra(id), nome TEXT NOT NULL, data TEXT NOT NULL,
    copia TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS avanco ({_P}, obra_id TEXT NOT NULL REFERENCES obra(id), tarefa_id TEXT NOT NULL,
    data TEXT NOT NULL, percentual TEXT NOT NULL, inicio_real TEXT, observacao TEXT);
CREATE INDEX IF NOT EXISTS ix_avanco_obra ON avanco (obra_id, tarefa_id, data);
CREATE TABLE IF NOT EXISTS gasto_real ({_P}, obra_id TEXT NOT NULL REFERENCES obra(id), data TEXT NOT NULL,
    descricao TEXT NOT NULL, categoria TEXT NOT NULL, valor TEXT NOT NULL, tarefa_id TEXT, fornecedor TEXT,
    documento TEXT);
CREATE TABLE IF NOT EXISTS restricao ({_P}, obra_id TEXT NOT NULL REFERENCES obra(id), tarefa_id TEXT NOT NULL,
    tipo TEXT NOT NULL, descricao TEXT NOT NULL, responsavel TEXT, prazo TEXT, resolvida_em TEXT);
CREATE TABLE IF NOT EXISTS compromisso ({_P}, obra_id TEXT NOT NULL REFERENCES obra(id), semana TEXT NOT NULL,
    tarefa_id TEXT NOT NULL, meta TEXT NOT NULL, descricao TEXT, responsavel TEXT, concluido INTEGER, motivo TEXT,
    observacao TEXT);
CREATE INDEX IF NOT EXISTS ix_compromisso_obra ON compromisso (obra_id, semana);
CREATE INDEX IF NOT EXISTS ix_tarefa_obra ON tarefa (obra_id);
CREATE INDEX IF NOT EXISTS ix_pm_insumo ON preco_mercado (insumo);
CREATE INDEX IF NOT EXISTS ix_eap_orc ON item_eap (orcamento_id);
CREATE INDEX IF NOT EXISTS ix_hist_orc ON historico_alteracao (orcamento_id);
CREATE TABLE IF NOT EXISTS parametro_familia ({_P}, familia TEXT NOT NULL UNIQUE, prazo INTEGER NOT NULL,
    margem INTEGER NOT NULL, janela INTEGER NOT NULL, lotes TEXT NOT NULL, perda TEXT NOT NULL DEFAULT '0',
    origem TEXT NOT NULL DEFAULT 'padrao', n_obras INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS suprimento_insumo ({_P}, obra_id TEXT NOT NULL REFERENCES obra(id), base TEXT NOT NULL,
    insumo TEXT NOT NULL, familia TEXT, prazo INTEGER, margem INTEGER, janela INTEGER, lote TEXT,
    UNIQUE (obra_id, base, insumo));
CREATE TABLE IF NOT EXISTS pedido ({_P}, obra_id TEXT NOT NULL REFERENCES obra(id), base TEXT NOT NULL,
    insumo TEXT NOT NULL, descricao TEXT NOT NULL, unidade TEXT NOT NULL, data TEXT NOT NULL, quantidade TEXT NOT NULL,
    fornecedor TEXT, observacao TEXT);
CREATE INDEX IF NOT EXISTS ix_pedido_obra ON pedido (obra_id);
CREATE TABLE IF NOT EXISTS contratacao_prevista ({_P}, obra_id TEXT NOT NULL REFERENCES obra(id), servico TEXT NOT NULL,
    tarefa_id TEXT, antecedencia INTEGER NOT NULL, prazo INTEGER NOT NULL, situacao TEXT NOT NULL DEFAULT 'a_contratar',
    contratado_em TEXT, fornecedor TEXT, observacao TEXT);
CREATE TABLE IF NOT EXISTS aviso ({_P}, tipo TEXT NOT NULL, obra_id TEXT, chave TEXT NOT NULL UNIQUE, data TEXT NOT NULL,
    situacao TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS configuracao ({_P}, chave TEXT NOT NULL UNIQUE, valor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS modelo_sequencia ({_P}, tipologia TEXT NOT NULL, nome TEXT NOT NULL, atividades TEXT NOT NULL,
    dependencias TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS contexto_obra ({_P}, obra_id TEXT NOT NULL UNIQUE REFERENCES obra(id), dados TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS anexo ({_P}, obra_id TEXT NOT NULL REFERENCES obra(id), nome TEXT NOT NULL, arquivo TEXT NOT NULL,
    tamanho INTEGER NOT NULL, paginas INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS leitura_ia ({_P}, obra_id TEXT NOT NULL REFERENCES obra(id), etapa TEXT NOT NULL,
    situacao TEXT NOT NULL, modelo TEXT NOT NULL, resultado TEXT, erro TEXT, tokens_entrada INTEGER, tokens_saida INTEGER,
    tokens_cache INTEGER, custo_usd TEXT, progresso TEXT);
"""

TIPOLOGIAS = ("residencial", "comercial", "galpao", "reforma", "pavimentacao", "outra")
MODOS = ("privado", "licitacao")
SITUACOES = ("em_orcamento", "contratada", "em_execucao", "encerrada")
TIPOS_LOCAL = ("pavimento", "bloco", "unidade")
REGIMES = ("SD", "CD", "SE")

# BDI inicial: valores médios do Acórdão TCU 2622/2013; tributos são da empresa e do município (ISS e CPRB a preencher)
_BDI_INICIAL = {
    "edificios": dict(adm_central="4.00", seguro_garantia="0.80", risco="1.27", despesas_financeiras="1.23", lucro="7.40"),
    "rodovias": dict(adm_central="4.01", seguro_garantia="0.40", risco="0.56", despesas_financeiras="1.11", lucro="7.30"),
    "fornecimento": dict(adm_central="3.45", seguro_garantia="0.48", risco="0.85", despesas_financeiras="0.85", lucro="5.11"),
}
_TRIBUTOS_INICIAIS = dict(pis="0.65", cofins="3.00", iss="0", cprb="0")


class Invalido(ValueError):
    """Dado recusado; a mensagem vai para o usuário (HTTP 422)."""


class NaoEncontrado(LookupError):
    """Registro não existe ou foi excluído (HTTP 404)."""


# colunas acrescentadas depois da Fase 2: bancos já criados recebem por ALTER TABLE
_COLUNAS_NOVAS = (("item_eap", "venda_id", "TEXT"), ("item_orcamento", "composicao_hn_id", "TEXT"),
                  ("item_orcamento", "preco_trocado", "INTEGER NOT NULL DEFAULT 0"),
                  # o código de insumo só identifica o material junto com a base (SINAPI 20191 ≠ SICRO M0191 = 20191)
                  ("preco_mercado", "base", "TEXT NOT NULL DEFAULT 'SINAPI'"),
                  ("composicao_hn", "base", "TEXT NOT NULL DEFAULT 'SINAPI'"),
                  # defasagem em dias corridos (cura, secagem); 0 = dias úteis da obra
                  ("dependencia", "corridos", "INTEGER NOT NULL DEFAULT 0"),
                  # composição HN que é a aquisição de um material que a base não precifica (ligante betuminoso do SICRO)
                  ("composicao_hn", "aquisicao_insumo", "INTEGER"),
                  # custo unitário informado pelo engenheiro (preço HN): JSON com motivo, data e o custo de antes
                  ("item_orcamento", "preco_hn", "TEXT"),
                  # desconto linear sobre todos os preços (proposta de licitação, negociação): % em texto
                  ("orcamento", "desconto", "TEXT NOT NULL DEFAULT '0'"),
                  # quanto a equipe da HN rende em relação à base (1,25 = 25% a mais): divide as horas no planejamento
                  ("calendario", "produtividade", "TEXT NOT NULL DEFAULT '1'"),
                  # anexo da obra: "projeto" (PDF lido pela IA) ou "arquivo" (planilha, memorial, qualquer outro);
                  # `planilha`: JSON com a aba, a linha de início e o mapa de colunas escolhidos para ler a planilha
                  ("anexo", "tipo", "TEXT NOT NULL DEFAULT 'projeto'"), ("anexo", "planilha", "TEXT"),
                  # data de status da última reprogramação: o plano conta o avanço lançado até ela
                  ("calendario", "status_em", "TEXT"),
                  # foto da obra (anexo tipo "foto"): data em que foi tirada e legenda para o relatório do cliente
                  ("anexo", "data_foto", "TEXT"), ("anexo", "legenda", "TEXT"))


def criar_esquema(con: sqlite3.Connection) -> None:
    con.executescript(ESQUEMA)
    for tabela, coluna, tipo in _COLUNAS_NOVAS:
        if coluna not in {c[1] for c in con.execute(f"PRAGMA table_info({tabela})")}:
            con.execute(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {tipo}")


# ---------------------------------------------------------------- utilidades

def _decimal(valor, campo: str, minimo: Decimal | None = Decimal(0)) -> Decimal:
    try:
        d = para_decimal(valor if isinstance(valor, (int, Decimal)) else str(valor))
    except (InvalidOperation, ValueError, TypeError) as erro:
        raise Invalido(f"{campo}: “{valor}” não é um número") from erro
    if not d.is_finite() or (minimo is not None and d < minimo):
        raise Invalido(f"{campo}: valor inválido ({valor})")
    return d


def _texto(d: Decimal) -> str:
    """Decimal em texto simples, sem notação científica nem zeros sobrando à direita da vírgula digitada."""
    return format(d, "f")


def _escolha(valor: str, opcoes: tuple[str, ...], campo: str) -> str:
    if valor not in opcoes:
        raise Invalido(f"{campo}: use um de {', '.join(opcoes)}")
    return valor


def _inserir(con: sqlite3.Connection, tabela: str, **campos) -> str:
    id, momento = novo_id(), agora()
    colunas = ("id", "criado_em", "alterado_em", *campos)
    con.execute(f"INSERT INTO {tabela} ({', '.join(colunas)}) VALUES ({', '.join('?' * len(colunas))})",
                (id, momento, momento, *campos.values()))
    return id


def _atualizar(con: sqlite3.Connection, tabela: str, id: str, **campos) -> None:
    if campos:
        con.execute(f"UPDATE {tabela} SET {', '.join(f'{c}=?' for c in campos)}, alterado_em=? WHERE id=?",
                    (*campos.values(), agora(), id))


def _excluir(con: sqlite3.Connection, tabela: str, onde: str, *params) -> None:
    momento = agora()
    con.execute(f"UPDATE {tabela} SET excluido_em=?, alterado_em=? WHERE excluido_em IS NULL AND {onde}",
                (momento, momento, *params))


def _linha(con: sqlite3.Connection, sql: str, *params) -> dict:
    cursor = con.execute(sql, params)
    linha = cursor.fetchone()
    if linha is None:
        raise NaoEncontrado("registro não encontrado")
    return dict(zip((c[0] for c in cursor.description), linha))


def _linhas(con: sqlite3.Connection, sql: str, *params) -> list[dict]:
    cursor = con.execute(sql, params)
    nomes = [c[0] for c in cursor.description]
    return [dict(zip(nomes, l)) for l in cursor.fetchall()]


def _historico(con, orc_id: str, entidade: str, entidade_id: str | None, descricao: str, campo: str,
               antes, depois, motivo: str | None = None) -> None:
    _inserir(con, "historico_alteracao", orcamento_id=orc_id, entidade=entidade, entidade_id=entidade_id,
             descricao=descricao, campo=campo, antes=None if antes is None else str(antes),
             depois=None if depois is None else str(depois), motivo=motivo)
    _atualizar(con, "orcamento", orc_id, pendente_revisao=1)


# ---------------------------------------------------------------- obra e locais

_CAMPOS_OBRA = ("nome", "cliente", "endereco", "municipio", "uf", "tipologia", "modo", "situacao", "area",
                "pavimentos", "unidades")


def _validar_obra(dados: dict) -> dict:
    limpo = {c: dados[c] for c in _CAMPOS_OBRA if c in dados}
    if "nome" in limpo and not str(limpo["nome"] or "").strip():
        raise Invalido("informe o nome da obra")
    if "uf" in limpo:
        limpo["uf"] = str(limpo["uf"]).upper()
    for campo, opcoes in (("tipologia", TIPOLOGIAS), ("modo", MODOS), ("situacao", SITUACOES)):
        if campo in limpo:
            _escolha(limpo[campo], opcoes, campo)
    if limpo.get("area") not in (None, ""):
        limpo["area"] = _texto(_decimal(limpo["area"], "área"))
    elif "area" in limpo:
        limpo["area"] = None
    return limpo


def criar_obra(con: sqlite3.Connection, con_bases: sqlite3.Connection, dados: dict) -> str:
    obra = {"tipologia": "residencial", "modo": "privado", "situacao": "em_orcamento"} | _validar_obra(dados)
    if not obra.get("nome") or not obra.get("uf"):
        raise Invalido("informe o nome e a UF da obra")
    base, mes = dados.get("base", "SINAPI"), dados.get("mes") or ""
    regime = _escolha(dados.get("regime", "SD"), REGIMES, "regime")
    if not bases._referencia(con_bases, base, obra["uf"], regime, mes):
        raise Invalido(f"{base} {mes} {obra['uf']} não foi importado; importe a base antes de criar a obra")
    with con:
        obra_id = _inserir(con, "obra", **obra)
        orc_id = _inserir(con, "orcamento", obra_id=obra_id, tipo="venda", base=base, uf=obra["uf"], mes=mes,
                          regime=regime, arredondamento=Modo.ARREDONDAR.value)
        perfil = _perfil_bdi(obra["tipologia"])
        for tipo, p in (("geral", perfil), ("diferenciado", "fornecimento")):
            _inserir(con, "bdi", orcamento_id=orc_id, tipo=tipo, **_BDI_INICIAL[p], **_TRIBUTOS_INICIAIS)
    return obra_id


def _perfil_bdi(tipologia: str) -> str:
    return "rodovias" if tipologia == "pavimentacao" else "edificios"


def obter_obra(con: sqlite3.Connection, obra_id: str) -> dict:
    obra = _linha(con, f"SELECT id, {', '.join(_CAMPOS_OBRA)}, criado_em, alterado_em FROM obra "
                       "WHERE id=? AND excluido_em IS NULL", obra_id)
    obra["locais"] = _linhas(con, "SELECT id, nome, tipo, repeticao FROM local WHERE obra_id=? AND excluido_em IS NULL "
                                  "ORDER BY ordem", obra_id)
    obra["orcamentos"] = _linhas(con, "SELECT id, tipo, base, uf, mes, regime FROM orcamento WHERE obra_id=? "
                                      "AND excluido_em IS NULL ORDER BY tipo DESC", obra_id)
    return obra


def listar_obras(con: sqlite3.Connection) -> list[dict]:
    obras = _linhas(con, "SELECT id FROM obra WHERE excluido_em IS NULL ORDER BY alterado_em DESC, nome")
    saida = []
    for o in obras:
        obra = obter_obra(con, o["id"])
        venda = next((x for x in obra["orcamentos"] if x["tipo"] == "venda"), None)
        if venda:
            orc = montar(con, venda["id"])
            obra |= {"preco_total": orc["totais"]["preco_total"], "revisao": orc["revisao"],
                     "pendente_revisao": orc["pendente_revisao"]}
        meta = next((x for x in obra["orcamentos"] if x["tipo"] == "meta"), None)
        if meta:
            obra["custo_meta"] = montar(con, meta["id"])["totais"]["custo_total"]
        saida.append(obra)
    return saida


def atualizar_obra(con: sqlite3.Connection, obra_id: str, dados: dict) -> dict:
    obter_obra(con, obra_id)
    with con:
        _atualizar(con, "obra", obra_id, **_validar_obra(dados))
    return obter_obra(con, obra_id)


def excluir_obra(con: sqlite3.Connection, obra_id: str) -> None:
    obter_obra(con, obra_id)
    with con:
        _excluir(con, "obra", "id=?", obra_id)
        _excluir(con, "orcamento", "obra_id=?", obra_id)


def salvar_locais(con: sqlite3.Connection, obra_id: str, locais: list[dict]) -> dict:
    """Substitui a lista de locais (quem vem sem id é novo; quem não vem é excluído) e refaz as quantidades."""
    atuais = {l["id"] for l in obter_obra(con, obra_id)["locais"]}
    with con:
        mantidos = set()
        for ordem, l in enumerate(locais):
            nome = str(l.get("nome") or "").strip()
            if not nome:
                raise Invalido("todo local precisa de nome")
            campos = dict(nome=nome, tipo=_escolha(l.get("tipo", "pavimento"), TIPOS_LOCAL, "tipo do local"), ordem=ordem,
                          repeticao=int(_decimal(l.get("repeticao", 1), "repetição", Decimal(1))))
            if l.get("id") in atuais:
                _atualizar(con, "local", l["id"], **campos)
                mantidos.add(l["id"])
            else:
                _inserir(con, "local", obra_id=obra_id, **campos)
        for id in atuais - mantidos:
            _excluir(con, "local", "id=?", id)
            _excluir(con, "quantidade_local", "local_id=?", id)
        for item in _linhas(con, """SELECT DISTINCT i.id, i.item_eap_id, e.orcamento_id, e.descricao, i.quantidade
                                    FROM quantidade_local q JOIN item_orcamento i ON i.id=q.item_orcamento_id
                                    JOIN item_eap e ON e.id=i.item_eap_id JOIN orcamento o ON o.id=e.orcamento_id
                                    WHERE o.obra_id=? AND e.excluido_em IS NULL""", obra_id):
            nova = _soma_locais(con, item["id"])
            if nova is not None and nova != Decimal(item["quantidade"]):
                _atualizar(con, "item_orcamento", item["id"], quantidade=_texto(nova))
                _historico(con, item["orcamento_id"], "item", item["item_eap_id"], item["descricao"], "quantidade",
                           item["quantidade"], _texto(nova), "locais alterados")
    return obter_obra(con, obra_id)


def _soma_locais(con: sqlite3.Connection, item_orcamento_id: str) -> Decimal | None:
    """Soma de quantidade × repetição do local; None se o item não está distribuído por locais."""
    partes = con.execute("""SELECT q.quantidade, l.repeticao FROM quantidade_local q JOIN local l ON l.id=q.local_id
                            WHERE q.item_orcamento_id=? AND q.excluido_em IS NULL AND l.excluido_em IS NULL""",
                         (item_orcamento_id,)).fetchall()
    return sum((Decimal(q) * r for q, r in partes), Decimal(0)) if partes else None


# ---------------------------------------------------------------- BDI

def _componentes(con: sqlite3.Connection, orc_id: str) -> dict[str, ComponentesBDI]:
    linhas = _linhas(con, f"SELECT tipo, {', '.join(CAMPOS_BDI)} FROM bdi WHERE orcamento_id=? AND excluido_em IS NULL",
                     orc_id)
    if not linhas:  # orçamento meta: custo puro, BDI zero
        zero = ComponentesBDI(**{c: Decimal(0) for c in CAMPOS_BDI})
        return {"geral": zero, "diferenciado": zero}
    return {l["tipo"]: ComponentesBDI(**{c: Decimal(l[c]) for c in CAMPOS_BDI}) for l in linhas}


def _bdi_dict(con: sqlite3.Connection, componentes: dict[str, ComponentesBDI], perfil_geral: str) -> dict:
    faixas = configuracao.faixas_bdi(con)  # as do TCU, ou as que o usuário gravou em Configurações
    saida = {}
    for tipo, c in componentes.items():
        perfil = perfil_geral if tipo == "geral" else "fornecimento"
        saida[tipo] = {campo: _texto(getattr(c, campo)) for campo in CAMPOS_BDI} | {
            "tributos": _texto(c.tributos), "bdi": _texto(calcular_bdi(c)), "perfil": perfil,
            "alertas": [{k: (_texto(v) if isinstance(v, Decimal) else v) for k, v in asdict(a).items()}
                        for a in alertas(c, perfil, faixas[perfil])],
            "faixas": {nome: [_texto(v) for v in f] for nome, f in faixas[perfil].items()}}
    return saida


def _com_bdi(orc: dict) -> None:
    if orc["tipo"] == "meta":
        raise Invalido("o orçamento meta é custo: não tem BDI. O BDI fica no orçamento de venda.")


def obter_bdi(con: sqlite3.Connection, orc_id: str) -> dict:
    orc = _orcamento(con, orc_id)
    _com_bdi(orc)
    return _bdi_dict(con, _componentes(con, orc_id), _perfil_bdi(orc["tipologia"]))


def salvar_bdi(con: sqlite3.Connection, orc_id: str, dados: dict) -> dict:
    """`dados`: {"geral": {componentes}, "diferenciado": {componentes}}; só o que vier é alterado."""
    _com_bdi(_orcamento(con, orc_id))
    atuais = _componentes(con, orc_id)
    with con:
        for tipo, valores in dados.items():
            if tipo not in atuais or not valores:
                continue
            novo = {c: _decimal(valores[c], c) for c in CAMPOS_BDI if c in valores}
            componentes = ComponentesBDI(**(asdict(atuais[tipo]) | novo))
            try:
                calcular_bdi(componentes)
            except ValueError as erro:
                raise Invalido(str(erro)) from erro
            for campo, valor in novo.items():
                antes = getattr(atuais[tipo], campo)
                if antes != valor:
                    con.execute(f"UPDATE bdi SET {campo}=?, alterado_em=? WHERE orcamento_id=? AND tipo=?",
                                (_texto(valor), agora(), orc_id, tipo))
                    _historico(con, orc_id, "bdi", None, f"BDI {tipo}", campo, _texto(antes), _texto(valor))
    return montar(con, orc_id)


# ---------------------------------------------------------------- orçamento: leitura e cálculo

def _orcamento(con: sqlite3.Connection, orc_id: str) -> dict:
    return _linha(con, """SELECT o.*, ob.tipologia, ob.nome AS obra_nome FROM orcamento o JOIN obra ob ON ob.id=o.obra_id
                          WHERE o.id=? AND o.excluido_em IS NULL""", orc_id)


def _nos_do_banco(con: sqlite3.Connection, orc_id: str) -> list[dict]:
    return _linhas(con, """SELECT e.id, e.pai_id, e.ordem, e.tipo, e.descricao, e.multiplicador, e.venda_id,
                                  i.id AS item_id, i.origem_tipo, i.base, i.uf, i.mes, i.regime, i.codigo, i.unidade,
                                  i.quantidade, i.memoria, i.custo_material, i.custo_mao_obra, i.custo_equipamento, i.bdi_tipo,
                                  i.composicao_hn_id, i.preco_trocado, i.preco_hn, h.codigo AS hn_codigo
                           FROM item_eap e LEFT JOIN item_orcamento i ON i.item_eap_id=e.id AND i.excluido_em IS NULL
                           LEFT JOIN composicao_hn h ON h.id=i.composicao_hn_id
                           WHERE e.orcamento_id=? AND e.excluido_em IS NULL""", orc_id)


def _eap(nos: list[dict]) -> list[eap.No]:
    return [eap.No(n["id"], n["pai_id"], n["ordem"], n["tipo"]) for n in nos]


def _entrada(nos: list[dict], custos: dict[str, Custos] | None = None) -> list[Linha]:
    """Linhas para o núcleo; `custos` troca o custo unitário de alguns itens (comparação entre regimes)."""
    saida = []
    for n in nos:
        if n["tipo"] == "grupo":
            saida.append(Linha(n["id"], n["pai_id"], n["ordem"], "grupo", multiplicador=Decimal(n["multiplicador"])))
        else:
            c = (custos or {}).get(n["id"]) or Custos(Decimal(n["custo_material"]), Decimal(n["custo_mao_obra"]),
                                                      Decimal(n["custo_equipamento"]))
            saida.append(Linha(n["id"], n["pai_id"], n["ordem"], "item", quantidade=Decimal(n["quantidade"]), custos=c,
                               bdi_tipo=n["bdi_tipo"]))
    return saida


def montar(con: sqlite3.Connection, orc_id: str) -> dict:
    """Orçamento completo e calculado, pronto para a interface, os relatórios e a cópia da revisão."""
    orc = _orcamento(con, orc_id)
    nos = _nos_do_banco(con, orc_id)
    componentes = _componentes(con, orc_id)
    resultado = calcular(_entrada(nos), {t: calcular_bdi(c) for t, c in componentes.items()}, Modo(orc["arredondamento"]),
                         desconto_de(orc))
    por_local: dict[str, list[dict]] = {}
    for q in _linhas(con, """SELECT i.item_eap_id, q.local_id, q.quantidade FROM quantidade_local q
                             JOIN item_orcamento i ON i.id=q.item_orcamento_id JOIN item_eap e ON e.id=i.item_eap_id
                             JOIN local l ON l.id=q.local_id
                             WHERE e.orcamento_id=? AND q.excluido_em IS NULL AND l.excluido_em IS NULL
                             ORDER BY l.ordem""", orc_id):
        por_local.setdefault(q["item_eap_id"], []).append({"local_id": q["local_id"], "quantidade": q["quantidade"]})

    dados = {n["id"]: n for n in nos}
    linhas = []
    for c in resultado.linhas:
        n = dados[c.id]
        linha = {"id": c.id, "pai": c.pai, "tipo": c.tipo, "numero": c.numero, "nivel": c.nivel,
                 "descricao": n["descricao"], "multiplicador": n["multiplicador"], "venda_id": n["venda_id"],
                 "custo_total": _texto(c.custo_total), "preco_total": _texto(c.preco_total),
                 "preco_total_mao_obra": _texto(c.preco_total_mao_obra),
                 "preco_total_material": _texto(c.preco_total_material)}
        if c.tipo == "item":
            linha |= {
                "origem": {"tipo": n["origem_tipo"], "base": n["base"], "uf": n["uf"], "mes": n["mes"],
                           "regime": n["regime"], "codigo": n["codigo"]} | (
                    {"codigo": n["hn_codigo"], "composicao_hn_id": n["composicao_hn_id"]} if n["origem_tipo"] == "HN" else {}) | (
                    {"preco_hn": json.loads(n["preco_hn"])} if n["preco_hn"] else {}),
                "preco_trocado": bool(n["preco_trocado"]),
                "unidade": n["unidade"], "quantidade": n["quantidade"], "memoria": n["memoria"] or "",
                "bdi_tipo": c.bdi_tipo, "bdi": _texto(c.bdi), "custo_material": n["custo_material"],
                "custo_mao_obra": n["custo_mao_obra"], "custo_equipamento": n["custo_equipamento"],
                "custo_unitario": _texto(c.custo_unitario), "preco_unitario": _texto(c.preco_unitario),
                "preco_unitario_mao_obra": _texto(c.preco_unitario_mao_obra),
                "quantidades_local": por_local.get(c.id, [])}
        linhas.append(linha)

    revisoes = con.execute("SELECT COUNT(*) FROM revisao WHERE orcamento_id=? AND excluido_em IS NULL",
                           (orc_id,)).fetchone()[0]
    return {
        "id": orc_id, "obra_id": orc["obra_id"], "obra_nome": orc["obra_nome"], "tipo": orc["tipo"],
        "base": orc["base"], "uf": orc["uf"], "mes": orc["mes"], "regime": orc["regime"],
        "arredondamento": orc["arredondamento"], "desconto": _texto(desconto_de(orc)), "encargos_horista": orc["encargos_horista"] or "",
        "encargos_mensalista": orc["encargos_mensalista"] or "",
        "revisao": f"R{revisoes - 1:02d}" if revisoes else None,
        "pendente_revisao": bool(orc["pendente_revisao"]) or (revisoes == 0 and bool(linhas)),
        "bdi": _bdi_dict(con, componentes, _perfil_bdi(orc["tipologia"])),
        "linhas": linhas,
        "totais": {"custo_total": _texto(resultado.custo_total), "valor_bdi": _texto(resultado.valor_bdi),
                   "preco_total": _texto(resultado.preco_total),
                   "preco_total_mao_obra": _texto(resultado.preco_total_mao_obra),
                   "preco_total_material": _texto(resultado.preco_total_material)},
    }


def desconto_de(orc) -> Decimal:
    """Desconto linear do orçamento, em % (0 quando não há)."""
    try:
        valor = orc["desconto"]
    except (KeyError, IndexError):
        valor = None
    return Decimal(valor or "0")


def atualizar_orcamento(con: sqlite3.Connection, orc_id: str, dados: dict) -> dict:
    """Arredondamento, desconto linear e encargos sociais informados (aparecem nos relatórios)."""
    orc = _orcamento(con, orc_id)
    with con:
        if "desconto" in dados:
            novo = _decimal(dados["desconto"] if dados["desconto"] not in (None, "") else "0", "desconto")
            if not Decimal(0) <= novo < 100:
                raise Invalido("o desconto precisa ficar entre 0 e 100%")
            if novo != desconto_de(orc):
                _atualizar(con, "orcamento", orc_id, desconto=_texto(novo), pendente_revisao=1)
                _historico(con, orc_id, "orcamento", orc_id, "Orçamento", "desconto linear (%)",
                           _texto(desconto_de(orc)), _texto(novo))
        if "arredondamento" in dados and dados["arredondamento"] != orc["arredondamento"]:
            novo = _escolha(dados["arredondamento"], tuple(m.value for m in Modo), "arredondamento")
            _atualizar(con, "orcamento", orc_id, arredondamento=novo)
            _historico(con, orc_id, "orcamento", orc_id, "Orçamento", "arredondamento", orc["arredondamento"], novo)
        for campo in ("encargos_horista", "encargos_mensalista"):
            if campo in dados:
                valor = dados[campo]
                _atualizar(con, "orcamento", orc_id,
                           **{campo: None if valor in (None, "") else _texto(_decimal(valor, "encargos"))})
    return montar(con, orc_id)


# ---------------------------------------------------------------- orçamento: edição da EAP

def _gravar_estrutura(con: sqlite3.Connection, antes: list[eap.No], depois: list[eap.No]) -> None:
    velhos = {n.id: n for n in antes}
    for n in depois:
        v = velhos.get(n.id)
        if v and (v.pai, v.ordem) != (n.pai, n.ordem):
            _atualizar(con, "item_eap", n.id, pai_id=n.pai, ordem=n.ordem)


def _servico(con: sqlite3.Connection, con_bases: sqlite3.Connection, orc: dict, origem: dict) -> dict:
    """Serviço pronto para entrar no orçamento, na data-base dele e com as trocas de preço dele.

    `origem`: {tipo: COMPOSICAO | INSUMO, codigo} da base oficial, ou {tipo: HN, composicao_hn_id}.
    """
    tipo = _escolha(str(origem.get("tipo", "COMPOSICAO")).upper(), ("COMPOSICAO", "INSUMO", "HN"), "tipo da origem")
    onde = f"{orc['base']} {orc['mes']} {orc['uf']}"
    arvore = precos.arvore_do_orcamento(con, con_bases, orc)
    if tipo == "HN":
        hn = precos.composicao_hn(con, origem.get("composicao_hn_id") or "")
        if hn["base"] != orc["base"]:
            raise Invalido(f"a composição {hn['codigo']} usa códigos do {hn['base']} e este orçamento é {orc['base']}; "
                           "crie a composição própria a partir deste orçamento")
        precos.exigir_justificativa(con, orc, hn)
        achado = {"descricao": hn["descricao"], "unidade": hn["unidade"]}
        codigo, rotulo = 0, f"composição {hn['codigo']}"
    else:
        codigo = int(origem.get("codigo") or 0)
        rotulo = f"{tipo.lower()} {codigo}"
        achado = bases.servico(con_bases, orc["base"], orc["uf"], orc["regime"], orc["mes"], tipo, codigo)
        if achado is None:
            raise NaoEncontrado(f"{rotulo} não existe em {onde}")
    custos, trocado = precos.custos_do_item(con, arvore, tipo, codigo, origem.get("composicao_hn_id"))
    if custos is None:
        raise Invalido(f"{rotulo} está sem preço em {onde} ({orc['regime']}); falta preço de algum insumo no estado")
    return {"descricao": achado["descricao"], "unidade": achado["unidade"], "custos": custos, "tipo": tipo, "codigo": codigo,
            "composicao_hn_id": origem.get("composicao_hn_id") if tipo == "HN" else None, "preco_trocado": int(trocado)}


def inserir_no(con: sqlite3.Connection, con_bases: sqlite3.Connection, orc_id: str, dados: dict) -> dict:
    """Nova etapa/grupo (`tipo: grupo`, `descricao`) ou novo item (`tipo: item`, `origem: {tipo, codigo}`)."""
    orc = _orcamento(con, orc_id)
    tipo = _escolha(dados.get("tipo", ""), ("grupo", "item"), "tipo")
    nos = _eap(_nos_do_banco(con, orc_id))
    id = novo_id()
    depois = eap.inserir(nos, id, dados.get("pai_id"), tipo, dados.get("posicao"))
    ordem = next(n.ordem for n in depois if n.id == id)
    momento = agora()
    with con:
        if tipo == "grupo":
            descricao = str(dados.get("descricao") or "").strip() or "Nova etapa"
        else:
            origem = dados.get("origem") or {}
            s = _servico(con, con_bases, orc, origem)
            descricao = str(dados.get("descricao") or "").strip() or s["descricao"]
        con.execute("INSERT INTO item_eap (id, criado_em, alterado_em, orcamento_id, pai_id, ordem, tipo, descricao) "
                    "VALUES (?,?,?,?,?,?,?,?)", (id, momento, momento, orc_id, dados.get("pai_id"), ordem, tipo, descricao))
        if tipo == "item":
            c: Custos = s["custos"]
            _inserir(con, "item_orcamento", item_eap_id=id, origem_tipo=s["tipo"], base=orc["base"], uf=orc["uf"],
                     mes=orc["mes"], regime=orc["regime"], codigo=s["codigo"], unidade=s["unidade"],
                     composicao_hn_id=s["composicao_hn_id"], preco_trocado=s["preco_trocado"],
                     quantidade=_texto(_decimal(dados.get("quantidade", "0"), "quantidade")),
                     memoria=dados.get("memoria"), custo_material=_texto(c.material), custo_mao_obra=_texto(c.mao_obra),
                     custo_equipamento=_texto(c.equipamento),
                     bdi_tipo=_escolha(dados.get("bdi_tipo", "geral"), BDI_TIPOS, "BDI do item"))
        _gravar_estrutura(con, nos, depois)
        _historico(con, orc_id, tipo, id, descricao, "incluido", None, descricao)
    parear(con, orc["obra_id"])
    return montar(con, orc_id) | {"novo_id": id}


def colar(con: sqlite3.Connection, con_bases: sqlite3.Connection, orc_id: str, texto: str, pai_id: str | None,
          aplicar: bool = False) -> dict:
    """Linhas copiadas do Excel (código e quantidade) viram itens da etapa `pai_id`. Sem `aplicar`, só mostra a prévia.

    Linha sem código (cabeçalho, título) é ignorada e avisada. Código que não existe na data-base, ou linha sem
    quantidade, é erro: com erro nada é colado.
    """
    orc = _orcamento(con, orc_id)
    nos = {n["id"]: n for n in _nos_do_banco(con, orc_id)}
    if not pai_id or pai_id not in nos or nos[pai_id]["tipo"] != "grupo":
        raise Invalido("escolha a etapa que vai receber os itens colados")
    linhas, entram = [], []
    for l in regra_colar.ler(str(texto or ""), orc["base"]):
        linha = {"n": l.n, "texto": l.texto, "codigo": codigos.texto(orc["base"], l.codigo) if l.codigo is not None else "",
                 "quantidade": _texto(l.quantidade) if l.quantidade is not None else None, "descricao": "", "unidade": "",
                 "custo_unitario": None, "detalhe": l.problema}
        if l.codigo is None:
            linhas.append(linha | {"situacao": "ignorada"})
            continue
        servico = erro = None
        for tipo in ("COMPOSICAO", "INSUMO"):
            try:
                servico = _servico(con, con_bases, orc, {"tipo": tipo, "codigo": l.codigo})
                break
            except NaoEncontrado:
                erro = f"código {linha['codigo']} não existe em {orc['base']} {orc['mes']} {orc['uf']}"
            except Invalido as e:
                erro = str(e)
                break
        if servico is None or l.problema:
            linhas.append(linha | {"situacao": "erro", "detalhe": l.problema or erro} | (
                {"descricao": servico["descricao"], "unidade": servico["unidade"]} if servico else {}))
            continue
        linhas.append(linha | {"situacao": "entra", "descricao": servico["descricao"], "unidade": servico["unidade"],
                               "custo_unitario": _texto(servico["custos"].total), "tipo": servico["tipo"]})
        entram.append((servico["tipo"], l.codigo, linha["quantidade"]))
    resumo = {s: sum(1 for l in linhas if l["situacao"] == s) for s in ("entra", "erro", "ignorada")}
    saida = {"aplicado": False, "linhas": linhas, "resumo": resumo, "etapa": nos[pai_id]["descricao"]}
    if not aplicar:
        return saida
    erros = [f"linha {l['n']}: {l['detalhe']}" for l in linhas if l["situacao"] == "erro"]
    if erros:
        raise Invalido("nada foi colado. Corrija e cole de novo — " + "; ".join(erros))
    if not entram:
        raise Invalido("nenhuma linha com código e quantidade para colar")
    orcamento = None
    for tipo, codigo, quantidade in entram:
        orcamento = inserir_no(con, con_bases, orc_id, {"tipo": "item", "pai_id": pai_id, "quantidade": quantidade,
                                                        "origem": {"tipo": tipo, "codigo": codigo}})
    return saida | {"aplicado": True, "orcamento": orcamento}


def busca_geral(con: sqlite3.Connection, con_bases: sqlite3.Connection, termo: str, obra_id: str | None = None) -> dict:
    """Busca geral (Ctrl+K): obras, itens lançados nos orçamentos e composições/insumos da base.

    A base consultada é a data-base do orçamento de venda da obra aberta (`obra_id`) ou, sem ela, da obra mexida por
    último; sem nenhuma obra, a referência importada mais recente.
    """
    saida: dict = {"obras": [], "itens": [], "composicoes": [], "insumos": [], "base": None}
    palavras = bases.normalizar(termo or "").split()
    ref = con.execute("""SELECT c.base, c.uf, c.regime, c.mes FROM orcamento c JOIN obra o ON o.id=c.obra_id
                         WHERE c.tipo='venda' AND c.excluido_em IS NULL AND o.excluido_em IS NULL
                         ORDER BY (o.id = ?) DESC, o.alterado_em DESC LIMIT 1""", (obra_id or "",)).fetchone()
    if ref:
        saida["base"] = dict(zip(("base", "uf", "regime", "mes"), ref))
    else:
        refs = bases.listar_referencias(con_bases)
        if refs:
            saida["base"] = {k: refs[0][k] for k in ("base", "uf", "regime", "mes")}
    if len("".join(palavras)) < 2:
        return saida

    def casa(*textos) -> bool:
        junto = bases.normalizar(" ".join(str(t or "") for t in textos))
        return all(p in junto for p in palavras)

    for o in _linhas(con, "SELECT id, nome, cliente, municipio, uf FROM obra WHERE excluido_em IS NULL ORDER BY alterado_em DESC"):
        if casa(o["nome"], o["cliente"], o["municipio"]):
            saida["obras"].append(o)
    itens = _linhas(con, """SELECT e.id AS no_id, e.descricao, i.codigo, i.base, i.origem_tipo, i.unidade, i.quantidade, c.tipo AS orcamento,
                                   o.id AS obra_id, o.nome AS obra, h.codigo AS hn_codigo
                            FROM item_eap e JOIN item_orcamento i ON i.item_eap_id=e.id AND i.excluido_em IS NULL
                            JOIN orcamento c ON c.id=e.orcamento_id AND c.excluido_em IS NULL
                            JOIN obra o ON o.id=c.obra_id AND o.excluido_em IS NULL
                            LEFT JOIN composicao_hn h ON h.id=i.composicao_hn_id
                            WHERE e.excluido_em IS NULL ORDER BY (o.id = ?) DESC, o.alterado_em DESC, c.tipo DESC, e.ordem""",
                    obra_id or "")
    for i in itens:
        codigo = i["hn_codigo"] if i["origem_tipo"] == "HN" else codigos.texto(i["base"], i["codigo"])
        if casa(i["descricao"], codigo):
            saida["itens"].append({k: i[k] for k in ("no_id", "descricao", "unidade", "quantidade", "orcamento", "obra_id", "obra")}
                                  | {"codigo": codigo})
            if len(saida["itens"]) >= 12:
                break
    if saida["base"]:
        b = saida["base"]
        for chave, tipo in (("composicoes", "composicao"), ("insumos", "insumo")):
            saida[chave] = bases.buscar(con_bases, termo, tipo, b["uf"], b["regime"], b["mes"], limite=8, base=b["base"])
    return saida


def _no(con: sqlite3.Connection, no_id: str) -> dict:
    return _linha(con, """SELECT e.*, i.id AS item_id, i.quantidade, i.memoria, i.bdi_tipo FROM item_eap e
                          LEFT JOIN item_orcamento i ON i.item_eap_id=e.id AND i.excluido_em IS NULL
                          WHERE e.id=? AND e.excluido_em IS NULL""", no_id)


_CAMPOS_QUANTIDADE = ("quantidade", "quantidades_local", "memoria")


def _par_na_venda(con: sqlite3.Connection, no: dict) -> bool:
    """O item do meta nasceu de um item da venda que ainda existe: a quantidade dele vem da venda."""
    return bool(no["venda_id"]) and con.execute(
        "SELECT 1 FROM item_eap WHERE id=? AND excluido_em IS NULL", (no["venda_id"],)).fetchone() is not None


def _espelhar_no_meta(con: sqlite3.Connection, venda_no_id: str) -> None:
    """Leva quantidade, memória e locais do item da venda ao item do meta que nasceu dele."""
    origem = _no(con, venda_no_id)
    locais = con.execute("SELECT local_id, quantidade FROM quantidade_local WHERE item_orcamento_id=? AND excluido_em IS NULL",
                         (origem["item_id"],)).fetchall()
    for par in _linhas(con, """SELECT e.id, e.orcamento_id, e.descricao, i.id AS item_id, i.quantidade, i.memoria
                               FROM item_eap e JOIN item_orcamento i ON i.item_eap_id=e.id AND i.excluido_em IS NULL
                               WHERE e.venda_id=? AND e.excluido_em IS NULL""", venda_no_id):
        for campo in ("quantidade", "memoria"):
            if (par[campo] or "") != (origem[campo] or ""):
                _atualizar(con, "item_orcamento", par["item_id"], **{campo: origem[campo]})
                _historico(con, par["orcamento_id"], "item", par["id"], par["descricao"], campo, par[campo], origem[campo],
                           "aba Quantidades")
        _excluir(con, "quantidade_local", "item_orcamento_id=?", par["item_id"])
        for local_id, quantidade in locais:
            _inserir(con, "quantidade_local", item_orcamento_id=par["item_id"], local_id=local_id, quantidade=quantidade)


def atualizar_no(con: sqlite3.Connection, no_id: str, dados: dict) -> dict:
    no = _no(con, no_id)
    orc_id = no["orcamento_id"]
    if no["tipo"] == "item" and any(c in dados for c in _CAMPOS_QUANTIDADE) and _par_na_venda(con, no):
        raise Invalido("a quantidade deste item vem do orçamento de venda: altere na aba Quantidades")

    def mudar(tabela: str, id: str, campo: str, novo, entidade: str) -> None:
        if (no[campo] or "") != (novo or ""):
            _atualizar(con, tabela, id, **{campo: novo})
            _historico(con, orc_id, entidade, no_id, no["descricao"], campo, no[campo], novo)

    with con:
        if "descricao" in dados:
            descricao = str(dados["descricao"] or "").strip()
            if not descricao:
                raise Invalido("a descrição não pode ficar vazia")
            mudar("item_eap", no_id, "descricao", descricao, no["tipo"])
        if no["tipo"] == "grupo":
            if "multiplicador" in dados:
                m = _decimal(dados["multiplicador"], "multiplicador")
                if m <= 0:
                    raise Invalido("o multiplicador da etapa precisa ser maior que zero")
                mudar("item_eap", no_id, "multiplicador", _texto(m), "grupo")
        else:
            if "quantidades_local" in dados:
                _excluir(con, "quantidade_local", "item_orcamento_id=?", no["item_id"])
                for q in dados["quantidades_local"] or []:
                    if not con.execute("SELECT 1 FROM local WHERE id=? AND excluido_em IS NULL", (q["local_id"],)).fetchone():
                        raise Invalido("local não encontrado")
                    valor = _decimal(q["quantidade"], "quantidade do local")
                    if valor:
                        _inserir(con, "quantidade_local", item_orcamento_id=no["item_id"], local_id=q["local_id"],
                                 quantidade=_texto(valor))
                soma = _soma_locais(con, no["item_id"])
                if soma is not None:
                    dados = dados | {"quantidade": soma}
            if "quantidade" in dados:
                mudar("item_orcamento", no["item_id"], "quantidade", _texto(_decimal(dados["quantidade"], "quantidade")), "item")
            if "memoria" in dados:
                mudar("item_orcamento", no["item_id"], "memoria", str(dados["memoria"] or ""), "item")
            if "bdi_tipo" in dados:
                mudar("item_orcamento", no["item_id"], "bdi_tipo", _escolha(dados["bdi_tipo"], BDI_TIPOS, "BDI do item"), "item")
            if any(c in dados for c in _CAMPOS_QUANTIDADE):
                _espelhar_no_meta(con, no_id)
    return montar(con, orc_id)


def quantidades(con: sqlite3.Connection, obra_id: str) -> dict:
    """Aba Quantidades: os itens da venda com quantidade e memória, o que o meta tem de cada um e os itens só do meta."""
    obra = obter_obra(con, obra_id)
    ids = {o["tipo"]: o["id"] for o in obra["orcamentos"]}
    venda = montar(con, ids["venda"])
    meta = montar(con, ids["meta"]) if "meta" in ids else None
    pares = {l["venda_id"]: l for l in (meta["linhas"] if meta else []) if l["tipo"] == "item" and l["venda_id"]}
    vivos = {l["id"] for l in venda["linhas"]}
    hn = dict(con.execute("SELECT id, codigo FROM composicao_hn").fetchall())

    def codigo(l: dict) -> str:
        o = l["origem"]
        return hn.get(o.get("composicao_hn_id"), "") if o["tipo"] == "HN" else codigos.texto(o["base"], o["codigo"])

    def basica(l: dict) -> dict:
        saida = {k: l[k] for k in ("id", "pai", "tipo", "numero", "nivel", "descricao")}
        if l["tipo"] == "item":
            saida |= {k: l[k] for k in ("unidade", "quantidade", "memoria", "quantidades_local")} | {"codigo": codigo(l)}
        return saida

    linhas, divergentes = [], 0
    for l in venda["linhas"]:
        x = basica(l)
        if l["tipo"] == "item":
            par = pares.get(l["id"])
            x["meta"] = None if par is None else {
                "no_id": par["id"], "quantidade": par["quantidade"],
                "igual": Decimal(par["quantidade"]) == Decimal(l["quantidade"])}
            divergentes += bool(par and not x["meta"]["igual"])
        linhas.append(x)
    so_meta = [basica(l) for l in (meta["linhas"] if meta else [])
               if l["tipo"] == "item" and l["venda_id"] not in vivos]
    return {"obra_id": obra_id, "venda_id": venda["id"], "meta_id": meta["id"] if meta else None, "tem_meta": bool(meta),
            "linhas": linhas, "so_meta": so_meta, "divergentes": divergentes,
            "sem_par": sum(1 for l in linhas if l["tipo"] == "item" and meta and l["meta"] is None)}


def igualar_quantidades(con: sqlite3.Connection, obra_id: str) -> dict:
    """Leva ao meta a quantidade (e memória e locais) de cada item da venda; para orçamentos de antes da aba."""
    q = quantidades(con, obra_id)
    with con:
        for l in q["linhas"]:
            if l["tipo"] == "item" and l["meta"]:
                _espelhar_no_meta(con, l["id"])
    return quantidades(con, obra_id)


def mover_no(con: sqlite3.Connection, no_id: str, pai_id: str | None, posicao: int | None) -> dict:
    no = _no(con, no_id)
    nos = _eap(_nos_do_banco(con, no["orcamento_id"]))
    numeros = eap.numerar(nos)
    depois = eap.mover(nos, no_id, pai_id, posicao)
    with con:
        _gravar_estrutura(con, nos, depois)
        _historico(con, no["orcamento_id"], no["tipo"], no_id, no["descricao"], "posicao", numeros[no_id],
                   eap.numerar(depois)[no_id])
    return montar(con, no["orcamento_id"])


def excluir_no(con: sqlite3.Connection, no_id: str) -> dict:
    no = _no(con, no_id)
    nos = _eap(_nos_do_banco(con, no["orcamento_id"]))
    depois = eap.excluir(nos, no_id)
    fora = {n.id for n in nos} - {n.id for n in depois}
    with con:
        for id in fora:
            _excluir(con, "item_eap", "id=?", id)
            _excluir(con, "item_orcamento", "item_eap_id=?", id)
        _gravar_estrutura(con, nos, depois)
        _historico(con, no["orcamento_id"], no["tipo"], no_id, no["descricao"], "excluido", no["descricao"], None)
    return montar(con, no["orcamento_id"])


def restaurar_no(con: sqlite3.Connection, no_id: str) -> dict:
    """Desfaz a exclusão de um item ou de uma etapa (com o que foi excluído junto) e devolve ao lugar."""
    no = _linha(con, "SELECT * FROM item_eap WHERE id=?", no_id)
    if no["excluido_em"] is None:
        raise Invalido("este item não está excluído")
    if no["pai_id"] and not con.execute("SELECT 1 FROM item_eap WHERE id=? AND excluido_em IS NULL",
                                        (no["pai_id"],)).fetchone():
        raise Invalido("a etapa deste item também foi excluída; restaure a etapa primeiro")
    orc_id = no["orcamento_id"]
    with con:
        voltar, fila = [], [no_id]
        while fila:
            atual = fila.pop()
            voltar.append(atual)
            fila += [f for (f,) in con.execute("SELECT id FROM item_eap WHERE pai_id=? AND excluido_em>=?",
                                               (atual, no["excluido_em"]))]
        for id in voltar:
            con.execute("UPDATE item_eap SET excluido_em=NULL, alterado_em=? WHERE id=?", (agora(), id))
            con.execute("UPDATE item_orcamento SET excluido_em=NULL, alterado_em=? WHERE item_eap_id=?", (agora(), id))
        nos = _eap(_nos_do_banco(con, orc_id))
        _gravar_estrutura(con, nos, eap.mover(nos, no_id, no["pai_id"], no["ordem"]))
        _historico(con, orc_id, no["tipo"], no_id, no["descricao"], "incluido", None, "exclusão desfeita")
    return montar(con, orc_id)


_COPIA_ITEM = ("origem_tipo, base, uf, mes, regime, codigo, unidade, quantidade, memoria, custo_material, custo_mao_obra, "
               "custo_equipamento, bdi_tipo, composicao_hn_id, preco_trocado, preco_hn")


def duplicar_no(con: sqlite3.Connection, no_id: str) -> dict:
    """Copia o item (ou a etapa com tudo dentro) logo abaixo do original."""
    no = _no(con, no_id)
    orc_id = no["orcamento_id"]
    nos = _eap(_nos_do_banco(con, orc_id))
    estrutura = eap.inserir(nos, "novo", no["pai_id"], no["tipo"], no["ordem"] + 1)  # valida e abre o espaço
    momento = agora()

    def copiar(origem: str, pai: str | None, ordem: int) -> str:
        id = novo_id()
        con.execute("""INSERT INTO item_eap (id, criado_em, alterado_em, orcamento_id, pai_id, ordem, tipo, descricao, multiplicador)
                       SELECT ?, ?, ?, orcamento_id, ?, ?, tipo, descricao, multiplicador FROM item_eap WHERE id=?""",
                    (id, momento, momento, pai, ordem, origem))
        item = con.execute("SELECT id FROM item_orcamento WHERE item_eap_id=? AND excluido_em IS NULL", (origem,)).fetchone()
        if item:
            item_id = novo_id()
            con.execute(f"""INSERT INTO item_orcamento (id, criado_em, alterado_em, item_eap_id, {_COPIA_ITEM})
                            SELECT ?, ?, ?, ?, {_COPIA_ITEM} FROM item_orcamento WHERE id=?""",
                        (item_id, momento, momento, id, item[0]))
            for local_id, quantidade in con.execute(
                    "SELECT local_id, quantidade FROM quantidade_local WHERE item_orcamento_id=? AND excluido_em IS NULL",
                    (item[0],)).fetchall():
                _inserir(con, "quantidade_local", item_orcamento_id=item_id, local_id=local_id, quantidade=quantidade)
        for filho in sorted((n for n in nos if n.pai == origem), key=lambda n: n.ordem):
            copiar(filho.id, id, filho.ordem)
        return id

    with con:
        _gravar_estrutura(con, nos, [n for n in estrutura if n.id != "novo"])
        id = copiar(no_id, no["pai_id"], no["ordem"] + 1)
        _historico(con, orc_id, no["tipo"], id, no["descricao"], "incluido", None, f"cópia de {no['descricao']}")
    return montar(con, orc_id) | {"novo_id": id}


def analitico_do_item(con: sqlite3.Connection, con_bases: sqlite3.Connection, no_id: str) -> list[dict]:
    """Composição aberta do item, com os preços da referência em que o item foi orçado e as trocas do orçamento."""
    i = _linha(con, """SELECT i.*, e.orcamento_id FROM item_orcamento i JOIN item_eap e ON e.id=i.item_eap_id
                       WHERE e.id=? AND e.excluido_em IS NULL AND i.excluido_em IS NULL""", no_id)
    custo = Decimal(i["custo_material"]) + Decimal(i["custo_mao_obra"]) + Decimal(i["custo_equipamento"])
    return precos.analitico(con, con_bases, i["orcamento_id"], i["origem_tipo"], i["codigo"], i["composicao_hn_id"],
                            (i["uf"], i["regime"], i["mes"]), i["unidade"], custo)


def sicro_do_item(con: sqlite3.Connection, con_bases: sqlite3.Connection, no_id: str) -> dict:
    """Item do SICRO aberto como o DNIT publica (seções, parcelas, transporte), com os preços do orçamento."""
    i = _linha(con, """SELECT i.*, e.orcamento_id FROM item_orcamento i JOIN item_eap e ON e.id=i.item_eap_id
                       WHERE e.id=? AND e.excluido_em IS NULL AND i.excluido_em IS NULL""", no_id)
    if i["base"] != "SICRO" or i["origem_tipo"] != "COMPOSICAO":
        raise Invalido("este item não é uma composição do SICRO")
    arvore = precos.Arvore(con_bases, "SICRO", i["uf"], i["regime"], i["mes"], precos.trocas_do_orcamento(con, i["orcamento_id"]))
    return precos.sicro_aberta(arvore, i["codigo"])


def analiticos(con: sqlite3.Connection, con_bases: sqlite3.Connection, orcamento: dict) -> dict[str, list[dict]]:
    """Composição aberta de todos os itens de um orçamento montado (para o Excel analítico)."""
    cache: dict[tuple, list[dict]] = {}
    saida = {}
    for l in orcamento["linhas"]:
        if l["tipo"] == "item":
            o = l["origem"]
            chave = (o["tipo"], o["codigo"], o["uf"], o["regime"], o["mes"])
            if chave not in cache:
                cache[chave] = precos.analitico(
                    con, con_bases, orcamento["id"], o["tipo"], 0 if o["tipo"] == "HN" else o["codigo"],
                    o.get("composicao_hn_id"), (o["uf"], o["regime"], o["mes"]), l["unidade"], Decimal(l["custo_unitario"]))
            saida[l["id"]] = cache[chave]
    return saida


def sicro_abertas(con: sqlite3.Connection, con_bases: sqlite3.Connection, orcamento: dict) -> dict[str, dict]:
    """Itens que são composição do SICRO, abertos como o DNIT publica (para o Excel analítico)."""
    trocas = precos.trocas_do_orcamento(con, orcamento["id"])
    arvores: dict[tuple, precos.Arvore] = {}
    saida = {}
    for l in orcamento["linhas"]:
        o = l.get("origem")
        if l["tipo"] == "item" and o["base"] == "SICRO" and o["tipo"] == "COMPOSICAO":
            ref = (o["uf"], o["regime"], o["mes"])
            if ref not in arvores:
                arvores[ref] = precos.Arvore(con_bases, "SICRO", *ref, trocas)
            saida[l["id"]] = precos.sicro_aberta(arvores[ref], o["codigo"])
    return saida


# ---------------------------------------------------------------- revisões

def _rotulo(numero: int) -> str:
    return f"R{numero:02d}"


def _revisao_dict(r: dict) -> dict:
    return {"numero": r["numero"], "rotulo": _rotulo(r["numero"]), "data": r["data"], "motivo": r["motivo"],
            "custo_total": r["custo_total"], "preco_total": r["preco_total"]}


def listar_revisoes(con: sqlite3.Connection, orc_id: str) -> list[dict]:
    _orcamento(con, orc_id)
    return [_revisao_dict(r) for r in _linhas(
        con, "SELECT numero, data, motivo, custo_total, preco_total FROM revisao WHERE orcamento_id=? "
             "AND excluido_em IS NULL ORDER BY numero", orc_id)]


def _emitir(con: sqlite3.Connection, orc_id: str, motivo: str) -> dict:
    """Grava a cópia congelada. Quem chama abre a transação."""
    numero = con.execute("SELECT COUNT(*) FROM revisao WHERE orcamento_id=?", (orc_id,)).fetchone()[0]
    copia = montar(con, orc_id) | {"revisao": _rotulo(numero), "pendente_revisao": False}
    _inserir(con, "revisao", orcamento_id=orc_id, numero=numero, data=agora(), motivo=motivo,
             custo_total=copia["totais"]["custo_total"], preco_total=copia["totais"]["preco_total"],
             copia=json.dumps(copia, ensure_ascii=False))
    _atualizar(con, "orcamento", orc_id, pendente_revisao=0)
    return _revisao_dict(_linha(con, "SELECT * FROM revisao WHERE orcamento_id=? AND numero=?", orc_id, numero))


def emitir_revisao(con: sqlite3.Connection, orc_id: str, motivo: str) -> dict:
    _orcamento(con, orc_id)
    motivo = (motivo or "").strip()
    if not motivo:
        raise Invalido("informe o motivo da revisão")
    with con:
        return _emitir(con, orc_id, motivo)


def copia_da_revisao(con: sqlite3.Connection, orc_id: str, numero: int) -> dict:
    r = _linha(con, "SELECT copia FROM revisao WHERE orcamento_id=? AND numero=? AND excluido_em IS NULL", orc_id, numero)
    return json.loads(r["copia"])


def comparativo(con: sqlite3.Connection, orc_id: str, de: str, para: str) -> dict:
    """Diferenças item a item entre duas revisões, ou entre uma revisão e a situação atual (`atual`)."""
    def situacao(qual: str) -> dict:
        if qual == "atual":
            return montar(con, orc_id)
        if not qual.isdigit():
            raise Invalido("revisão inválida")
        return copia_da_revisao(con, orc_id, int(qual))

    a, d = situacao(de), situacao(para)
    motivo = None
    if para != "atual":
        motivo = _linha(con, "SELECT motivo FROM revisao WHERE orcamento_id=? AND numero=?", orc_id, int(para))["motivo"]
    diferencas = [{"id": x.id, "situacao": x.situacao, "antes": x.antes, "depois": x.depois,
                   "dif_quantidade": _texto(x.dif_quantidade), "dif_preco": _texto(x.dif_preco),
                   "dif_total": _texto(x.dif_total)} for x in revisao.comparar(a["linhas"], d["linhas"])]
    return {"de": de, "para": para, "motivo": motivo, "diferencas": diferencas,
            "total_de": a["totais"]["preco_total"], "total_para": d["totais"]["preco_total"],
            "dif_total": _texto(Decimal(d["totais"]["preco_total"]) - Decimal(a["totais"]["preco_total"]))}


def historico(con: sqlite3.Connection, orc_id: str, limite: int = 300) -> list[dict]:
    _orcamento(con, orc_id)
    return _linhas(con, """SELECT criado_em AS data, entidade, descricao, campo, antes, depois, motivo
                           FROM historico_alteracao WHERE orcamento_id=? AND excluido_em IS NULL
                           ORDER BY rowid DESC LIMIT ?""", orc_id, limite)


def reajustar(con: sqlite3.Connection, con_bases: sqlite3.Connection, orc_id: str, mes: str, regime: str,
              motivo: str) -> dict:
    """Leva o orçamento para outra data-base (mês e/ou regime). Sempre gera revisão nova; a anterior fica intacta.

    Item sem preço na nova referência mantém o preço e a origem antigos e é devolvido em `sem_preco`.
    """
    orc = _orcamento(con, orc_id)
    motivo = (motivo or "").strip()
    regime = _escolha(regime, REGIMES, "regime")
    if not motivo:
        raise Invalido("informe o motivo da mudança de data-base")
    if (mes, regime) == (orc["mes"], orc["regime"]):
        raise Invalido("o orçamento já está nessa data-base")
    if not bases._referencia(con_bases, orc["base"], orc["uf"], regime, mes):
        raise Invalido(f"{orc['base']} {mes} {orc['uf']} não foi importado")
    sem_preco = []
    with con:
        atual = montar(con, orc_id)
        if atual["pendente_revisao"] or atual["revisao"] is None:
            _emitir(con, orc_id, f"Situação antes de mudar a data-base para {mes} ({regime})")
        arvore = precos.Arvore(con_bases, orc["base"], orc["uf"], regime, mes, precos.trocas_do_orcamento(con, orc_id))
        for l in atual["linhas"]:
            if l["tipo"] != "item":
                continue
            o = l["origem"]
            c, trocado = precos.custos_do_item(con, arvore, o["tipo"], 0 if o["tipo"] == "HN" else o["codigo"],
                                               o.get("composicao_hn_id"))
            if c is None:
                sem_preco.append({"numero": l["numero"], "codigo": o["codigo"], "descricao": l["descricao"]})
                continue
            con.execute("""UPDATE item_orcamento SET mes=?, regime=?, custo_material=?, custo_mao_obra=?,
                           custo_equipamento=?, preco_trocado=?, alterado_em=? WHERE item_eap_id=? AND excluido_em IS NULL""",
                        (mes, regime, _texto(c.material), _texto(c.mao_obra), _texto(c.equipamento), int(trocado), agora(),
                         l["id"]))
        _atualizar(con, "orcamento", orc_id, mes=mes, regime=regime)
        _historico(con, orc_id, "orcamento", orc_id, "Orçamento", "data_base", f"{orc['mes']} {orc['regime']}",
                   f"{mes} {regime}", motivo)
        _emitir(con, orc_id, motivo)
    return {"orcamento": montar(con, orc_id), "sem_preco": sem_preco}


def comparar_regimes(con: sqlite3.Connection, con_bases: sqlite3.Connection, orc_id: str) -> dict:
    """Total do orçamento com e sem desoneração, no mês da data-base. Item sem preço no outro regime mantém o atual."""
    orc = _orcamento(con, orc_id)
    nos = _nos_do_banco(con, orc_id)
    bdi = {t: calcular_bdi(c) for t, c in _componentes(con, orc_id).items()}
    saida = {}
    for regime in ("SD", "CD"):
        custos, sem_preco = {}, 0
        if regime != orc["regime"]:
            arvore = precos.Arvore(con_bases, orc["base"], orc["uf"], regime, orc["mes"], precos.trocas_do_orcamento(con, orc_id))
            for n in nos:
                if n["tipo"] != "item" or n["preco_hn"]:
                    continue
                c, _ = precos.custos_do_item(con, arvore, n["origem_tipo"], n["codigo"], n["composicao_hn_id"])
                if c is None:
                    sem_preco += 1
                else:
                    custos[n["id"]] = c
        r = calcular(_entrada(nos, custos), bdi, Modo(orc["arredondamento"]), desconto_de(orc))
        saida[regime] = {"custo_total": _texto(r.custo_total), "preco_total": _texto(r.preco_total),
                         "sem_preco": sem_preco, "atual": regime == orc["regime"],
                         "importado": bool(bases._referencia(con_bases, orc["base"], orc["uf"], regime, orc["mes"]))}
    return saida


# ---------------------------------------------------------------- curva ABC

def _fatores(orcamento: dict) -> dict[str, Decimal]:
    """Para cada linha, o produto dos multiplicadores das etapas acima dela."""
    fator: dict[str, Decimal] = {}
    for l in orcamento["linhas"]:  # pai sempre vem antes dos filhos
        acima = fator[l["pai"]] if l["pai"] else Decimal(1)
        fator[l["id"]] = acima * (Decimal(l["multiplicador"]) if l["tipo"] == "grupo" else 1)
    return fator


def _abc(itens: dict, limite_a: Decimal, limite_b: Decimal) -> dict:
    """`itens`: chave -> {valor: Decimal, quantidade: Decimal, ...campos de exibição}."""
    classificado = abc.classificar([(k, v["valor"].quantize(Decimal("0.01"))) for k, v in itens.items()], limite_a, limite_b)
    linhas = [{k: v for k, v in itens[l.chave].items() if k not in ("valor", "quantidade")} | {
        "quantidade": _texto(itens[l.chave]["quantidade"].quantize(Decimal("0.0001")).normalize()),
        "valor": _texto(l.valor), "percentual": _texto(l.percentual), "acumulado": _texto(l.acumulado),
        "faixa": l.faixa} for l in classificado]
    return {"total": _texto(sum((l.valor for l in classificado), Decimal("0.00"))), "linhas": linhas,
            "limite_a": _texto(limite_a), "limite_b": _texto(limite_b)}


def curva_abc(con: sqlite3.Connection, con_bases: sqlite3.Connection, orc_id: str, tipo: str,
              limite_a: Decimal | None = None, limite_b: Decimal | None = None) -> dict:
    """`servicos`: pelo preço de venda de cada serviço. `insumos`: pelo custo, abrindo as composições até os insumos.

    Sem limites informados, valem os de Configurações (padrão 80 / 95).
    """
    limites = configuracao.limites(con)
    limite_a = Decimal(limites["abc_a"]) if limite_a is None else limite_a
    limite_b = Decimal(limites["abc_b"]) if limite_b is None else limite_b
    orcamento = montar(con, orc_id)
    fator = _fatores(orcamento)
    itens: dict = {}
    if _escolha(tipo, ("servicos", "insumos"), "tipo") == "servicos":
        for l in orcamento["linhas"]:
            if l["tipo"] == "item":
                chave = (l["origem"]["tipo"], l["origem"]["codigo"], l["descricao"], l["bdi_tipo"])
                x = itens.setdefault(chave, {"codigo": l["origem"]["codigo"], "descricao": l["descricao"],
                                             "unidade": l["unidade"], "valor": Decimal(0), "quantidade": Decimal(0)})
                x["valor"] += Decimal(l["preco_total"]) * fator[l["id"]]
                x["quantidade"] += Decimal(l["quantidade"]) * fator[l["id"]]
        return _abc(itens, limite_a, limite_b)

    for chave, i in precos.insumos_do_orcamento(con, con_bases, orcamento).items():
        itens[chave] = {"codigo": i["codigo"], "descricao": i["descricao"], "unidade": i["unidade"], "classe": i["classe"],
                        "preco": _texto(i["preco"]), "valor": i["valor"], "quantidade": i["quantidade"]}
    return _abc(itens, limite_a, limite_b)


# ---------------------------------------------------------------- orçamento meta e margem

def _mesmo_servico(v: dict, m: dict) -> bool:
    if v["tipo"] != m["tipo"]:
        return False
    if v["tipo"] == "grupo":
        return _chave(v["descricao"]) == _chave(m["descricao"])
    return (v["origem_tipo"], str(v["codigo"]), v["composicao_hn_id"]) == (m["origem_tipo"], str(m["codigo"]), m["composicao_hn_id"])


def _chave(texto: str) -> str:
    sem = unicodedata.normalize("NFD", str(texto or "")).encode("ascii", "ignore").decode()
    return " ".join(sem.lower().split())


def parear(con: sqlite3.Connection, obra_id: str) -> int:
    """Liga ao par da venda cada linha do meta que ficou sem vínculo (lançada nos dois depois de o meta existir).

    O par é a linha da venda ainda livre, debaixo da etapa par, com o mesmo serviço (item: mesma origem e código;
    etapa: mesmo nome). Cada linha da venda tem no máximo um par; o que já está ligado não muda. Devolve quantas
    linhas ligou.
    """
    ids = {o["tipo"]: o["id"] for o in obter_obra(con, obra_id)["orcamentos"]}
    if "venda" not in ids or "meta" not in ids:
        return 0
    venda, meta = _nos_do_banco(con, ids["venda"]), _nos_do_banco(con, ids["meta"])
    vivos = {n["id"] for n in venda}
    usados = {n["venda_id"] for n in meta if n["venda_id"] in vivos}
    filhos_venda: dict[str | None, list[dict]] = {}
    filhos_meta: dict[str | None, list[dict]] = {}
    for n in sorted(venda, key=lambda n: n["ordem"]):
        filhos_venda.setdefault(n["pai_id"], []).append(n)
    for n in sorted(meta, key=lambda n: n["ordem"]):
        filhos_meta.setdefault(n["pai_id"], []).append(n)
    novos: list[tuple[str, str]] = []

    def descer(meta_pai: str | None, venda_pai: str | None) -> None:
        for n in filhos_meta.get(meta_pai, []):
            par = n["venda_id"] if n["venda_id"] in vivos else None
            if par is None and (meta_pai is None or venda_pai is not None):
                livres = [v for v in filhos_venda.get(venda_pai, []) if v["id"] not in usados and _mesmo_servico(v, n)]
                livres.sort(key=lambda v: _chave(v["descricao"]) != _chave(n["descricao"]))  # mesmo nome primeiro
                if livres:
                    par = livres[0]["id"]
                    usados.add(par)
                    novos.append((n["id"], par))
            if n["tipo"] == "grupo":
                descer(n["id"], par)

    descer(None, None)
    if novos:
        momento = agora()
        with con:
            for meta_no, venda_no in novos:
                con.execute("UPDATE item_eap SET venda_id=?, alterado_em=? WHERE id=?", (venda_no, momento, meta_no))
                con.execute("""UPDATE item_orcamento SET item_venda_id=(SELECT id FROM item_orcamento WHERE item_eap_id=?
                               AND excluido_em IS NULL), alterado_em=? WHERE item_eap_id=? AND excluido_em IS NULL""",
                            (venda_no, momento, meta_no))
                _espelhar_no_meta(con, venda_no)  # a quantidade do item ligado passa a ser a da venda
    return len(novos)


def criar_meta(con: sqlite3.Connection, obra_id: str) -> dict:
    """Cria o orçamento meta (custo real da HN) como cópia do de venda: mesma EAP, mesmos custos, sem BDI.

    Cada linha guarda a linha de venda de que nasceu, para o comparativo de margem. Daí em diante os dois são
    independentes: mexer no meta nunca altera a venda.
    """
    obra = obter_obra(con, obra_id)
    if any(o["tipo"] == "meta" for o in obra["orcamentos"]):
        raise Invalido("esta obra já tem orçamento meta")
    venda = _orcamento(con, next(o["id"] for o in obra["orcamentos"] if o["tipo"] == "venda"))
    nos = _nos_do_banco(con, venda["id"])
    momento = agora()
    with con:
        meta_id = _inserir(con, "orcamento", obra_id=obra_id, tipo="meta", base=venda["base"], uf=venda["uf"],
                           mes=venda["mes"], regime=venda["regime"], arredondamento=venda["arredondamento"],
                           encargos_horista=venda["encargos_horista"], encargos_mensalista=venda["encargos_mensalista"])
        novo = {n["id"]: novo_id() for n in nos}
        for n in sorted(nos, key=lambda n: n["pai_id"] is not None):  # raízes primeiro; a ordem entre irmãos é copiada
            con.execute("""INSERT INTO item_eap (id, criado_em, alterado_em, orcamento_id, pai_id, ordem, tipo, descricao,
                           multiplicador, venda_id) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                        (novo[n["id"]], momento, momento, meta_id, novo.get(n["pai_id"]), n["ordem"], n["tipo"],
                         n["descricao"], n["multiplicador"], n["id"]))
            if n["tipo"] == "item":
                item_id = novo_id()
                con.execute(f"""INSERT INTO item_orcamento (id, criado_em, alterado_em, item_eap_id, item_venda_id, {_COPIA_ITEM})
                                SELECT ?, ?, ?, ?, ?, {_COPIA_ITEM} FROM item_orcamento WHERE id=?""",
                            (item_id, momento, momento, novo[n["id"]], n["id"], n["item_id"]))
                con.execute("UPDATE item_orcamento SET bdi_tipo='nenhum' WHERE id=?", (item_id,))
                for local_id, quantidade in con.execute(
                        "SELECT local_id, quantidade FROM quantidade_local WHERE item_orcamento_id=? AND excluido_em IS NULL",
                        (n["item_id"],)).fetchall():
                    _inserir(con, "quantidade_local", item_orcamento_id=item_id, local_id=local_id, quantidade=quantidade)
        for t in _linhas(con, "SELECT insumo, preco, fonte, motivo FROM substituicao_preco WHERE orcamento_id=? "
                              "AND excluido_em IS NULL", venda["id"]):
            _inserir(con, "substituicao_preco", orcamento_id=meta_id, **t)
        _historico(con, meta_id, "orcamento", meta_id, "Orçamento meta", "criado", None, "cópia do orçamento de venda")
    return obter_obra(con, obra_id)


_SERVICO_DO_ITEM = ("origem_tipo", "base", "uf", "mes", "regime", "codigo", "unidade", "composicao_hn_id", "preco_trocado",
                    "preco_hn", "custo_material", "custo_mao_obra", "custo_equipamento")


def venda_pelo_meta(con: sqlite3.Connection, obra_id: str, aplicar: bool, motivo: str = "") -> dict:
    """Obra particular: a venda passa a ter o custo do meta (preços e serviços da HN) + o BDI da venda.

    Cada item da venda ligado a um item do meta recebe o serviço e o custo unitário dele; as trocas de preço do meta
    (com a fonte) passam para a venda. Quantidade, EAP e BDI da venda não mudam. Item só de um lado fica como está e
    aparece na prévia. Sem `aplicar`, só a prévia. Em licitação não: a venda segue a base oficial (art. 23, § 2º)."""
    obra = obter_obra(con, obra_id)
    if obra["modo"] == "licitacao":
        raise Invalido("modo licitação: o preço de referência da venda segue a base oficial (art. 23, § 2º, da Lei "
                       "14.133/2021); a venda não sai do custo do meta")
    ids = {o["tipo"]: o["id"] for o in obra["orcamentos"]}
    if "meta" not in ids:
        raise Invalido("crie o orçamento meta primeiro (aba Meta): a venda sai do custo dele")
    venda, meta = _orcamento(con, ids["venda"]), ids["meta"]
    nos_venda, nos_meta = _nos_do_banco(con, venda["id"]), _nos_do_banco(con, meta)
    por_venda = {n["venda_id"]: n for n in nos_meta if n["tipo"] == "item" and n["venda_id"]}
    itens_venda = [n for n in nos_venda if n["tipo"] == "item"]
    pares = [(v, por_venda[v["id"]]) for v in itens_venda if v["id"] in por_venda]
    mudam = [(v, m) for v, m in pares if any(str(v[c] or "") != str(m[c] or "") for c in _SERVICO_DO_ITEM)]
    ligados = {v["id"] for v in itens_venda}
    so_no_meta = [n["descricao"] for n in nos_meta if n["tipo"] == "item" and n["venda_id"] not in ligados]
    so_na_venda = [v["descricao"] for v in itens_venda if v["id"] not in por_venda]
    custos = {v["id"]: Custos(Decimal(m["custo_material"]), Decimal(m["custo_mao_obra"]), Decimal(m["custo_equipamento"]))
              for v, m in pares}
    bdi = {t: calcular_bdi(c) for t, c in _componentes(con, venda["id"]).items()}
    modo, desconto = Modo(venda["arredondamento"]), desconto_de(venda)
    antes = calcular(_entrada(nos_venda), bdi, modo, desconto)
    depois = calcular(_entrada(nos_venda, custos), bdi, modo, desconto)
    saida = {"custo_antes": _texto(antes.custo_total), "preco_antes": _texto(antes.preco_total),
             "custo_depois": _texto(depois.custo_total), "preco_depois": _texto(depois.preco_total),
             "itens_mudam": len(mudam), "itens_ligados": len(pares), "so_no_meta": so_no_meta, "so_na_venda": so_na_venda,
             "orcamento": None}
    if not aplicar:
        return saida
    motivo = motivo.strip() or "venda pelo custo do meta (obra particular)"
    with con:
        for v, m in mudam:
            con.execute(f"UPDATE item_orcamento SET {', '.join(f'{c}=?' for c in _SERVICO_DO_ITEM)}, alterado_em=? "
                        "WHERE id=? AND excluido_em IS NULL",
                        (*[m[c] for c in _SERVICO_DO_ITEM], agora(), v["item_id"]))
        _excluir(con, "substituicao_preco", "orcamento_id=?", venda["id"])
        for t in _linhas(con, "SELECT insumo, preco, fonte, motivo FROM substituicao_preco WHERE orcamento_id=? "
                              "AND excluido_em IS NULL", meta):
            _inserir(con, "substituicao_preco", orcamento_id=venda["id"], **t)
        _historico(con, venda["id"], "orcamento", venda["id"], "Orçamento de venda", "custo",
                   saida["custo_antes"], saida["custo_depois"], motivo)
    return saida | {"orcamento": montar(con, venda["id"])}


def margem(con: sqlite3.Connection, obra_id: str) -> dict:
    """Comparativo venda × meta: preço de venda, custo meta e margem por item, por etapa e total."""
    obra = obter_obra(con, obra_id)
    ids = {o["tipo"]: o["id"] for o in obra["orcamentos"]}
    if "meta" not in ids:
        raise NaoEncontrado("esta obra ainda não tem orçamento meta")
    venda, meta = montar(con, ids["venda"]), montar(con, ids["meta"])
    m = comparar_venda_meta(venda["linhas"], meta["linhas"], Decimal(venda["totais"]["preco_total"]),
                            Decimal(meta["totais"]["custo_total"]))
    nivel = {l["id"]: l["nivel"] for l in venda["linhas"] + meta["linhas"]}

    def texto(valor: Decimal | None) -> str | None:
        return None if valor is None else _texto(valor)

    return {"obra_id": obra_id, "venda_id": ids["venda"], "meta_id": ids["meta"],
            "venda": _texto(m.venda), "meta": _texto(m.meta), "margem": _texto(m.margem), "margem_pct": texto(m.margem_pct),
            "custo_venda": venda["totais"]["custo_total"], "bdi_venda": venda["totais"]["valor_bdi"],
            "linhas": [{"venda_id": l.venda_id, "meta_id": l.meta_id, "tipo": l.tipo, "numero": l.numero,
                        "nivel": nivel[l.venda_id or l.meta_id], "descricao": l.descricao, "venda": _texto(l.venda),
                        "meta": _texto(l.meta), "margem": _texto(l.margem), "margem_pct": texto(l.margem_pct),
                        "situacao": l.situacao} for l in m.linhas]}


from hnobra.dados import precos  # noqa: E402  (no fim: precos também usa este módulo)
