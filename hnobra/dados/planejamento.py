"""Planejamento da obra: cronograma gerado do orçamento meta, caminho crítico, calendário, linha de base e
físico-financeiro.

  calendario / feriado   início da obra, jornada por dia da semana, período chuvoso; dias parados cadastrados e
                         feriados pré-carregados em que a obra decide trabalhar (`trabalha` = 1)
  tarefa                 árvore de tarefas, marcos e tarefas-resumo (uma por etapa)
  tarefa_item            itens do orçamento meta ligados à tarefa, com a fração do item que cabe a ela
  dependencia            predecessora, sucessora, tipo (TI, II, TT, IT) e defasagem em dias úteis
  linha_base             cópia das datas e dos valores do plano aprovado

Datas cedo e tarde, folgas e valores nunca são gravados: são calculados ao ler, como a numeração da EAP. Por isso
mudar quantidade ou preço no orçamento refaz o cronograma financeiro sem nenhum passo a mais.
As contas ficam em `hnobra.nucleo` (cpm, calendario, fisico).
"""

import json
import re
import sqlite3
from datetime import date, timedelta
from decimal import Decimal

from hnobra.dados import bases, configuracao, obras, precos
from hnobra.dados.banco import agora
from hnobra.dados.obras import Invalido, NaoEncontrado, _atualizar, _excluir, _inserir, _linha, _linhas, _texto
from hnobra.nucleo import acompanhamento as regra_acompanhamento, cpm, equipe as regra_equipe, fisico, sequencia as regra_sequencia
from hnobra.nucleo.calendario import (CAPITAIS, CHUVA_MESES_PADRAO, JORNADA_PADRAO, Calendario, LinhaDoTempo, feriados,
                                      periodo_chuvoso)
from hnobra.nucleo.dinheiro import Modo, arredondar

TIPOS_TAREFA = ("tarefa", "marco", "resumo")
AGRUPAMENTOS = ("item", "etapa")
SEQUENCIAS = ("construtiva", "serie", "nenhuma", "modelo")
CHUVA_FATOR_PADRAO = "0.7"
_ANOS_DE_FERIADO = 12
_EXTERNAS = ("cobertura", "telhado", "telhamento", "fachada", "terraplenagem", "terraplanagem", "pavimenta",
             "escava", "aterro", "movimento de terra", "drenagem")
_ENCARGOS = ("EPI", "FERRAMENTAS", "ALIMENTACAO", "SEGURO", "EXAMES", "TRANSPORTE", "CURSO")
_AJUDANTES = ("SERVENTE", "AJUDANTE", "AUXILIAR")
_CAMPOS_TAREFA = ("pai_id", "ordem", "tipo", "nome", "duracao", "equipe", "horas", "memoria", "externa", "curva",
                  "nao_antes", "limite", "local_id")
_PREDECESSORA = re.compile(r"^(\d+(?:\.\d+)*)\s*(TI|II|TT|IT)?\s*([+-]\s*\d+)?\s*(c)?$", re.IGNORECASE)


# ---------------------------------------------------------------- utilidades

def _data(valor, campo: str) -> date:
    try:
        return date.fromisoformat(str(valor))
    except ValueError as erro:
        raise Invalido(f"{campo}: informe a data como aaaa-mm-dd") from erro


def _inteiro(valor, campo: str, minimo: int) -> int:
    try:
        n = int(str(valor).strip())
    except ValueError as erro:
        raise Invalido(f"{campo}: “{valor}” não é um número inteiro") from erro
    if n < minimo:
        raise Invalido(f"{campo}: o mínimo é {minimo}")
    return n


def _br(d: date) -> str:
    return f"{d:%d/%m/%Y}"


def _num(valor: Decimal, casas: int = 2) -> str:
    """Número no formato brasileiro, para as memórias de cálculo."""
    texto = f"{arredondar(valor, casas, Modo.ARREDONDAR):,.{casas}f}".replace(",", "#").replace(".", ",").replace("#", ".")
    return texto


def _num_curto(valor: Decimal) -> str:
    texto = format(valor.normalize(), "f")
    inteiro, _, fracao = texto.partition(".")
    inteiro = f"{int(inteiro):,}".replace(",", ".")
    return f"{inteiro},{fracao}" if fracao else inteiro


# ---------------------------------------------------------------- calendário

def _config(con: sqlite3.Connection, obra_id: str) -> dict | None:
    linhas = _linhas(con, "SELECT * FROM calendario WHERE obra_id=? AND excluido_em IS NULL", obra_id)
    if not linhas:
        return None
    c = linhas[0]
    return {"id": c["id"], "inicio": c["inicio"], "jornada": json.loads(c["jornada"]),
            "chuva_meses": json.loads(c["chuva_meses"]), "chuva_fator": c["chuva_fator"],
            "produtividade": c.get("produtividade") or "1", "status_em": c.get("status_em")}


def calendario_padrao(con: sqlite3.Connection) -> dict:
    """Jornada e chuva das obras novas: o que o usuário gravou em Configurações ou o padrão do programa."""
    gravado = configuracao.ler(con, "calendario_padrao") or {}
    return {"jornada": gravado.get("jornada") or [_texto(h) for h in JORNADA_PADRAO],
            "chuva_meses": gravado.get("chuva_meses", list(CHUVA_MESES_PADRAO)),
            "chuva_fator": gravado.get("chuva_fator") or CHUVA_FATOR_PADRAO}


def salvar_calendario_padrao(con: sqlite3.Connection, dados: dict) -> dict:
    atual = calendario_padrao(con)
    novo = {k: dados.get(k, atual[k]) for k in atual}
    novo["jornada"] = [_texto(Decimal(str(h))) for h in novo["jornada"]]
    novo["chuva_fator"] = _texto(Decimal(str(novo["chuva_fator"])))
    try:   # mesmas regras do calendário da obra
        Calendario(tuple(Decimal(h) for h in novo["jornada"]), frozenset(), frozenset(int(m) for m in novo["chuva_meses"]),
                   Decimal(novo["chuva_fator"]))
    except (ValueError, ArithmeticError) as erro:
        raise Invalido(f"calendário padrão: {erro}") from erro
    novo["chuva_meses"] = sorted(int(m) for m in novo["chuva_meses"])
    configuracao.gravar(con, "calendario_padrao", novo)
    return novo


def _config_padrao(con: sqlite3.Connection, obra: dict) -> dict:
    """Calendário de obra nova: jornada e fator de chuva das Configurações; meses chuvosos da região da obra."""
    meses, _ = periodo_chuvoso(obra["uf"], obra["municipio"] or "")
    return {"id": None, "inicio": None, "produtividade": "1"} | calendario_padrao(con) | {"chuva_meses": list(meses)}


def calendario_da_cidade(uf: str, municipio: str) -> dict:
    """O que a cidade traz para o calendário: feriados do ano corrente e do seguinte e o período chuvoso."""
    meses, texto = periodo_chuvoso(uf, municipio)
    ano = date.today().year
    lista = [{"data": d.isoformat(), "nome": nome, "ambito": ambito}
             for a in (ano, ano + 1) for d, nome, ambito in feriados(a, uf, municipio) if ambito != "nacional"]
    uf = (uf or "").strip().upper()
    return {"uf": uf, "municipio": municipio, "chuva_meses": list(meses), "chuva_texto": texto, "feriados": lista,
            "cidades": [CAPITAIS[uf]] if uf in CAPITAIS else []}


def _feriados_da_obra(con: sqlite3.Connection, obra_id: str) -> list[dict]:
    return _linhas(con, "SELECT id, data, nome, trabalha FROM feriado WHERE obra_id=? AND excluido_em IS NULL ORDER BY data",
                   obra_id)


def _calendario(obra: dict, cfg: dict, proprios: list[dict], ano: int) -> Calendario:
    parados = {d for a in range(ano, ano + _ANOS_DE_FERIADO) for d, _, _ in feriados(a, obra["uf"], obra["municipio"] or "")}
    parados |= {date.fromisoformat(f["data"]) for f in proprios if not f["trabalha"]}
    parados -= {date.fromisoformat(f["data"]) for f in proprios if f["trabalha"]}
    try:
        return Calendario(tuple(Decimal(h) for h in cfg["jornada"]), frozenset(parados), frozenset(cfg["chuva_meses"]),
                          Decimal(cfg["chuva_fator"]))
    except (ValueError, ArithmeticError) as erro:
        raise Invalido(str(erro)) from erro


def _lista_feriados(obra: dict, proprios: list[dict], de: date, ate: date) -> list[dict]:
    """Feriados do período do plano: os pré-carregados (com a marca de quando a obra trabalha) e os cadastrados."""
    trabalha = {f["data"]: f for f in proprios if f["trabalha"]}
    lista = []
    for ano in range(de.year, ate.year + 1):
        for d, nome, ambito in feriados(ano, obra["uf"], obra["municipio"] or ""):
            marca = trabalha.get(d.isoformat())
            lista.append({"id": marca["id"] if marca else None, "data": d.isoformat(), "nome": nome, "ambito": ambito,
                          "trabalha": bool(marca)})
    lista += [{"id": f["id"], "data": f["data"], "nome": f["nome"], "ambito": "obra", "trabalha": False}
              for f in proprios if not f["trabalha"]]
    return sorted(lista, key=lambda f: f["data"])


def salvar_calendario(con: sqlite3.Connection, obra_id: str, dados: dict) -> dict:
    obra = obras.obter_obra(con, obra_id)
    cfg = _config(con, obra_id) or _config_padrao(con, obra)
    if "inicio" in dados:
        cfg["inicio"] = _data(dados["inicio"], "início da obra").isoformat()
    if not cfg["inicio"]:
        raise Invalido("informe a data de início da obra")
    if "jornada" in dados:
        if not isinstance(dados["jornada"], list) or len(dados["jornada"]) != 7:
            raise Invalido("jornada: informe as horas de segunda a domingo")
        cfg["jornada"] = [_texto(obras._decimal(h, "jornada")) for h in dados["jornada"]]
    if "chuva_meses" in dados:
        meses = sorted({_inteiro(m, "mês chuvoso", 1) for m in dados["chuva_meses"]})
        if any(m > 12 for m in meses):
            raise Invalido("mês chuvoso: de 1 a 12")
        cfg["chuva_meses"] = meses
    if "chuva_fator" in dados:
        cfg["chuva_fator"] = _texto(obras._decimal(dados["chuva_fator"], "fator de chuva"))
    if "produtividade" in dados:
        fator = obras._decimal(dados["produtividade"], "produtividade da equipe")
        if not Decimal("0.5") <= fator <= Decimal("3"):
            raise Invalido("produtividade da equipe: de 0,5 (rende a metade da base) a 3 (rende o triplo)")
        cfg["produtividade"] = format(fator.normalize(), "f")
    _calendario(obra, cfg, [], date.fromisoformat(cfg["inicio"]).year)  # valida
    with con:
        _gravar_config(con, obra_id, cfg)
    return plano(con, obra_id)


def _gravar_config(con: sqlite3.Connection, obra_id: str, cfg: dict) -> None:
    campos = dict(inicio=cfg["inicio"], jornada=json.dumps(cfg["jornada"]), chuva_meses=json.dumps(cfg["chuva_meses"]),
                  chuva_fator=cfg["chuva_fator"], produtividade=cfg.get("produtividade") or "1",
                  status_em=cfg.get("status_em"))
    atual = _config(con, obra_id)
    if atual:
        _atualizar(con, "calendario", atual["id"], **campos)
    else:
        _inserir(con, "calendario", obra_id=obra_id, **campos)


def criar_feriado(con: sqlite3.Connection, obra_id: str, dados: dict) -> dict:
    obra = obras.obter_obra(con, obra_id)
    dia = _data(dados.get("data"), "data")
    trabalha = bool(dados.get("trabalha"))
    oficiais = {d: nome for d, nome, _ in feriados(dia.year, obra["uf"], obra["municipio"] or "")}
    if trabalha and dia not in oficiais:
        raise Invalido(f"{_br(dia)} não é feriado pré-carregado; só dá para marcar “trabalha” em feriado")
    nome = oficiais[dia] if trabalha else str(dados.get("nome") or "").strip()
    if not nome:
        raise Invalido("dê um nome ao dia parado (ex.: Carnaval, Corpus Christi, recesso)")
    if any(f["data"] == dia.isoformat() for f in _feriados_da_obra(con, obra_id)) or (not trabalha and dia in oficiais):
        raise Invalido(f"{_br(dia)} já está no calendário")
    with con:
        _inserir(con, "feriado", obra_id=obra_id, data=dia.isoformat(), nome=nome, trabalha=int(trabalha))
    return plano(con, obra_id)


def excluir_feriado(con: sqlite3.Connection, feriado_id: str) -> dict:
    f = _linha(con, "SELECT obra_id FROM feriado WHERE id=? AND excluido_em IS NULL", feriado_id)
    with con:
        _excluir(con, "feriado", "id=?", feriado_id)
    return plano(con, f["obra_id"])


# ---------------------------------------------------------------- leitura do banco

def _tarefas(con: sqlite3.Connection, obra_id: str) -> list[dict]:
    return _linhas(con, f"SELECT id, {', '.join(_CAMPOS_TAREFA)} FROM tarefa WHERE obra_id=? AND excluido_em IS NULL "
                        "ORDER BY ordem, criado_em", obra_id)


def _dependencias(con: sqlite3.Connection, obra_id: str) -> list[dict]:
    linhas = _linhas(con, """SELECT id, predecessora_id AS de, sucessora_id AS para, tipo, defasagem, corridos FROM dependencia
                             WHERE obra_id=? AND excluido_em IS NULL ORDER BY criado_em, rowid""", obra_id)
    return [d | {"corridos": bool(d["corridos"])} for d in linhas]


def _vinculos(con: sqlite3.Connection, obra_id: str) -> list[dict]:
    return _linhas(con, """SELECT id, tarefa_id, item_eap_id, fracao FROM tarefa_item
                           WHERE obra_id=? AND excluido_em IS NULL ORDER BY rowid""", obra_id)


def _tarefa(con: sqlite3.Connection, tarefa_id: str) -> dict:
    try:
        return _linha(con, f"SELECT id, obra_id, {', '.join(_CAMPOS_TAREFA)} FROM tarefa WHERE id=? AND excluido_em IS NULL",
                      tarefa_id)
    except NaoEncontrado:
        raise NaoEncontrado("tarefa não encontrada") from None


def _em_arvore(tarefas: list[dict]) -> list[dict]:
    """Tarefas na ordem de exibição, com `numero` e `nivel`; quem perdeu o pai sobe para a raiz."""
    ids = {t["id"] for t in tarefas}
    filhos: dict[str | None, list[dict]] = {}
    for t in tarefas:
        filhos.setdefault(t["pai_id"] if t["pai_id"] in ids else None, []).append(t)
    saida: list[dict] = []

    def descer(pai: str | None, prefixo: str, nivel: int) -> None:
        for n, t in enumerate(filhos.get(pai, []), start=1):
            numero = f"{prefixo}{n}"
            saida.append(t | {"numero": numero, "nivel": nivel})
            descer(t["id"], numero + ".", nivel + 1)

    descer(None, "", 1)
    return saida


# ---------------------------------------------------------------- valores do orçamento

class _Valores:
    """Custo meta e preço de venda de cada item do meta, e o que cabe a cada tarefa pelos vínculos."""

    def __init__(self, con: sqlite3.Connection, obra: dict, vinculos: list[dict], tarefas_vivas: set[str]):
        ids = {o["tipo"]: o["id"] for o in obra["orcamentos"]}
        self.meta = obras.montar(con, ids["meta"]) if "meta" in ids else None
        self.venda = obras.montar(con, ids["venda"]) if "venda" in ids else None
        zero = Decimal("0.00")
        self.itens: dict[str, dict] = {}
        self.partes: dict[str, dict[str, tuple[Decimal, Decimal]]] = {}  # tarefa -> item -> (meta, venda)
        self.sem_tarefa = {"meta": zero, "venda": zero, "itens": 0}
        self.total = {"meta": Decimal(self.meta["totais"]["custo_total"]) if self.meta else zero,
                      "venda": Decimal(self.venda["totais"]["preco_total"]) if self.venda else zero}
        if not self.meta:
            return
        venda = {l["id"]: Decimal(l["preco_total"]) for l in self.venda["linhas"] if l["tipo"] == "item"}
        etapa: dict[str, dict] = {}
        for l in self.meta["linhas"]:
            etapa[l["id"]] = etapa[l["pai"]] if l["pai"] else l
            if l["tipo"] == "item":
                self.itens[l["id"]] = {"id": l["id"], "numero": l["numero"], "descricao": l["descricao"],
                                       "meta": Decimal(l["custo_total"]), "venda": venda.pop(l["venda_id"], zero),
                                       "etapa": etapa[l["id"]]}
        por_item: dict[str, list[tuple[str, Decimal]]] = {}
        for v in vinculos:
            if v["item_eap_id"] in self.itens and v["tarefa_id"] in tarefas_vivas:
                por_item.setdefault(v["item_eap_id"], []).append((v["tarefa_id"], Decimal(v["fracao"])))
        for item_id, item in self.itens.items():
            ligados = por_item.get(item_id, [])
            fracoes = [f for _, f in ligados]
            resto = Decimal(1) - sum(fracoes, Decimal(0))
            # fração que sobra de 1 fica sem tarefa; diferença de dízima (1/3 + 1/3 + 1/3) não conta
            sobra = resto > Decimal("0.000001")
            pesos = fracoes + ([resto] if sobra else [])
            metas, vendas = fisico.distribuir(item["meta"], pesos), fisico.distribuir(item["venda"], pesos)
            for (tarefa_id, _), m, v in zip(ligados, metas, vendas):
                self.partes.setdefault(tarefa_id, {})[item_id] = (m, v)
            item["fracao_livre"] = resto if sobra else Decimal(0)
            if sobra:
                self.sem_tarefa["meta"] += metas[-1]
                self.sem_tarefa["venda"] += vendas[-1]
                self.sem_tarefa["itens"] += 1
        # itens da venda que não têm correspondente no meta não entram em tarefa nenhuma
        for valor in venda.values():
            self.sem_tarefa["venda"] += valor
            self.sem_tarefa["itens"] += 1

    def da_tarefa(self, tarefa_id: str) -> tuple[Decimal, Decimal]:
        partes = self.partes.get(tarefa_id, {}).values()
        return sum((m for m, _ in partes), Decimal("0.00")), sum((v for _, v in partes), Decimal("0.00"))


# ---------------------------------------------------------------- avanço lançado

def avancos_ate(con: sqlite3.Connection, obra_id: str, corte: date) -> dict[str, dict]:
    """Último avanço de cada tarefa até a data de corte, com o início real (o informado ou a 1ª medição com
    avanço) e, se concluída, o término real (a medição que chegou a 100%)."""
    por_tarefa: dict[str, dict] = {}
    for a in _linhas(con, "SELECT tarefa_id, data, percentual, inicio_real FROM avanco WHERE obra_id=? AND data<=? "
                          "AND excluido_em IS NULL ORDER BY data", obra_id, corte.isoformat()):
        pct = Decimal(a["percentual"])
        atual = por_tarefa.setdefault(a["tarefa_id"], {"percentual": Decimal(0), "inicio_real": None,
                                                       "termino_real": None, "data": None})
        if a["inicio_real"]:
            atual["inicio_real"] = date.fromisoformat(a["inicio_real"])
        elif pct > 0 and not atual["inicio_real"]:
            atual["inicio_real"] = date.fromisoformat(a["data"])
        if pct >= 100 and atual["percentual"] < 100:
            atual["termino_real"] = date.fromisoformat(a["data"])
        atual["percentual"], atual["data"] = pct, a["data"]
    return por_tarefa


# ---------------------------------------------------------------- cálculo do plano

class _Plano:
    """Tudo o que o plano e o físico-financeiro precisam: tarefas em árvore, caminho crítico, datas e valores."""

    def __init__(self, con: sqlite3.Connection, obra_id: str, corte: date | None = None):
        """`corte`: data de status — o plano parte do avanço lançado até ela (tarefa concluída fica nas datas
        reais, em andamento faz só o que falta a partir do corte, não iniciada não começa antes do corte). Sem
        `corte`, vale a data da última reprogramação, se houver."""
        self.obra = obras.obter_obra(con, obra_id)
        self.cfg = _config(con, obra_id) or _config_padrao(con, self.obra)
        status = self.cfg.get("status_em")
        self.corte = corte or (date.fromisoformat(status) if status else None)
        self.avancos = avancos_ate(con, obra_id, self.corte) if self.corte else {}
        self.proprios = _feriados_da_obra(con, obra_id)
        self.tarefas = _em_arvore(_tarefas(con, obra_id))
        self.por_id = {t["id"]: t for t in self.tarefas}
        self.deps = [d for d in _dependencias(con, obra_id) if d["de"] in self.por_id and d["para"] in self.por_id]
        self.vinculos = _vinculos(con, obra_id)
        self.valores = _Valores(con, self.obra, self.vinculos, set(self.por_id))
        self.folhas = [t for t in self.tarefas if t["tipo"] != "resumo"]
        self.linha: LinhaDoTempo | None = None
        self.cpm: cpm.Resultado | None = None
        if self.cfg["inicio"]:
            inicio = date.fromisoformat(self.cfg["inicio"])
            self.linha = LinhaDoTempo(_calendario(self.obra, self.cfg, self.proprios, inicio.year), inicio)
            self._calcular()

    def _entrada(self, t: dict) -> cpm.Tarefa:
        linha = self.linha
        duracao = 0 if t["tipo"] == "marco" else t["duracao"]
        nao_antes = linha.indice(date.fromisoformat(t["nao_antes"])) if t["nao_antes"] else None
        limite = linha.indice(date.fromisoformat(t["limite"]) + timedelta(days=1)) if t["limite"] else None
        if self.corte:
            a = self.avancos.get(t["id"])
            pct = a["percentual"] if a else Decimal(0)
            if pct >= 100:    # concluída: um dia no término real (as datas reais aparecem na tela)
                duracao, nao_antes = (0 if t["tipo"] == "marco" else 1), linha.indice(a["termino_real"])
            elif pct > 0:     # em andamento: o que falta, a partir do corte
                duracao, nao_antes = regra_acompanhamento.restante(t["duracao"], pct), linha.indice(self.corte)
            else:             # não iniciada: não começa antes do corte
                nao_antes = max(nao_antes or 0, linha.indice(self.corte))
        return cpm.Tarefa(t["id"], duracao, nao_antes, limite)

    def _calcular(self) -> None:
        linha = self.linha
        externas = {t["id"]: bool(t["externa"]) and not (self.avancos.get(t["id"], {}).get("percentual", 0) >= 100)
                    for t in self.folhas}
        entrada = [self._entrada(t) for t in self.folhas]
        iniciadas = {i for i, a in self.avancos.items() if a["percentual"] > 0}
        try:
            self.cpm = cpm.calcular(entrada, [cpm.Dependencia(d["de"], d["para"], d["tipo"], d["defasagem"], d["corridos"])
                                             for d in self.deps if d["para"] not in iniciadas],
                                    lambda t, inicio: linha.fim(inicio, t.duracao, externas[t.id]), linha.corridos)
        except cpm.Ciclo as erro:
            def curto(t: dict) -> str:
                nome = t["nome"] if len(t["nome"]) <= 32 else t["nome"][:30].rstrip() + "…"
                return f"{t['numero']} {nome}"
            nomes = [curto(self.por_id[i]) for i in erro.tarefas]
            raise Invalido("dependência circular: " + " → ".join(nomes + nomes[:1])
                           + ". Uma tarefa não pode depender, mesmo indiretamente, dela mesma.") from erro

    def distribuicao(self, t: dict) -> tuple[list[date], list[Decimal]]:
        """Dias de trabalho de uma tarefa folha e o peso de cada um (rendimento do dia × curva da tarefa)."""
        d = self.cpm.tarefas[t["id"]]
        if d.termino_cedo > d.inicio_cedo:
            dias = self.linha.rendimentos(d.inicio_cedo, d.termino_cedo, bool(t["externa"]))
            return [dia for dia, _ in dias], fisico.pesos([r for _, r in dias], t["curva"])
        return [self.datas(t)["inicio"]], [Decimal(1)]

    def datas(self, t: dict) -> dict:
        """Datas de calendário de uma tarefa folha."""
        d, linha = self.cpm.tarefas[t["id"]], self.linha
        if d.termino_cedo > d.inicio_cedo:
            inicio, termino = linha.data(d.inicio_cedo), linha.data(d.termino_cedo - 1)
        else:  # marco: fecha o dia em que a predecessora termina
            no_fim = d.inicio_cedo > 0 and not (t["nao_antes"] and d.restricao_domina) and any(
                x["para"] == t["id"] for x in self.deps)
            inicio = termino = linha.data(d.inicio_cedo - 1 if no_fim else d.inicio_cedo)
        a = self.avancos.get(t["id"])
        if a and a["percentual"] > 0:   # datas reais: começou no início real; concluída termina no término real
            inicio = min(a["inicio_real"], termino)
            if a["percentual"] >= 100:
                termino = max(a["termino_real"], inicio)
        tarde_fim = linha.data(max(d.termino_tarde - 1, 0)) if d.termino_tarde > d.inicio_tarde else None
        inicio_tarde = linha.data(max(d.inicio_tarde, 0))
        return {"inicio": inicio, "termino": termino, "inicio_tarde": inicio_tarde,
                "termino_tarde": tarde_fim or inicio_tarde}


def _predecessoras(p: _Plano, tarefa_id: str) -> str:
    partes = []
    for d in p.deps:
        if d["para"] == tarefa_id:
            sufixo = "" if d["tipo"] == "TI" and not d["defasagem"] else d["tipo"]
            if d["defasagem"]:
                sufixo = (sufixo or "TI") + f"{d['defasagem']:+d}" + ("c" if d["corridos"] else "")
            partes.append(p.por_id[d["de"]]["numero"] + sufixo)
    return "; ".join(partes)


def _produtividade(cfg: dict) -> Decimal:
    return Decimal(cfg.get("produtividade") or "1")


def _duracao(horas: Decimal, equipe: int, horas_dia: Decimal, produtividade: Decimal) -> int:
    """Duração pela mão de obra com a produtividade da equipe HN: horas da base ÷ produtividade."""
    return fisico.duracao_por_mao_de_obra(horas / produtividade, equipe, horas_dia)


def _memoria(t: dict, horas_dia: Decimal, produtividade: Decimal = Decimal(1)) -> str:
    if not t["memoria"]:
        return ""
    if not t["horas"] or Decimal(t["horas"]) == 0:
        return t["memoria"]
    horas = Decimal(t["horas"])
    texto = t["memoria"]
    if produtividade != 1:
        horas = horas / produtividade
        texto += f" ÷ {_num_curto(produtividade)} (produtividade da equipe HN) = {_num(horas)} h"
    conta = horas / (t["equipe"] * horas_dia)
    calculada = fisico.duracao_por_mao_de_obra(horas, t["equipe"], horas_dia)
    texto = (f"{texto} ÷ ({t['equipe']} × {_num_curto(horas_dia)} h por dia) = {_num(conta)} → "
             f"{calculada} dia{'s' if calculada > 1 else ''}")
    if calculada != t["duracao"]:
        texto += f". Duração digitada: {t['duracao']} dia{'s' if t['duracao'] != 1 else ''}"
    return texto


def plano(con: sqlite3.Connection, obra_id: str, base_id: str | None = None, corte: date | None = None) -> dict:
    """Cronograma calculado, pronto para a tela: tarefas com datas, folgas e valores, dependências, avisos e o
    `estado` bruto (usado pelo desfazer)."""
    p = _Plano(con, obra_id, corte)
    v = p.valores
    base = _copia_da_base(con, obra_id, base_id) if base_id else None
    saida, calculadas = [], {}
    horas_dia = Decimal(max(Decimal(h) for h in p.cfg["jornada"]))
    filhos: dict[str, list[str]] = {}
    for t in p.tarefas:
        if t["pai_id"] in p.por_id:
            filhos.setdefault(t["pai_id"], []).append(t["id"])
    itens_de: dict[str, list[dict]] = {}
    for x in p.vinculos:
        if x["item_eap_id"] in v.itens and x["tarefa_id"] in p.por_id:
            item = v.itens[x["item_eap_id"]]
            itens_de.setdefault(x["tarefa_id"], []).append({"id": item["id"], "numero": item["numero"],
                                                            "descricao": item["descricao"], "fracao": x["fracao"]})

    for t in reversed(p.tarefas):  # de baixo para cima: o resumo enxerga os filhos já calculados
        c = {"id": t["id"], "pai_id": t["pai_id"] if t["pai_id"] in p.por_id else None, "numero": t["numero"],
             "nivel": t["nivel"], "tipo": t["tipo"], "nome": t["nome"], "duracao": t["duracao"], "equipe": t["equipe"],
             "externa": bool(t["externa"]), "curva": t["curva"], "nao_antes": t["nao_antes"], "limite": t["limite"],
             "local_id": t["local_id"], "memoria": _memoria(t, horas_dia, _produtividade(p.cfg)), "calculavel": bool(t["horas"]) and Decimal(t["horas"]) > 0,
             "predecessoras": _predecessoras(p, t["id"]), "itens": itens_de.get(t["id"], []),
             "inicio": None, "termino": None, "inicio_tarde": None, "termino_tarde": None, "folga_total": None,
             "folga_livre": None, "critica": False, "restricao_domina": False}
        if t["tipo"] == "resumo":
            abaixo = [calculadas[f] for f in filhos.get(t["id"], [])]
            meta = sum((Decimal(f["custo_meta"]) for f in abaixo), Decimal("0.00"))
            venda = sum((Decimal(f["valor_venda"]) for f in abaixo), Decimal("0.00"))
            datados = [f for f in abaixo if f["inicio"]]
            c |= {"predecessoras": "", "memoria": "", "itens": []}
            if datados and p.linha:
                inicio, termino = min(f["inicio"] for f in datados), max(f["termino"] for f in datados)
                c |= {"inicio": inicio, "termino": termino,
                      "duracao": p.linha.indice(date.fromisoformat(termino)) - p.linha.indice(date.fromisoformat(inicio)) + 1,
                      "critica": any(f["critica"] for f in datados),
                      "folga_total": min(f["folga_total"] for f in datados)}
            else:
                c["duracao"] = 0
        else:
            meta, venda = v.da_tarefa(t["id"])
            if p.cpm:
                d = p.cpm.tarefas[t["id"]]
                c |= {k: x.isoformat() for k, x in p.datas(t).items()}
                c |= {"folga_total": d.folga_total, "folga_livre": d.folga_livre, "critica": d.critica,
                      "restricao_domina": d.restricao_domina}
        c |= {"custo_meta": _texto(meta), "valor_venda": _texto(venda)}
        if base and c["termino"] and t["id"] in base["tarefas"]:
            b = base["tarefas"][t["id"]]
            c |= {"base_inicio": b["inicio"], "base_termino": b["termino"],
                  "desvio_dias": p.linha.indice(date.fromisoformat(c["termino"])) - p.linha.indice(date.fromisoformat(b["termino"]))}
        calculadas[t["id"]] = c
        saida.append(c)
    saida.reverse()

    folhas = [c for c in saida if c["tipo"] != "resumo" and c["inicio"]]
    prazo = None
    if folhas:
        inicio = date.fromisoformat(min(c["inicio"] for c in folhas))
        termino = date.fromisoformat(max(c["termino"] for c in folhas))
        prazo = {"inicio": inicio.isoformat(), "termino": termino.isoformat(), "dias_uteis": p.cpm.prazo,
                 "dias_corridos": (termino - inicio).days + 1}
    chuva_cidade = periodo_chuvoso(p.obra["uf"], p.obra["municipio"] or "")
    resposta = {
        "obra_id": obra_id, "tem_meta": v.meta is not None, "inicio": p.cfg["inicio"], "status_em": p.cfg.get("status_em"),
        "calendario": {"jornada": p.cfg["jornada"], "chuva_meses": p.cfg["chuva_meses"], "chuva_fator": p.cfg["chuva_fator"],
                       "produtividade": p.cfg.get("produtividade") or "1",
                       "chuva_sugerida": {"meses": list(chuva_cidade[0]), "texto": chuva_cidade[1]},
                       "feriados": _lista_feriados(p.obra, p.proprios, date.fromisoformat(prazo["inicio"]),
                                                   date.fromisoformat(prazo["termino"])) if prazo else []},
        "tarefas": saida,
        "dependencias": [d | {"de_numero": p.por_id[d["de"]]["numero"], "para_numero": p.por_id[d["para"]]["numero"]}
                         for d in p.deps],
        "prazo": prazo,
        "criticas": sum(1 for c in folhas if c["critica"]),
        "totais": {"venda": _texto(v.total["venda"]), "meta": _texto(v.total["meta"])},
        "nao_programado": {"venda": _texto(v.sem_tarefa["venda"]), "meta": _texto(v.sem_tarefa["meta"]),
                           "itens": v.sem_tarefa["itens"]},
        "itens_livres": [{"id": i["id"], "numero": i["numero"], "descricao": i["descricao"], "fracao": _texto(i["fracao_livre"])}
                         for i in v.itens.values() if i["fracao_livre"] > 0] if saida else [],
        "avisos": _avisos(p, saida, v) if saida else [],
        "linhas_base": _listar_bases(con, obra_id),
        "estado": {"calendario": {k: p.cfg.get(k) or "1" if k == "produtividade" else p.cfg[k]
                                          for k in ("inicio", "jornada", "chuva_meses", "chuva_fator", "produtividade")},
                   "tarefas": [{k: t[k] for k in ("id", *_CAMPOS_TAREFA)} for t in p.tarefas],
                   "dependencias": [{k: d[k] for k in ("id", "de", "para", "tipo", "defasagem", "corridos")} for d in p.deps],
                   "vinculos": [x for x in p.vinculos if x["tarefa_id"] in p.por_id]},
    }
    if not saida:
        resposta["nao_programado"] = {"venda": "0.00", "meta": "0.00", "itens": 0}
    if base and prazo:
        resposta["base"] = {"id": base_id, "nome": base["nome"], "inicio": base["inicio"], "termino": base["termino"],
                            "desvio_dias": p.linha.indice(date.fromisoformat(prazo["termino"]))
                            - p.linha.indice(date.fromisoformat(base["termino"]))}
    return resposta


def _avisos(p: _Plano, tarefas: list[dict], v: _Valores) -> list[dict]:
    avisos = []
    for c in tarefas:
        if c["tipo"] == "resumo" or not c["inicio"]:
            continue
        if c["limite"] and c["termino"] > c["limite"]:
            dias = -c["folga_total"] if c["folga_total"] < 0 else 1
            avisos.append({"tipo": "limite", "tarefa_id": c["id"],
                           "texto": f"“{c['nome']}” termina em {_br(date.fromisoformat(c['termino']))}, depois da data limite "
                                    f"({_br(date.fromisoformat(c['limite']))}): faltam {dias} dia{'s' if dias > 1 else ''} "
                                    "útil(eis) para caber. Reduza durações no caminho crítico ou reveja a data."})
        elif c["nao_antes"] and c["restricao_domina"]:
            avisos.append({"tipo": "nao_antes", "tarefa_id": c["id"],
                           "texto": f"“{c['nome']}” começa em {_br(date.fromisoformat(c['inicio']))} por causa da restrição "
                                    "“não iniciar antes de”, e não pelas dependências. Confira se a data ainda vale."})
    if v.sem_tarefa["itens"]:
        n = v.sem_tarefa["itens"]
        avisos.append({"tipo": "sem_tarefa", "tarefa_id": None,
                       "texto": f"{n} ite{'ns' if n > 1 else 'm'} do orçamento sem tarefa (venda R$ {_num(v.sem_tarefa['venda'])}, "
                                f"meta R$ {_num(v.sem_tarefa['meta'])}): fica{'m' if n > 1 else ''} fora do físico-financeiro "
                                "até ser ligado a uma tarefa."})
    return avisos


# ---------------------------------------------------------------- geração a partir do orçamento meta

def _mao_de_obra(arvore: precos.Arvore, coeficientes: dict[int, Decimal]) -> tuple[str, Decimal] | None:
    """(profissional, horas por unidade) da mão de obra que comanda: o oficial com mais horas; sem oficial, o
    ajudante com mais horas. Encargos complementares (EPI, alimentação…) não são gente."""
    oficiais, ajudantes = [], []
    for insumo, coef in coeficientes.items():
        dado = arvore.insumo(insumo)
        if not dado or dado["classe"] != "mao_obra" or str(dado["unidade"]).strip().upper() != "H":
            continue
        nome = dado["descricao"].upper()
        if "ENCARGOS COMPLEMENTARES" in nome or nome.startswith(_ENCARGOS):
            continue
        (ajudantes if nome.startswith(_AJUDANTES) else oficiais).append((coef, dado["descricao"]))
    escolhidos = oficiais or ajudantes
    if not escolhidos:
        return None
    coef, nome = max(escolhidos)
    return nome, coef


def _coeficientes(con: sqlite3.Connection, arvore: precos.Arvore, o: dict) -> dict[int, Decimal]:
    """Insumos da composição (oficial ou HN) abertos até o fim, com o coeficiente por unidade do serviço."""
    coeficientes: dict[int, Decimal] = {}

    def acumular(parcela: dict[int, Decimal], vezes: Decimal) -> None:
        for insumo, coef in parcela.items():
            coeficientes[insumo] = coeficientes.get(insumo, Decimal(0)) + coef * vezes

    if o["tipo"] == "COMPOSICAO":
        acumular(arvore.explosao(o["codigo"]), Decimal(1))
    elif o["tipo"] == "HN":
        for i in precos._itens_hn(con, o.get("composicao_hn_id") or ""):
            if i["tipo"] == "INSUMO":
                acumular({i["codigo"]: Decimal(1)}, Decimal(i["coeficiente"]))
            elif i["tipo"] == "COMPOSICAO":
                acumular(arvore.explosao(i["codigo"]), Decimal(i["coeficiente"]))
    return coeficientes


def _horas_do_item(con: sqlite3.Connection, con_bases: sqlite3.Connection, arvores: precos._Arvores, l: dict,
                   quantidade: Decimal) -> tuple[Decimal, str]:
    """Horas de trabalho do item (Σ c_MO × Q, ou quantidade ÷ produção da equipe no SICRO) e de onde vieram."""
    o = l["origem"]
    arvore = arvores.de(o["uf"], o["regime"], o["mes"])
    if o["tipo"] == "COMPOSICAO" and o["base"] == "SICRO" and arvore.ref:
        estrutura = bases.sicro_estrutura(con_bases, arvore.ref[1], o["codigo"])
        if estrutura and estrutura.producao > 0:
            horas = quantidade / estrutura.producao
            return horas, (f"produção da equipe {_num_curto(estrutura.producao)} {l['unidade']}/h: "
                           f"{_num_curto(quantidade)} ÷ {_num_curto(estrutura.producao)} = {_num(horas)} h")
    achado = _mao_de_obra(arvore, _coeficientes(con, arvore, o))
    if not achado:
        return Decimal(0), ""
    nome, coef = achado
    horas = coef * quantidade
    return horas, f"{nome}: {_num(horas)} h"


def _externa(obra: dict, nomes: list[str]) -> bool:
    if obra["tipologia"] == "pavimentacao":
        return True
    texto = " ".join(nomes).lower()
    return any(palavra in texto for palavra in _EXTERNAS)


def gerar(con: sqlite3.Connection, con_bases: sqlite3.Connection, obra_id: str, dados: dict) -> dict:
    """Rascunho do cronograma a partir do orçamento meta: tarefas, durações pela mão de obra e sequência."""
    obra = obras.obter_obra(con, obra_id)
    ids = {o["tipo"]: o["id"] for o in obra["orcamentos"]}
    if "meta" not in ids:
        raise Invalido("o cronograma nasce do orçamento meta: crie o orçamento meta antes de gerar o planejamento")
    agrupamento = obras._escolha(dados.get("agrupamento", "etapa"), AGRUPAMENTOS, "agrupamento")
    sequencia = obras._escolha(dados.get("sequencia", "construtiva"), SEQUENCIAS, "sequência")
    equipe = _inteiro(dados.get("equipe", 1), "equipe", 1)
    cfg = _config(con, obra_id) or _config_padrao(con, obra)
    if dados.get("inicio"):
        cfg["inicio"] = _data(dados["inicio"], "início da obra").isoformat()
    if not cfg["inicio"]:
        raise Invalido("informe a data de início da obra")
    if _tarefas(con, obra_id) and not dados.get("substituir"):
        raise Invalido("esta obra já tem cronograma; para gerar de novo, confirme substituir o cronograma atual")
    meta = obras.montar(con, ids["meta"])
    itens = [l for l in meta["linhas"] if l["tipo"] == "item"]
    if not itens:
        raise Invalido("o orçamento meta ainda não tem itens")
    horas_dia = max(Decimal(h) for h in cfg["jornada"])
    fator = obras._fatores(meta)
    arvores = precos._Arvores(con_bases, meta["base"], precos.trocas_do_orcamento(con, meta["id"]))
    por_id = {l["id"]: l for l in meta["linhas"]}
    locais = {l["id"]: l for l in obra["locais"]}
    horas = {l["id"]: _horas_do_item(con, con_bases, arvores, l, Decimal(l["quantidade"]) * fator[l["id"]]) for l in itens}
    filhos: dict[str | None, list[dict]] = {}
    for l in meta["linhas"]:
        filhos.setdefault(l["pai"], []).append(l)
    tem_item: set[str] = set()
    for l in itens:
        pai = l["pai"]
        while pai and pai not in tem_item:
            tem_item.add(pai)
            pai = por_id[pai]["pai"]

    def caminho(l: dict) -> list[str]:
        nomes = [l["descricao"]]
        while l["pai"]:
            l = por_id[l["pai"]]
            nomes.append(l["descricao"])
        return nomes

    ordem_das_folhas: list[str] = []
    etapa_da_folha: dict[str, tuple[list[str], int]] = {}

    def criar(pai_id: str | None, ordem: int, nome: str, partes: list[tuple[dict, Decimal]], nomes: list[str],
              local_id: str | None = None) -> None:
        """Tarefa com os itens (item, fração) dados; a duração vem das horas somadas."""
        total = sum((horas[l["id"]][0] * f for l, f in partes), Decimal(0))
        if len(partes) == 1 and partes[0][1] == 1:
            memoria = horas[partes[0][0]["id"]][1]
        else:
            memoria = f"{_num(total)} h da mão de obra que comanda cada item" if total else ""
        tarefa_id = _inserir(con, "tarefa", obra_id=obra_id, pai_id=pai_id, ordem=ordem, tipo="tarefa", nome=nome,
                             duracao=_duracao(total, equipe, horas_dia, _produtividade(cfg)), equipe=equipe,
                             horas=_texto(total), memoria=memoria or "sem mão de obra na composição: 1 dia (ajuste a duração)",
                             externa=int(_externa(obra, nomes)), curva="linear", local_id=local_id)
        for l, fracao in partes:
            _inserir(con, "tarefa_item", obra_id=obra_id, tarefa_id=tarefa_id, item_eap_id=l["id"], fracao=_texto(fracao))
        ordem_das_folhas.append(tarefa_id)
        etapa_da_folha[tarefa_id] = ([nome] + nomes, _duracao(total, equipe, horas_dia, _produtividade(cfg)))

    def por_local(grupo: list[dict]) -> dict[str | None, list[tuple[dict, Decimal]]]:
        """Itens de uma subetapa repartidos pelos locais em que têm quantidade (None = sem local)."""
        saida: dict[str | None, list[tuple[dict, Decimal]]] = {}
        for l in grupo:
            distribuido = [(q["local_id"], Decimal(q["quantidade"]) * locais[q["local_id"]]["repeticao"])
                           for q in l["quantidades_local"] if q["local_id"] in locais and Decimal(q["quantidade"]) > 0]
            soma = sum((q for _, q in distribuido), Decimal(0))
            if not distribuido or soma <= 0:
                saida.setdefault(None, []).append((l, Decimal(1)))
            else:
                for local_id, q in distribuido:
                    saida.setdefault(local_id, []).append((l, q / soma))
        return saida

    def descer(pai_eap: str | None, pai_tarefa: str | None) -> None:
        ordem = 0
        diretos = [l for l in filhos.get(pai_eap, []) if l["tipo"] == "item"]
        if agrupamento == "etapa" and diretos:
            grupo = por_id[pai_eap]
            repartido = por_local(diretos)
            for local_id in [k for k in locais if k in repartido] + ([None] if None in repartido else []):
                nome = grupo["descricao"] + (f" — {locais[local_id]['nome']}" if local_id else "")
                criar(pai_tarefa, ordem, nome, repartido[local_id], caminho(grupo), local_id)
                ordem += 1
        for l in filhos.get(pai_eap, []):
            if l["tipo"] == "item":
                if agrupamento == "item":
                    criar(pai_tarefa, ordem, l["descricao"], [(l, Decimal(1))], caminho(l))
                    ordem += 1
            elif l["id"] in tem_item:
                netos = filhos.get(l["id"], [])
                so_itens = all(n["tipo"] == "item" for n in netos)
                repartido = por_local([n for n in netos if n["tipo"] == "item"]) if agrupamento == "etapa" else {}
                if agrupamento == "etapa" and so_itens and len(repartido) == 1:
                    descer_em_tarefa(l, pai_tarefa, ordem)
                else:
                    resumo = _inserir(con, "tarefa", obra_id=obra_id, pai_id=pai_tarefa, ordem=ordem, tipo="resumo",
                                      nome=l["descricao"], duracao=0)
                    descer(l["id"], resumo)
                ordem += 1

    def descer_em_tarefa(grupo: dict, pai_tarefa: str | None, ordem: int) -> None:
        """Subetapa só de itens, sem repartição por local: vira uma tarefa única."""
        (local_id, partes), = por_local(filhos[grupo["id"]]).items()
        nome = grupo["descricao"] + (f" — {locais[local_id]['nome']}" if local_id else "")
        criar(pai_tarefa, ordem, nome, partes, caminho(grupo), local_id)

    # Gerar de novo não joga fora o trabalho feito: tarefas que continuam existindo (mesmo nome) voltam com a
    # duração, a equipe, as datas e as ligações que tinham; marcos voltam também. Só o que é novo ganha a
    # sequência padrão. `manter_ajustes: false` gera do zero.
    antigas = [t for t in _tarefas(con, obra_id) if t["tipo"] != "resumo"] if dados.get("manter_ajustes", True) else []
    nome_antigo = {t["id"]: bases.normalizar(t["nome"]) for t in antigas}
    ajustes = {nome_antigo[t["id"]]: t for t in antigas if t["tipo"] == "tarefa"}
    ligacoes_antigas = [d for d in _dependencias(con, obra_id) if d["de"] in nome_antigo and d["para"] in nome_antigo]

    with con:
        for tabela in ("tarefa", "tarefa_item", "dependencia"):
            _excluir(con, tabela, "obra_id=?", obra_id)
        _gravar_config(con, obra_id, cfg)
        descer(None, None)
        por_nome = {}
        for tid in ordem_das_folhas:
            chave_nome = bases.normalizar(etapa_da_folha[tid][0][0])
            velha = ajustes.get(chave_nome)
            if velha and chave_nome not in por_nome:
                por_nome[chave_nome] = tid
                _atualizar(con, "tarefa", tid, duracao=velha["duracao"], equipe=velha["equipe"],
                           externa=velha["externa"], curva=velha["curva"], nao_antes=velha["nao_antes"],
                           limite=velha["limite"])
        for marco in (t for t in antigas if t["tipo"] == "marco"):
            por_nome[nome_antigo[marco["id"]]] = _inserir(
                con, "tarefa", obra_id=obra_id, pai_id=None, ordem=10_000, tipo="marco", nome=marco["nome"], duracao=0,
                equipe=1, externa=0, curva="linear", nao_antes=marco["nao_antes"], limite=marco["limite"])
        mantidas = set(por_nome.values())
        for d in ligacoes_antigas:
            de, para = por_nome.get(nome_antigo[d["de"]]), por_nome.get(nome_antigo[d["para"]])
            if de and para and de != para:
                _inserir(con, "dependencia", obra_id=obra_id, predecessora_id=de, sucessora_id=para, tipo=d["tipo"],
                         defasagem=d["defasagem"], corridos=int(d["corridos"]))
        if sequencia == "construtiva":
            folhas_seq = [regra_sequencia.Tarefa(t, regra_sequencia.categoria(etapa_da_folha[t][0]), etapa_da_folha[t][1])
                          for t in ordem_das_folhas]
            for lig in regra_sequencia.ligacoes(folhas_seq):
                if ligacoes_antigas and lig.de in mantidas and lig.para in mantidas:
                    continue  # entre tarefas que já existiam valem as ligações de antes
                _inserir(con, "dependencia", obra_id=obra_id, predecessora_id=lig.de, sucessora_id=lig.para,
                         tipo=lig.tipo, defasagem=lig.defasagem)
        if sequencia == "serie":
            for de, para in zip(ordem_das_folhas, ordem_das_folhas[1:]):
                if ligacoes_antigas and de in mantidas and para in mantidas:
                    continue
                _inserir(con, "dependencia", obra_id=obra_id, predecessora_id=de, sucessora_id=para, tipo="TI", defasagem=0)
        sem_par = _ligar_pelo_modelo(con, obra_id, dados.get("modelo_id")) if sequencia == "modelo" else None
    resposta = plano(con, obra_id)
    if sem_par:
        resposta["avisos"].insert(0, {"tipo": "modelo", "texto": "Atividades do modelo sem etapa ou tarefa de mesmo nome nesta "
                                                               f"obra (ficaram sem ligação): {', '.join(sem_par)}."})
    return resposta


def _ligar_pelo_modelo(con: sqlite3.Connection, obra_id: str, modelo_id: str | None) -> list[str]:
    """Liga as tarefas geradas pelas dependências de um modelo de sequência. Cada atividade do modelo casa, pelo
    nome, com uma etapa ou tarefa da obra; dentro de uma etapa as tarefas ficam em série. Devolve as atividades
    do modelo que não casaram com nada."""
    linhas = _linhas(con, "SELECT * FROM modelo_sequencia WHERE id=? AND excluido_em IS NULL", modelo_id or "")
    if not linhas:
        raise Invalido("escolha o modelo de sequência (os modelos chegam pelo pacote do assistente)")
    modelo = linhas[0]
    tarefas = _em_arvore(_tarefas(con, obra_id))
    filhos: dict[str | None, list[dict]] = {}
    for t in tarefas:
        filhos.setdefault(t["pai_id"], []).append(t)

    def folhas(t: dict) -> list[dict]:
        if t["tipo"] != "resumo":
            return [t]
        return [f for filho in filhos.get(t["id"], []) for f in folhas(filho)]

    def chave(texto: str) -> str:
        return bases.normalizar(texto)

    def casar(atividade: str) -> dict | None:
        alvo = chave(atividade)
        iguais = [t for t in tarefas if chave(t["nome"]) == alvo]
        contidos = [t for t in tarefas if alvo in chave(t["nome"]) or chave(t["nome"]) in alvo]
        return (iguais or contidos or [None])[0]

    pares = {a["nome"]: casar(a["nome"]) for a in json.loads(modelo["atividades"])}
    ligados: set[tuple[str, str]] = set()

    def ligar(de: str, para: str, tipo: str = "TI", defasagem: int = 0) -> None:
        if de != para and (de, para) not in ligados:
            ligados.add((de, para))
            _inserir(con, "dependencia", obra_id=obra_id, predecessora_id=de, sucessora_id=para, tipo=tipo, defasagem=defasagem)

    for t in {id(x): x for x in pares.values() if x}.values():   # dentro de cada etapa casada, em série
        dentro = folhas(t)
        for de, para in zip(dentro, dentro[1:]):
            ligar(de["id"], para["id"])
    for d in json.loads(modelo["dependencias"]):
        de, para = pares.get(d["de"]), pares.get(d["para"])
        if de and para:
            origem, destino = folhas(de), folhas(para)
            if origem and destino:
                # término da última tarefa da etapa anterior → início da primeira da seguinte (II parte da primeira)
                ligar((origem[0] if d["tipo"] in ("II", "IT") else origem[-1])["id"],
                      (destino[-1] if d["tipo"] in ("TT", "IT") else destino[0])["id"], d["tipo"], d["defasagem"])
    return [nome for nome, t in pares.items() if t is None]


# ---------------------------------------------------------------- edição

def _gravar_e_conferir(con: sqlite3.Connection, obra_id: str, mudar) -> dict:
    """Aplica `mudar()` e devolve o plano; se o resultado não fecha (ciclo), desfaz tudo e avisa."""
    try:
        with con:
            mudar()
            return plano(con, obra_id)
    except cpm.Ciclo as erro:  # o plano já traduz o ciclo em Invalido; isto é só garantia
        raise Invalido(str(erro)) from erro


def _campos_editaveis(dados: dict, atual: dict) -> dict:
    campos: dict = {}
    if "nome" in dados:
        campos["nome"] = str(dados["nome"] or "").strip()
        if not campos["nome"]:
            raise Invalido("dê um nome à tarefa")
    if atual["tipo"] == "resumo":
        return campos
    if "tipo" in dados and dados["tipo"] != atual["tipo"]:
        campos["tipo"] = obras._escolha(dados["tipo"], ("tarefa", "marco"), "tipo")
        if campos["tipo"] == "marco":
            campos["duracao"] = 0
        elif "duracao" not in dados:
            campos["duracao"] = 1
    if "equipe" in dados:
        campos["equipe"] = _inteiro(dados["equipe"], "equipe", 1)
    if "duracao" in dados:
        campos["duracao"] = _inteiro(dados["duracao"], "duração", 0)
        if campos["duracao"] == 0 and campos.get("tipo", atual["tipo"]) != "marco":
            campos["tipo"] = "marco"
        elif campos["duracao"] > 0 and campos.get("tipo", atual["tipo"]) == "marco":
            campos["tipo"] = "tarefa"
    if "externa" in dados:
        campos["externa"] = int(bool(dados["externa"]))
    if "curva" in dados:
        campos["curva"] = obras._escolha(dados["curva"], fisico.CURVAS, "curva")
    for campo, rotulo in (("nao_antes", "não iniciar antes de"), ("limite", "data limite")):
        if campo in dados:
            campos[campo] = _data(dados[campo], rotulo).isoformat() if dados[campo] else None
    return campos


def criar_tarefa(con: sqlite3.Connection, obra_id: str, dados: dict) -> dict:
    obra = obras.obter_obra(con, obra_id)
    cfg = _config(con, obra_id)
    if not cfg:
        if not dados.get("inicio"):
            raise Invalido("informe a data de início da obra")
        cfg = _config_padrao(con, obra) | {"inicio": _data(dados["inicio"], "início da obra").isoformat()}
    tipo = obras._escolha(dados.get("tipo", "tarefa"), TIPOS_TAREFA, "tipo")
    base = {"tipo": tipo}
    campos = {"duracao": 0 if tipo != "tarefa" else 1, "equipe": 1, "externa": 0, "curva": "linear"} | _campos_editaveis(
        dados | {"nome": dados.get("nome")}, base)
    campos.pop("tipo", None)
    if tipo == "tarefa" and campos["duracao"] == 0:
        tipo = "marco"
    pai_id = dados.get("pai_id") or None
    if pai_id and _tarefa(con, pai_id)["tipo"] != "resumo":
        raise Invalido("só uma tarefa-resumo (etapa) pode ter tarefas dentro")
    irmas = [t["ordem"] for t in _tarefas(con, obra_id) if t["pai_id"] == pai_id]

    def mudar() -> None:
        _gravar_config(con, obra_id, cfg)
        _inserir(con, "tarefa", obra_id=obra_id, pai_id=pai_id, ordem=max(irmas, default=-1) + 1, tipo=tipo, **campos)

    return _gravar_e_conferir(con, obra_id, mudar)


def atualizar_tarefa(con: sqlite3.Connection, tarefa_id: str, dados: dict) -> dict:
    atual = _tarefa(con, tarefa_id)
    obra_id = atual["obra_id"]
    campos = _campos_editaveis(dados, atual)
    if "equipe" in campos and "duracao" not in dados and atual["horas"] and Decimal(atual["horas"]) > 0:
        cfg = _config(con, obra_id) or _config_padrao(con, obras.obter_obra(con, obra_id))
        campos["duracao"] = _duracao(Decimal(atual["horas"]), campos["equipe"],
                                     max(Decimal(h) for h in cfg["jornada"]), _produtividade(cfg))

    def mudar() -> None:
        _atualizar(con, "tarefa", tarefa_id, **campos)
        if "mover" in dados:
            _mover(con, atual, _inteiro(dados["mover"], "mover", -1))
        if "predecessoras" in dados:
            _trocar_predecessoras(con, atual, str(dados["predecessoras"] or ""))
        if "itens" in dados:
            _ligar_itens(con, atual, list(dados["itens"] or []))

    return _gravar_e_conferir(con, obra_id, mudar)


def _mover(con: sqlite3.Connection, t: dict, passo: int) -> None:
    """Troca a tarefa de lugar com a vizinha de cima (−1) ou de baixo (+1), dentro da mesma etapa."""
    irmas = [x for x in _tarefas(con, t["obra_id"]) if x["pai_id"] == t["pai_id"]]
    i = next(n for n, x in enumerate(irmas) if x["id"] == t["id"])
    j = i + (1 if passo > 0 else -1)
    if 0 <= j < len(irmas):
        irmas[i], irmas[j] = irmas[j], irmas[i]
        for ordem, x in enumerate(irmas):
            if x["ordem"] != ordem:
                _atualizar(con, "tarefa", x["id"], ordem=ordem)


def _trocar_predecessoras(con: sqlite3.Connection, t: dict, texto: str) -> None:
    """Predecessoras digitadas como no Excel: “2.1; 1.3II+2; 3.2TT-1; 1.1TI+7c” (número, tipo, defasagem; “c” = dias corridos)."""
    if t["tipo"] == "resumo":
        raise Invalido("tarefa-resumo não recebe dependência: ligue as tarefas de dentro dela")
    por_numero = {x["numero"]: x for x in _em_arvore(_tarefas(con, t["obra_id"]))}
    novas = []
    for parte in filter(None, (p.strip() for p in re.split(r"[;,]", texto))):
        m = _PREDECESSORA.match(parte)
        if not m:
            raise Invalido(f"predecessora “{parte}”: escreva o número da tarefa, o tipo e a defasagem, como 2.1, 2.1II+3, 1.4TT-2 ou 1.1TI+7c (c = dias corridos)")
        if m.group(1) not in por_numero:
            raise Invalido(f"predecessora “{parte}”: não existe tarefa {m.group(1)}")
        novas.append((por_numero[m.group(1)], (m.group(2) or "TI").upper(), int((m.group(3) or "0").replace(" ", "")),
                      int(bool(m.group(4) and m.group(3)))))
    _excluir(con, "dependencia", "sucessora_id=?", t["id"])
    for de, tipo, defasagem, corridos in novas:
        _validar_ligacao(con, t["obra_id"], de["id"], t["id"])
        _inserir(con, "dependencia", obra_id=t["obra_id"], predecessora_id=de["id"], sucessora_id=t["id"], tipo=tipo,
                 defasagem=defasagem, corridos=corridos)


def _ligar_itens(con: sqlite3.Connection, t: dict, itens: list[str]) -> None:
    """Define os itens do meta ligados à tarefa. Item novo entra com a fração que ainda está sem tarefa."""
    if t["tipo"] == "resumo":
        raise Invalido("os itens são ligados às tarefas, não à tarefa-resumo")
    obra = obras.obter_obra(con, t["obra_id"])
    vivas = {x["id"] for x in _tarefas(con, t["obra_id"])}
    vinculos = _vinculos(con, t["obra_id"])
    valores = _Valores(con, obra, [v for v in vinculos if v["tarefa_id"] != t["id"]], vivas)
    atuais = {v["item_eap_id"]: v for v in vinculos if v["tarefa_id"] == t["id"]}
    for item_id, v in atuais.items():
        if item_id not in itens:
            _excluir(con, "tarefa_item", "id=?", v["id"])
    for item_id in itens:
        if item_id in atuais:
            continue
        if item_id not in valores.itens:
            raise Invalido("item não encontrado no orçamento meta")
        livre = valores.itens[item_id]["fracao_livre"]
        if livre <= 0:
            raise Invalido(f"o item {valores.itens[item_id]['numero']} já está inteiro em outra tarefa; "
                           "tire-o de lá antes de ligar aqui")
        _inserir(con, "tarefa_item", obra_id=t["obra_id"], tarefa_id=t["id"], item_eap_id=item_id, fracao=_texto(livre))


def excluir_tarefa(con: sqlite3.Connection, tarefa_id: str) -> dict:
    t = _tarefa(con, tarefa_id)
    todas = _tarefas(con, t["obra_id"])
    apagar, mudou = {tarefa_id}, True
    while mudou:  # leva junto o que está dentro da tarefa-resumo
        novos = {x["id"] for x in todas if x["pai_id"] in apagar} - apagar
        apagar |= novos
        mudou = bool(novos)
    with con:
        for i in apagar:
            _excluir(con, "tarefa", "id=?", i)
            _excluir(con, "tarefa_item", "tarefa_id=?", i)
            _excluir(con, "dependencia", "predecessora_id=? OR sucessora_id=?", i, i)
    return plano(con, t["obra_id"])


def _validar_ligacao(con: sqlite3.Connection, obra_id: str, de: str, para: str) -> None:
    a, b = _tarefa(con, de), _tarefa(con, para)
    if a["obra_id"] != obra_id or b["obra_id"] != obra_id:
        raise NaoEncontrado("tarefa não encontrada")
    if de == para:
        raise Invalido("uma tarefa não pode depender dela mesma")
    if "resumo" in (a["tipo"], b["tipo"]):
        raise Invalido("tarefa-resumo não recebe dependência: ligue as tarefas de dentro dela")
    if con.execute("SELECT 1 FROM dependencia WHERE predecessora_id=? AND sucessora_id=? AND excluido_em IS NULL",
                   (de, para)).fetchone():
        raise Invalido(f"“{b['nome']}” já depende de “{a['nome']}”; edite a dependência que existe")


def _campos_dependencia(dados: dict) -> dict:
    campos = {}
    if "tipo" in dados:
        campos["tipo"] = obras._escolha(str(dados["tipo"]).upper(), cpm.TIPOS, "tipo de dependência")
    if "defasagem" in dados:
        campos["defasagem"] = _inteiro(dados["defasagem"] or 0, "defasagem", -9999)
    if "corridos" in dados:
        campos["corridos"] = int(bool(dados["corridos"]))
    return campos


def criar_dependencia(con: sqlite3.Connection, obra_id: str, dados: dict) -> dict:
    de, para = str(dados.get("de") or ""), str(dados.get("para") or "")
    campos = {"tipo": "TI", "defasagem": 0} | _campos_dependencia(dados)

    def mudar() -> None:
        _validar_ligacao(con, obra_id, de, para)
        _inserir(con, "dependencia", obra_id=obra_id, predecessora_id=de, sucessora_id=para, **campos)

    return _gravar_e_conferir(con, obra_id, mudar)


def _dependencia(con: sqlite3.Connection, dep_id: str) -> dict:
    try:
        return _linha(con, "SELECT id, obra_id FROM dependencia WHERE id=? AND excluido_em IS NULL", dep_id)
    except NaoEncontrado:
        raise NaoEncontrado("dependência não encontrada") from None


def atualizar_dependencia(con: sqlite3.Connection, dep_id: str, dados: dict) -> dict:
    d = _dependencia(con, dep_id)
    return _gravar_e_conferir(con, d["obra_id"], lambda: _atualizar(con, "dependencia", dep_id, **_campos_dependencia(dados)))


def excluir_dependencia(con: sqlite3.Connection, dep_id: str) -> dict:
    d = _dependencia(con, dep_id)
    with con:
        _excluir(con, "dependencia", "id=?", dep_id)
    return plano(con, d["obra_id"])


# ---------------------------------------------------------------- desfazer: restaurar um estado

def _sincronizar(con: sqlite3.Connection, tabela: str, obra_id: str, linhas: list[dict]) -> None:
    """Deixa a tabela igual a `linhas` para a obra: regrava quem está na lista (revivendo excluídos) e exclui o resto."""
    existentes = {r[0] for r in con.execute(f"SELECT id FROM {tabela} WHERE obra_id=?", (obra_id,))}
    momento = agora()
    for l in linhas:
        campos = {k: v for k, v in l.items() if k != "id"}
        if l["id"] in existentes:
            con.execute(f"UPDATE {tabela} SET {', '.join(f'{c}=?' for c in campos)}, alterado_em=?, excluido_em=NULL WHERE id=?",
                        (*campos.values(), momento, l["id"]))
        else:
            if con.execute(f"SELECT 1 FROM {tabela} WHERE id=?", (l["id"],)).fetchone():
                raise Invalido("estado de outra obra")
            colunas = ("id", "criado_em", "alterado_em", "obra_id", *campos)
            con.execute(f"INSERT INTO {tabela} ({', '.join(colunas)}) VALUES ({', '.join('?' * len(colunas))})",
                        (l["id"], momento, momento, obra_id, *campos.values()))
    manter = {l["id"] for l in linhas}
    for i in existentes - manter:
        _excluir(con, tabela, "id=?", i)


def restaurar(con: sqlite3.Connection, obra_id: str, estado: dict) -> dict:
    """Volta o cronograma ao `estado` devolvido antes pelo plano (desfazer e refazer)."""
    obras.obter_obra(con, obra_id)
    try:
        tarefas = []
        for t in estado["tarefas"]:
            tipo = obras._escolha(t["tipo"], TIPOS_TAREFA, "tipo")
            tarefas.append({"id": str(t["id"]), "pai_id": t["pai_id"], "ordem": int(t["ordem"]), "tipo": tipo,
                            "nome": str(t["nome"]), "duracao": _inteiro(t["duracao"], "duração", 0),
                            "equipe": _inteiro(t["equipe"], "equipe", 1), "horas": t["horas"], "memoria": t["memoria"],
                            "externa": int(bool(t["externa"])), "curva": obras._escolha(t["curva"], fisico.CURVAS, "curva"),
                            "nao_antes": _data(t["nao_antes"], "data").isoformat() if t["nao_antes"] else None,
                            "limite": _data(t["limite"], "data").isoformat() if t["limite"] else None,
                            "local_id": t["local_id"]})
        ids = {t["id"] for t in tarefas}
        deps = [{"id": str(d["id"]), "predecessora_id": d["de"], "sucessora_id": d["para"],
                 "tipo": obras._escolha(d["tipo"], cpm.TIPOS, "tipo de dependência"), "defasagem": int(d["defasagem"]),
                 "corridos": int(bool(d.get("corridos")))}
                for d in estado["dependencias"] if d["de"] in ids and d["para"] in ids]
        vinculos = [{"id": str(v["id"]), "tarefa_id": v["tarefa_id"], "item_eap_id": v["item_eap_id"],
                     "fracao": _texto(obras._decimal(v["fracao"], "fração"))}
                    for v in estado["vinculos"] if v["tarefa_id"] in ids]
        cfg = estado.get("calendario")
    except (KeyError, TypeError, ValueError) as erro:
        if isinstance(erro, Invalido):
            raise
        raise Invalido("estado do cronograma incompleto") from erro

    def mudar() -> None:
        _sincronizar(con, "tarefa", obra_id, tarefas)
        _sincronizar(con, "dependencia", obra_id, deps)
        _sincronizar(con, "tarefa_item", obra_id, vinculos)

    resultado = _gravar_e_conferir(con, obra_id, mudar)
    if cfg and cfg.get("inicio"):
        return salvar_calendario(con, obra_id, cfg)
    return resultado


# ---------------------------------------------------------------- linha de base

def _listar_bases(con: sqlite3.Connection, obra_id: str) -> list[dict]:
    saida = []
    for b in _linhas(con, "SELECT id, nome, data, copia FROM linha_base WHERE obra_id=? AND excluido_em IS NULL "
                          "ORDER BY criado_em DESC, rowid DESC", obra_id):
        copia = json.loads(b["copia"])
        saida.append({"id": b["id"], "nome": b["nome"], "data": b["data"], "inicio": copia["inicio"],
                      "termino": copia["termino"], "valor_venda": copia["valor_venda"], "custo_meta": copia["custo_meta"]})
    return saida


def _copia_da_base(con: sqlite3.Connection, obra_id: str, base_id: str) -> dict:
    try:
        b = _linha(con, "SELECT nome, copia FROM linha_base WHERE id=? AND obra_id=? AND excluido_em IS NULL", base_id, obra_id)
    except NaoEncontrado:
        raise NaoEncontrado("linha de base não encontrada") from None
    return json.loads(b["copia"]) | {"nome": b["nome"]}


def salvar_base(con: sqlite3.Connection, obra_id: str, dados: dict) -> dict:
    """Congela datas e valores do plano atual para comparar depois."""
    p = plano(con, obra_id)
    if not p["prazo"]:
        raise Invalido("não há cronograma para salvar como linha de base")
    hoje = date.today().isoformat()
    nome = str(dados.get("nome") or "").strip() or f"Linha de base de {_br(date.today())}"
    copia = {"inicio": p["prazo"]["inicio"], "termino": p["prazo"]["termino"],
             "valor_venda": _texto(Decimal(p["totais"]["venda"]) - Decimal(p["nao_programado"]["venda"])),
             "custo_meta": _texto(Decimal(p["totais"]["meta"]) - Decimal(p["nao_programado"]["meta"])),
             "tarefas": {t["id"]: {k: t[k] for k in ("numero", "nome", "duracao", "inicio", "termino", "valor_venda", "custo_meta")}
                         for t in p["tarefas"] if t["inicio"]}}
    with con:
        _inserir(con, "linha_base", obra_id=obra_id, nome=nome, data=hoje, copia=json.dumps(copia, ensure_ascii=False))
    return plano(con, obra_id)


def excluir_base(con: sqlite3.Connection, base_id: str) -> dict:
    b = _linha(con, "SELECT obra_id FROM linha_base WHERE id=? AND excluido_em IS NULL", base_id)
    with con:
        _excluir(con, "linha_base", "id=?", base_id)
    return plano(con, b["obra_id"])


# ---------------------------------------------------------------- físico-financeiro

def fisico_financeiro(con: sqlite3.Connection, obra_id: str, periodo: str = "mensal") -> dict:
    """Venda (faturamento previsto) e meta (desembolso) por etapa e por período, com acumulado, % e saldo."""
    if periodo not in fisico.PERIODOS:
        raise Invalido(f"período: use um de {', '.join(fisico.PERIODOS)}")
    p = _Plano(con, obra_id)
    v = p.valores
    zero = Decimal("0.00")
    # dias e pesos de cada tarefa com valor
    programadas = []
    for t in p.folhas if p.cpm else []:
        partes = v.partes.get(t["id"])
        if not partes:
            continue
        d = p.cpm.tarefas[t["id"]]
        if d.termino_cedo > d.inicio_cedo:
            dias = p.linha.rendimentos(d.inicio_cedo, d.termino_cedo, bool(t["externa"]))
            pesos = fisico.pesos([r for _, r in dias], t["curva"])
            dias = [dia for dia, _ in dias]
        else:
            dias, pesos = [p.datas(t)["inicio"]], [Decimal(1)]
        programadas.append((partes, dias, pesos))
    periodos: list[tuple[date, date, str]] = []
    if programadas:
        dia = min(dias[0] for _, dias, _ in programadas)
        fim = max(dias[-1] for _, dias, _ in programadas)
        while dia <= fim:
            periodos.append(fisico.periodo(dia, periodo))
            dia = periodos[-1][1] + timedelta(days=1)
    indice = {inicio: i for i, (inicio, _, _) in enumerate(periodos)}
    etapas: dict[str, dict] = {}
    for partes, dias, pesos in programadas:
        por_periodo: dict[int, Decimal] = {}
        for dia, peso in zip(dias, pesos):
            i = indice[fisico.periodo(dia, periodo)[0]]
            por_periodo[i] = por_periodo.get(i, Decimal(0)) + peso
        colunas = sorted(por_periodo)
        for item_id, (meta, venda) in partes.items():
            etapa = v.itens[item_id]["etapa"]
            e = etapas.setdefault(etapa["id"], {"numero": etapa["numero"], "nome": etapa["descricao"],
                                                "venda": [zero] * len(periodos), "meta": [zero] * len(periodos)})
            for visao, valor in (("venda", venda), ("meta", meta)):
                for i, parte in zip(colunas, fisico.distribuir(valor, [por_periodo[c] for c in colunas])):
                    e[visao][i] += parte

    def pct(valor: Decimal, total: Decimal) -> str:
        return _texto(arredondar(valor * 100 / total, 2, Modo.ARREDONDAR)) if total else "0.00"

    def visao(nome: str) -> dict:
        colunas = [sum((e[nome][i] for e in etapas.values()), zero) for i in range(len(periodos))]
        total = sum(colunas, zero)
        acumulado, corrido = [], zero
        for c in colunas:
            corrido += c
            acumulado.append(corrido)
        return {"periodos": [_texto(c) for c in colunas], "pct": [pct(c, total) for c in colunas],
                "acumulado": [_texto(a) for a in acumulado], "acumulado_pct": [pct(a, total) for a in acumulado],
                "total": _texto(total), "orcamento": _texto(v.total[nome])}

    venda, meta = visao("venda"), visao("meta")
    ordem = {l["id"]: n for n, l in enumerate(v.meta["linhas"])} if v.meta else {}
    lista = []
    for etapa_id in sorted(etapas, key=lambda i: ordem.get(i, 0)):
        e = etapas[etapa_id]
        linha = {"numero": e["numero"], "nome": e["nome"]}
        for nome in ("venda", "meta"):
            total = sum(e[nome], zero)
            linha |= {nome: [_texto(x) for x in e[nome]], f"{nome}_total": _texto(total),
                      f"{nome}_pct": [pct(x, total) for x in e[nome]]}
        lista.append(linha)
    return {"obra_id": obra_id, "periodo": periodo,
            "periodos": [{"inicio": a.isoformat(), "fim": b.isoformat(), "rotulo": r} for a, b, r in periodos],
            "etapas": lista, "venda": venda, "meta": meta,
            "saldo_acumulado": [_texto(Decimal(a) - Decimal(b)) for a, b in zip(venda["acumulado"], meta["acumulado"])],
            "nao_programado": {"venda": _texto(v.sem_tarefa["venda"]), "meta": _texto(v.sem_tarefa["meta"]),
                               "itens": v.sem_tarefa["itens"]} if p.tarefas else {"venda": "0.00", "meta": "0.00", "itens": 0}}


# ---------------------------------------------------------------- composição da equipe

def _horas_por_funcao(con: sqlite3.Connection, con_bases: sqlite3.Connection, arvores: precos._Arvores, l: dict,
                      quantidade: Decimal) -> dict[str, Decimal]:
    """Homem-hora de cada função no item: Σ c_MO × Q de toda a mão de obra (no SICRO, pessoas ÷ produção × Q)."""
    o = l.get("origem") or {}
    if o.get("tipo") not in ("COMPOSICAO", "HN") or not o.get("uf"):
        return {}
    arvore = arvores.de(o["uf"], o["regime"], o["mes"])
    saida: dict[str, Decimal] = {}

    def somar(descricao: str, horas: Decimal) -> None:
        if regra_equipe.e_gente(descricao) and horas > 0:
            nome = regra_equipe.funcao(descricao)
            saida[nome] = saida.get(nome, Decimal(0)) + horas

    if o["tipo"] == "COMPOSICAO" and o.get("base") == "SICRO" and arvore.ref:
        estrutura = bases.sicro_estrutura(con_bases, arvore.ref[1], o["codigo"])
        if estrutura and estrutura.producao > 0:
            for x in estrutura.linhas:
                dado = arvore.insumo(x.codigo) if x.secao == "B" and x.tipo == "INSUMO" else None
                if dado:
                    somar(dado["descricao"], quantidade * x.quantidade / estrutura.producao)
            return saida
    for insumo, coef in _coeficientes(con, arvore, o).items():
        dado = arvore.insumo(insumo)
        if dado and dado["classe"] == "mao_obra" and str(dado["unidade"]).strip().upper() == "H":
            somar(dado["descricao"], coef * quantidade)
    return saida


def _uma_casa(valor: Decimal) -> str:
    return _texto(arredondar(valor, 1, Modo.ARREDONDAR))


def _fechar(valores: list[Decimal]) -> list[str]:
    """Arredonda cada parte a 0,1 h pelo acumulado, para a soma das partes ser o total arredondado."""
    saida, corrido, anterior = [], Decimal(0), Decimal(0)
    for v in valores:
        corrido += v
        acumulado = arredondar(corrido, 1, Modo.ARREDONDAR)
        saida.append(_texto(acumulado - anterior))
        anterior = acumulado
    return saida


def _horas_por_tarefa(con: sqlite3.Connection, con_bases: sqlite3.Connection, p: "_Plano"
                      ) -> tuple[dict[str, dict[str, Decimal]], dict[str, dict[str, Decimal]], set[str]]:
    """Horas por função de cada item do meta e de cada tarefa folha (já com a produtividade da equipe HN), e os
    itens que estão em alguma tarefa."""
    meta = p.valores.meta
    fator = obras._fatores(meta)
    arvores = precos._Arvores(con_bases, meta["base"], precos.trocas_do_orcamento(con, meta["id"]))
    produtividade = _produtividade(p.cfg)
    por_item = {l["id"]: {n: h / produtividade for n, h in
                          _horas_por_funcao(con, con_bases, arvores, l, Decimal(l["quantidade"]) * fator[l["id"]]).items()}
                for l in meta["linhas"] if l["tipo"] == "item"}
    por_tarefa: dict[str, dict[str, Decimal]] = {}
    ligadas: set[str] = set()
    for t in p.folhas:
        horas_t: dict[str, Decimal] = {}
        for item_id in p.valores.partes.get(t["id"], {}):
            ligadas.add(item_id)
            fracao = next((Decimal(x["fracao"]) for x in p.vinculos
                           if x["tarefa_id"] == t["id"] and x["item_eap_id"] == item_id), Decimal(0))
            for nome, h in por_item.get(item_id, {}).items():
                horas_t[nome] = horas_t.get(nome, Decimal(0)) + h * fracao
        if horas_t:
            por_tarefa[t["id"]] = horas_t
    return por_item, por_tarefa, ligadas


def equipe(con: sqlite3.Connection, con_bases: sqlite3.Connection, obra_id: str, periodo: str = "mensal") -> dict:
    """Homem-hora por função (das composições do meta) espalhado pelas datas do cronograma, com as pessoas
    necessárias por dia (horas do dia ÷ jornada do dia), por período e por tarefa."""
    if periodo not in fisico.PERIODOS:
        raise Invalido(f"período: use um de {', '.join(fisico.PERIODOS)}")
    p = _Plano(con, obra_id)
    v = p.valores
    vazio = {"obra_id": obra_id, "periodo": periodo, "periodos": [], "funcoes": [], "tarefas": [],
             "total": {"horas": "0.0", "pico": 0, "media": "0.0", "equivalente": "0.0"}, "sem_tarefa": {"horas": "0.0", "itens": 0},
             "sem_mao_de_obra": [], "horas_dia": None, "produtividade": p.cfg.get("produtividade") or "1"}
    if not v.meta or not p.cpm:
        return vazio
    por_item, horas_por_tarefa, ligadas = _horas_por_tarefa(con, con_bases, p)
    sem_mao = [{"numero": i["numero"], "descricao": i["descricao"]} for i_id, i in v.itens.items()
               if not por_item.get(i_id) and i["meta"] > 0]
    cal = p.linha.calendario
    dia_a_dia: dict[date, dict[str, Decimal]] = {}
    tarefas = []
    for t in p.folhas:
        horas_t = horas_por_tarefa.get(t["id"], {})
        if not horas_t:
            continue
        dias, pesos = p.distribuicao(t)
        maximo: dict[str, int] = {}
        for nome, h in horas_t.items():
            for dia, parte in zip(dias, regra_equipe.espalhar(h, pesos)):
                dia_a_dia.setdefault(dia, {})
                dia_a_dia[dia][nome] = dia_a_dia[dia].get(nome, Decimal(0)) + parte
                maximo[nome] = max(maximo.get(nome, 0), regra_equipe.pessoas(parte, cal.horas(dia)))
        datas = p.datas(t)
        tarefas.append({"id": t["id"], "numero": t["numero"], "nome": t["nome"], "inicio": datas["inicio"].isoformat(),
                        "termino": datas["termino"].isoformat(), "dias": t["duracao"], "equipe_cadastrada": t["equipe"],
                        "equipe": [{"funcao": n, "horas": _uma_casa(h), "pessoas": maximo[n]}
                                   for n, h in sorted(horas_t.items(), key=lambda x: -x[1])]})
    if not dia_a_dia:
        return vazio | {"sem_mao_de_obra": sem_mao}
    primeiro, ultimo = min(dia_a_dia), max(dia_a_dia)
    periodos: list[tuple[date, date, str]] = []
    dia = primeiro
    while dia <= ultimo:
        periodos.append(fisico.periodo(dia, periodo))
        dia = periodos[-1][1] + timedelta(days=1)

    def disponivel(de: date, ate: date) -> Decimal:
        """Horas de um profissional entre duas datas (jornada dos dias de trabalho da obra)."""
        total, d = Decimal(0), max(de, primeiro)
        while d <= min(ate, ultimo):
            total += cal.horas(d)
            d += timedelta(days=1)
        return total

    nomes = sorted({n for h in dia_a_dia.values() for n in h})
    funcoes = []
    for nome in nomes:
        por_periodo, pico_periodo = [], []
        for a, b, _ in periodos:
            dias = [d for d in dia_a_dia if a <= d <= b]
            por_periodo.append(sum((dia_a_dia[d].get(nome, Decimal(0)) for d in dias), Decimal(0)))
            pico_periodo.append(max((regra_equipe.pessoas(dia_a_dia[d].get(nome, Decimal(0)), cal.horas(d))
                                     for d in dias), default=0))
        total = sum(por_periodo, Decimal(0))
        funcoes.append({"nome": nome, "horas": _uma_casa(total), "horas_periodos": _fechar(por_periodo),
                        "pessoas_periodos": pico_periodo, "pico": max(pico_periodo, default=0),
                        "media": _uma_casa(total / disponivel(primeiro, ultimo)) if disponivel(primeiro, ultimo) else "0.0",
                        "_total": total})
    funcoes.sort(key=lambda f: -f["_total"])
    for f in funcoes:
        del f["_total"]
    total_horas = sum((Decimal(f["horas"]) for f in funcoes), Decimal(0))
    pico_total = max(sum(regra_equipe.pessoas(h, cal.horas(d)) for h in dia_a_dia[d].values()) for d in dia_a_dia)
    pessoas_periodo = [max((sum(regra_equipe.pessoas(h, cal.horas(d)) for h in dia_a_dia[d].values())
                            for d in dia_a_dia if a <= d <= b), default=0) for a, b, _ in periodos]
    equivalente_periodo = [max((sum(dia_a_dia[d].values(), Decimal(0)) / cal.horas(d) for d in dia_a_dia
                                if a <= d <= b and cal.horas(d) > 0), default=Decimal(0)) for a, b, _ in periodos]
    horas_periodo = [sum((sum(dia_a_dia[d].values(), Decimal(0)) for d in dia_a_dia if a <= d <= b), Decimal(0))
                     for a, b, _ in periodos]
    livres = [i for i in por_item if i not in ligadas and por_item[i]]
    sem_tarefa = sum((sum(por_item[i].values(), Decimal(0)) for i in livres), Decimal(0))
    disp = disponivel(primeiro, ultimo)
    return vazio | {
        "periodos": [{"inicio": a.isoformat(), "fim": b.isoformat(), "rotulo": r} for a, b, r in periodos],
        "funcoes": funcoes, "tarefas": tarefas, "sem_mao_de_obra": sem_mao,
        "total": {"horas": _texto(total_horas), "pico": pico_total, "media": _uma_casa(total_horas / disp) if disp else "0.0",
                  "horas_periodos": _fechar(horas_periodo), "pessoas_periodos": pessoas_periodo,
                  "equivalente_periodos": [_uma_casa(x) for x in equivalente_periodo],
                  "equivalente": _uma_casa(max(equivalente_periodo, default=Decimal(0)))},
        "sem_tarefa": {"horas": _uma_casa(sem_tarefa), "itens": len(livres)},
        "horas_dia": _texto(cal.horas_dia_cheio),
    }


# ---------------------------------------------------------------- nivelamento da equipe

def nivelar(con: sqlite3.Connection, con_bases: sqlite3.Connection, obra_id: str, dados: dict) -> dict:
    """Atrasa tarefas até a equipe equivalente da obra (horas do dia ÷ jornada) não passar de `limite` pessoas.

    No primeiro dia acima do limite, empurra para o dia seguinte a tarefa com mais folga (empate: a que começou por
    último), com a restrição "não iniciar antes de"; as sucessoras andam junto pela lógica. Dia em que uma tarefa
    sozinha já passa do limite não tem como nivelar e fica de fora. Sem `aplicar`, só mostra o resultado.
    """
    limite = obras._decimal(dados.get("limite"), "limite de pessoas")
    if limite < 1:
        raise Invalido("limite de pessoas: informe pelo menos 1")
    p = _Plano(con, obra_id)
    if not p.valores.meta or not p.cpm:
        raise Invalido("gere o cronograma antes de nivelar a equipe")
    _, por_tarefa, _ = _horas_por_tarefa(con, con_bases, p)
    horas = {tid: sum(h.values(), Decimal(0)) for tid, h in por_tarefa.items()}
    cal = p.linha.calendario
    com_horas = [t for t in p.folhas if horas.get(t["id"])]

    def perfil() -> tuple[dict[date, Decimal], dict[date, list[dict]]]:
        carga: dict[date, Decimal] = {}
        ativas: dict[date, list[dict]] = {}
        for t in com_horas:
            dias, pesos = p.distribuicao(t)
            for dia, parte in zip(dias, regra_equipe.espalhar(horas[t["id"]], pesos)):
                if parte > 0 and cal.horas(dia) > 0:
                    carga[dia] = carga.get(dia, Decimal(0)) + parte / cal.horas(dia)
                    ativas.setdefault(dia, []).append(t)
        return carga, ativas

    def termino() -> date:
        return max(p.datas(t)["termino"] for t in p.folhas)

    def excesso(c: dict[date, Decimal]) -> Decimal:
        return sum((v - limite for v in c.values() if v > limite), Decimal(0))

    inicio_antes = {t["id"]: p.datas(t)["inicio"] for t in p.folhas}
    restricao_antes = {t["id"]: t["nao_antes"] for t in p.folhas}
    carga, _ = perfil()
    pico_antes, termino_antes = max(carga.values(), default=Decimal(0)), termino()
    sem_saida: set[date] = set()
    for _ in range(1000):
        carga, ativas = perfil()
        acima = sorted(d for d, c in carga.items() if c > limite and d not in sem_saida)
        if not acima:
            break
        dia = acima[0]
        if len(ativas[dia]) < 2:
            sem_saida.add(dia)
            continue
        # Só vale adiar se o excesso total (soma do que passa do limite em todos os dias) cair: tarefa presa a outra
        # (início-início) arrasta a outra junto, ou só leva o excesso para o dia seguinte; aí desfaz e tenta a
        # próxima. Nenhuma ajuda: o dia fica como está. Excesso sempre caindo garante que o laço termina.
        candidatas = sorted(ativas[dia], key=lambda x: (p.cpm.tarefas[x["id"]].folga_total,
                                                         p.cpm.tarefas[x["id"]].inicio_cedo), reverse=True)
        for t in candidatas:
            anterior = t["nao_antes"]
            t["nao_antes"] = (dia + timedelta(days=1)).isoformat()
            p._calcular()
            if p.datas(t)["inicio"] > dia and excesso(perfil()[0]) < excesso(carga):
                break
            t["nao_antes"] = anterior
            p._calcular()
        else:
            sem_saida.add(dia)
    carga, _ = perfil()
    movidas = [t for t in p.folhas if t["nao_antes"] != restricao_antes[t["id"]]]
    resultado = {
        "limite": _texto(limite), "pico_antes": _uma_casa(pico_antes),
        "pico_depois": _uma_casa(max(carga.values(), default=Decimal(0))),
        "termino_antes": termino_antes.isoformat(), "termino_depois": termino().isoformat(),
        "dias_acima": len([d for d, c in carga.items() if c > limite]),
        "movidas": [{"id": t["id"], "numero": t["numero"], "nome": t["nome"], "inicio_antes": inicio_antes[t["id"]].isoformat(),
                     "nao_antes": t["nao_antes"], "inicio_depois": p.datas(t)["inicio"].isoformat()} for t in movidas],
        "aplicado": False,
    }
    if dados.get("aplicar") and movidas:
        with con:
            for t in movidas:
                _atualizar(con, "tarefa", t["id"], nao_antes=t["nao_antes"])
        resultado["aplicado"] = True
    return resultado


# ---------------------------------------------------------------- caminho crítico e análise do cronograma

_QUASE_CRITICA = 5  # dias úteis de folga até os quais a tarefa é "quase crítica"
_TAREFA_LONGA = 22  # dias úteis (cerca de um mês)


def _checagem(codigo: str, titulo: str, problema: bool, atencao: bool, detalhe: str, o_que_fazer: str = "",
              tarefas: list[str] | None = None) -> dict:
    estado = "problema" if problema else "atencao" if atencao else "ok"
    return {"codigo": codigo, "titulo": titulo, "estado": estado, "detalhe": detalhe,
            "o_que_fazer": o_que_fazer if estado != "ok" else "", "tarefas": tarefas or []}


def analise(con: sqlite3.Connection, con_bases: sqlite3.Connection, obra_id: str) -> dict:
    """Caminho crítico (cadeia, folgas, quanto cada tarefa aguenta atrasar) e checagens de qualidade do cronograma,
    cada uma com estado (ok, atenção, problema) e o que fazer."""
    pl = plano(con, obra_id)
    folhas = [t for t in pl["tarefas"] if t["tipo"] != "resumo" and t["inicio"]]
    if not folhas or not pl["prazo"]:
        return {"obra_id": obra_id, "resumo": None, "cadeia": [], "tarefas": [], "checagens": []}
    prazo = pl["prazo"]
    brutas = {t["id"]: t for t in _tarefas(con, obra_id)}
    cfg = _config(con, obra_id) or _config_padrao(con, obras.obter_obra(con, obra_id))
    horas_dia = max(Decimal(h) for h in cfg["jornada"])
    numero = {t["id"]: t["numero"] for t in pl["tarefas"]}
    linha_obra = con.execute("SELECT modo FROM obra WHERE id=?", (obra_id,)).fetchone()
    publica = bool(linha_obra) and linha_obra[0] == "licitacao"

    def estado(t: dict) -> str:
        return "critica" if t["critica"] else "quase" if t["folga_total"] <= _QUASE_CRITICA else "folga"

    tarefas = [{k: t[k] for k in ("id", "numero", "nome", "tipo", "duracao", "inicio", "termino", "inicio_tarde",
                                  "termino_tarde", "folga_total", "folga_livre", "critica", "predecessoras",
                                  "custo_meta", "externa")} | {"estado": estado(t)} for t in folhas]
    criticas = sorted((t for t in tarefas if t["critica"]), key=lambda t: (t["inicio"], t["termino"]))
    ligacoes = {(d["de"], d["para"]): d for d in pl["dependencias"]}
    cadeia = []
    for i, t in enumerate(criticas):
        anterior = criticas[i - 1]["id"] if i else None
        d = ligacoes.get((anterior, t["id"])) if anterior else None
        texto = ""
        if d:
            texto = d["tipo"] + (f"{d['defasagem']:+d}" + ("c" if d["corridos"] else "") if d["defasagem"] else "")
        cadeia.append(t | {"ligacao": texto})
    total_meta = sum((Decimal(t["custo_meta"]) for t in tarefas), Decimal(0))
    custo_critico = sum((Decimal(t["custo_meta"]) for t in criticas), Decimal(0))
    nao_criticas = [t for t in tarefas if not t["critica"]]
    resumo = {"inicio": prazo["inicio"], "termino": prazo["termino"], "dias_uteis": prazo["dias_uteis"],
              "dias_corridos": prazo["dias_corridos"], "tarefas": len(tarefas), "criticas": len(criticas),
              "quase": sum(1 for t in nao_criticas if t["folga_total"] <= _QUASE_CRITICA),
              "pct_criticas": _texto(Decimal(len(criticas) * 100) / len(tarefas)) if tarefas else "0",
              "pct_custo_critico": _texto(custo_critico * 100 / total_meta) if total_meta else "0",
              "folga_media": _uma_casa(Decimal(sum(t["folga_total"] for t in nao_criticas)) / len(nao_criticas))
              if nao_criticas else "0.0"}

    checagens = []
    # 1. lógica aberta
    tem_pred = {d["para"] for d in pl["dependencias"]}
    tem_suc = {d["de"] for d in pl["dependencias"]}
    abertas = [t["numero"] for t in tarefas
               if (t["id"] not in tem_pred and t["inicio"] > prazo["inicio"] and not brutas[t["id"]]["nao_antes"])
               or (t["id"] not in tem_suc and t["termino"] < prazo["termino"])]
    checagens.append(_checagem(
        "logica_aberta", "Toda tarefa tem antes e depois", False, bool(abertas),
        f"{len(abertas)} tarefa(s) sem predecessora ou sem sucessora: {', '.join(abertas)}." if abertas else
        "Toda tarefa depende de outra e leva a outra (só o começo e o fim da obra ficam soltos).",
        "Ligue cada tarefa solta a quem vem antes e a quem vem depois. Sem essa ligação, um atraso nela não aparece "
        "no prazo da obra.", abertas))
    # 2. defasagem negativa
    negativas = sorted({numero[d["para"]] for d in pl["dependencias"] if d["defasagem"] < 0})
    checagens.append(_checagem(
        "defasagem_negativa", "Sem defasagem negativa", False, bool(negativas),
        f"Sucessoras que começam antes da predecessora acabar: {', '.join(negativas)}." if negativas else
        "Nenhuma ligação com defasagem negativa.",
        "Troque a defasagem negativa por uma ligação início-início (II) com defasagem positiva: fica mais claro o que "
        "precisa estar pronto para a próxima começar.", negativas))
    # 3. duração digitada longe da mão de obra
    produtividade = _produtividade(cfg)
    digitadas = []
    for t in tarefas:
        b = brutas[t["id"]]
        if b["tipo"] == "tarefa" and b["horas"] and Decimal(b["horas"]) > 0:
            calculada = _duracao(Decimal(b["horas"]), b["equipe"], horas_dia, produtividade)
            if abs(b["duracao"] - calculada) >= 2 and abs(b["duracao"] - calculada) > calculada * Decimal("0.2"):
                digitadas.append(t["numero"])
    checagens.append(_checagem(
        "duracao_digitada", "Durações batem com a mão de obra", False, bool(digitadas),
        f"Duração digitada mais de 20% diferente da calculada pelas horas e pela equipe: {', '.join(digitadas)}."
        if digitadas else "As durações estão perto das calculadas pelas horas do orçamento e pela equipe.",
        "Confira a equipe dessas tarefas: com a equipe certa a duração sai das horas do orçamento e a aba Equipe "
        "mostra a gente que você vai mesmo ter na obra.", digitadas))
    # 4. tarefas longas
    longas = [t["numero"] for t in tarefas if t["duracao"] > _TAREFA_LONGA]
    checagens.append(_checagem(
        "longas", "Tarefas de até um mês", False, bool(longas),
        f"Tarefas com mais de {_TAREFA_LONGA} dias úteis: {', '.join(longas)}." if longas else
        f"Nenhuma tarefa passa de {_TAREFA_LONGA} dias úteis.",
        "Quebre por local ou por parte (bloco, pavimento, trecho): fica mais fácil medir o avanço e ligar as frentes.",
        longas))
    # 5. quanto do cronograma é crítico
    pct = Decimal(resumo["pct_criticas"])
    checagens.append(_checagem(
        "criticas", "Folga para absorver imprevistos", False, pct > 60,
        f"{len(criticas)} de {len(tarefas)} tarefas são críticas ({_num(pct, 1)}%)"
        f" e somam {_num(Decimal(resumo['pct_custo_critico']), 1)}% do custo.",
        "Com quase tudo crítico, qualquer atraso atrasa a obra. Veja se alguma tarefa pode correr em paralelo "
        "(ligação início-início) ou se o prazo tem margem para uma folga no fim.",
        [t["numero"] for t in criticas] if pct > 60 else []))
    # 6. itens do orçamento sem tarefa
    livres = pl["nao_programado"]["itens"]
    checagens.append(_checagem(
        "sem_tarefa", "Todo o orçamento está no cronograma", livres > 0, False,
        f"{livres} item(ns) do orçamento sem tarefa (R$ {pl['nao_programado']['meta']} de custo fora do desembolso)."
        if livres else "Todos os itens do orçamento meta estão em alguma tarefa.",
        "Ligue esses itens a uma tarefa no Cronograma (coluna Itens).", []))
    # 7. restrições de data
    estouradas = [numero[a["tarefa_id"]] for a in pl["avisos"] if a.get("tipo") == "limite" and a.get("tarefa_id") in numero]
    presas = [numero[a["tarefa_id"]] for a in pl["avisos"] if a.get("tipo") == "nao_antes" and a.get("tarefa_id") in numero]
    checagens.append(_checagem(
        "restricoes", "Datas fixas sob controle", bool(estouradas), bool(presas),
        (f"Data limite estourada: {', '.join(estouradas)}. " if estouradas else "")
        + (f"A data “não iniciar antes de” e não a lógica define o início de: {', '.join(presas)}." if presas else "")
        or "Nenhuma data fixa estourada ou mandando no início das tarefas.",
        "Data fixa esconde a lógica: use só para entrega de material, liberação do cliente ou nivelamento de equipe.",
        estouradas + presas))
    # 8. equipe
    eq = equipe(con, con_bases, obra_id, "semanal")
    pico, media = Decimal(eq["total"]["equivalente"]), Decimal(eq["total"]["media"])
    desigual = media > 0 and pico > 2 * media
    checagens.append(_checagem(
        "equipe", "Equipe sem picos", False, desigual,
        f"Pico de {_num(pico, 1)} pessoas (equipe equivalente) para uma média de {_num(media, 1)} no prazo."
        if media else "Sem horas de mão de obra no cronograma.",
        "Use Nivelar equipe (aba Equipe): o programa atrasa as tarefas com folga para o pico caber no limite que "
        "você der, e mostra se o prazo muda."))
    # 9. desembolso
    ff = fisico_financeiro(con, obra_id, "mensal")
    meses = [Decimal(x) for x in ff["meta"]["pct"]] if ff.get("meta") and ff["meta"].get("pct") else []
    concentrado = len(meses) >= 3 and max(meses) > 40
    checagens.append(_checagem(
        "desembolso", "Desembolso distribuído", False, concentrado,
        f"Maior mês com {_num(max(meses), 1)}% do custo." if meses else "Sem valores no cronograma.",
        "Mês com mais de 40% do custo pede caixa e compras concentradas: confira o plano de suprimentos e a "
        "medição desse mês."))
    # 10. marcos
    marcos = [t for t in pl["tarefas"] if t["tipo"] == "marco"]
    checagens.append(_checagem(
        "marcos", "Marcos de entrega e medição", False, not marcos,
        f"{len(marcos)} marco(s) no cronograma." if marcos else "O cronograma não tem marcos.",
        ("Cadastre marcos (ordem de serviço, fim da estrutura, entrega) que casem com os eventos de medição do "
         "contrato: são eles que liberam o pagamento e sustentam um pedido de aditivo de prazo.") if publica else
        ("Cadastre marcos (início, fim da estrutura, entrega) que casem com as parcelas combinadas com o cliente: "
         "assim cada cobrança tem uma etapa concluída por trás.")))
    # 11. chuva
    chuva = {int(m) for m in cfg["chuva_meses"]}
    externas = [t["numero"] for t in tarefas if t["externa"] and (
        int(t["inicio"][5:7]) in chuva or int(t["termino"][5:7]) in chuva)]
    checagens.append(_checagem(
        "chuva", "Serviços externos na chuva", False, False,
        f"{len(externas)} tarefa(s) externa(s) no período chuvoso ({', '.join(externas)}): o calendário já reduz o "
        f"rendimento delas para {_num_curto(Decimal(cfg['chuva_fator']) * 100)}%." if externas else
        "Nenhuma tarefa externa no período chuvoso.", "", externas))
    # 12. linha de base
    bases = pl["linhas_base"]
    atual = bases[0] if bases else None
    desatualizada = bool(atual) and (atual["termino"] != prazo["termino"]
                                     or Decimal(atual["valor_venda"]) != Decimal(pl["totais"]["venda"]))
    checagens.append(_checagem(
        "linha_base", "Linha de base salva e em dia", False, not atual or desatualizada,
        "Nenhuma linha de base salva." if not atual else
        (f"A última linha de base ({atual['nome']}) não bate com o cronograma de hoje." if desatualizada else
         f"Última linha de base: {atual['nome']}."),
        ("Salve a linha de base com o cronograma da proposta ou o aprovado na ordem de serviço: é contra ela que a "
         "medição e qualquer aditivo de prazo são conferidos.") if publica else
        ("Salve a linha de base quando o cliente aprovar o cronograma: é contra ela que o avanço da obra é medido.")))
    return {"obra_id": obra_id, "resumo": resumo, "cadeia": cadeia, "tarefas": tarefas, "checagens": checagens}
