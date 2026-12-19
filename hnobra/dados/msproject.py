"""MS Project: cronograma em XML do Project (MSPDI), que o MS Project abre direto (Arquivo › Abrir › XML).

Exportar leva tarefas, hierarquia, durações, datas, restrição “não antes de” e ligações (TI, II, TT, IT com
defasagem em dias úteis ou corridos). Importar cria o cronograma a partir do arquivo e liga às tarefas os itens do
orçamento meta de mesmo nome (item ou etapa). Arquivo que não é do Project, ou sem tarefas, é recusado inteiro.
"""

import math
import re
import sqlite3
import xml.etree.ElementTree as ET
from datetime import date
from decimal import Decimal
from xml.sax.saxutils import escape

from hnobra.dados import bases, obras, planejamento
from hnobra.dados.obras import Invalido, _excluir, _inserir, _linhas, _texto

NS = "http://schemas.microsoft.com/project"
PARA_PROJECT = {"TT": 0, "TI": 1, "IT": 2, "II": 3}     # tipos de ligação do Project: FF, FS, SF, SS
DO_PROJECT = {v: k for k, v in PARA_PROJECT.items()}
LAG_DIAS_UTEIS, LAG_DIAS_CORRIDOS = 7, 8
MINUTOS_CORRIDOS_DIA = 1440


def _horas_dia(cfg: dict) -> Decimal:
    return max(Decimal(h) for h in cfg["jornada"])


def _duracao(dias: int, horas_dia: Decimal) -> str:
    return f"PT{_texto(Decimal(dias) * horas_dia)}H0M0S"


def exportar(con: sqlite3.Connection, obra_id: str) -> bytes:
    obra = obras.obter_obra(con, obra_id)
    p = planejamento.plano(con, obra_id)
    if not p["tarefas"]:
        raise Invalido("esta obra ainda não tem cronograma para exportar")
    cfg = planejamento._config(con, obra_id) or planejamento._config_padrao(con, obra)
    horas = _horas_dia(cfg)
    minutos = int(horas * 60)
    uid = {t["id"]: i for i, t in enumerate(p["tarefas"], start=1)}
    preds: dict[str, list[dict]] = {}
    for d in p["dependencias"]:
        preds.setdefault(d["para"], []).append(d)
    inicio = (p["prazo"] or {}).get("inicio") or p["inicio"]
    x = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>', f'<Project xmlns="{NS}">',
         f"<Name>{escape(obra['nome'])}</Name>", f"<Title>{escape(obra['nome'])}</Title>",
         "<Company>HN Engenharia</Company>", f"<StartDate>{inicio}T08:00:00</StartDate>",
         "<ScheduleFromStart>1</ScheduleFromStart>", f"<MinutesPerDay>{minutos}</MinutesPerDay>",
         f"<MinutesPerWeek>{int(sum(Decimal(h) for h in cfg['jornada']) * 60)}</MinutesPerWeek>",
         "<DaysPerMonth>20</DaysPerMonth>", "<DurationFormat>7</DurationFormat>", "<CalendarUID>1</CalendarUID>",
         "<Calendars><Calendar><UID>1</UID><Name>Obra</Name><IsBaseCalendar>1</IsBaseCalendar><WeekDays>"]
    for i, h in enumerate(cfg["jornada"]):          # jornada de segunda a domingo; no Project 1 = domingo
        dia = (i + 1) % 7 + 1
        h = Decimal(h)
        if h > 0:
            fim = 8 * 60 + int(h * 60) + (60 if h > 4 else 0)   # almoço de 1 h nos dias com mais de 4 h
            x.append(f"<WeekDay><DayType>{dia}</DayType><DayWorking>1</DayWorking><WorkingTimes><WorkingTime>"
                     f"<FromTime>08:00:00</FromTime><ToTime>{fim // 60:02d}:{fim % 60:02d}:00</ToTime>"
                     "</WorkingTime></WorkingTimes></WeekDay>")
        else:
            x.append(f"<WeekDay><DayType>{dia}</DayType><DayWorking>0</DayWorking></WeekDay>")
    x.append("</WeekDays></Calendar></Calendars><Tasks>")
    x.append(f"<Task><UID>0</UID><ID>0</ID><Name>{escape(obra['nome'])}</Name><OutlineLevel>0</OutlineLevel>"
             "<Summary>1</Summary></Task>")
    for t in p["tarefas"]:
        resumo, marco = t["tipo"] == "resumo", t["tipo"] == "marco"
        partes = [f"<UID>{uid[t['id']]}</UID>", f"<ID>{uid[t['id']]}</ID>", f"<Name>{escape(t['nome'])}</Name>",
                  f"<OutlineNumber>{t['numero']}</OutlineNumber>", f"<OutlineLevel>{t['nivel'] + 1}</OutlineLevel>",
                  f"<Summary>{int(resumo)}</Summary>", f"<Milestone>{int(marco)}</Milestone>", "<Manual>0</Manual>"]
        if t["inicio"]:
            partes += [f"<Start>{t['inicio']}T08:00:00</Start>", f"<Finish>{t['termino']}T17:00:00</Finish>"]
        partes += [f"<Duration>{_duracao(0 if marco else t['duracao'], horas)}</Duration>", "<DurationFormat>7</DurationFormat>"]
        if t.get("nao_antes") and not resumo:
            partes += ["<ConstraintType>4</ConstraintType>", f"<ConstraintDate>{t['nao_antes']}T08:00:00</ConstraintDate>"]
        for d in preds.get(t["id"], []):
            dia = MINUTOS_CORRIDOS_DIA if d["corridos"] else minutos
            partes.append(f"<PredecessorLink><PredecessorUID>{uid[d['de']]}</PredecessorUID>"
                          f"<Type>{PARA_PROJECT[d['tipo']]}</Type><CrossProject>0</CrossProject>"
                          f"<LinkLag>{d['defasagem'] * dia * 10}</LinkLag>"
                          f"<LagFormat>{LAG_DIAS_CORRIDOS if d['corridos'] else LAG_DIAS_UTEIS}</LagFormat></PredecessorLink>")
        x.append("<Task>" + "".join(partes) + "</Task>")
    x.append("</Tasks></Project>")
    return "".join(x).encode("utf-8")


# ---------------------------------------------------------------- importar

def _horas(texto: str | None) -> Decimal:
    """Duração do Project (PT40H0M0S, P2DT4H0M0S) em horas."""
    m = re.fullmatch(r"P(?:(\d+(?:\.\d+)?)D)?(?:T(?:(\d+(?:\.\d+)?)H)?(?:(\d+(?:\.\d+)?)M)?(?:(\d+(?:\.\d+)?)S)?)?",
                     (texto or "").strip())
    if not m:
        return Decimal(0)
    d, h, mi, s = (Decimal(g) if g else Decimal(0) for g in m.groups())
    return d * 24 + h + mi / 60 + s / 3600


def _ler(conteudo: bytes) -> ET.Element:
    cabeca = conteudo[:2048].upper()
    if b"<!DOCTYPE" in cabeca or b"<!ENTITY" in conteudo.upper():
        raise Invalido("arquivo XML com declarações (DOCTYPE/ENTITY) não é aceito; salve de novo pelo MS Project")
    try:
        raiz = ET.fromstring(conteudo)
    except ET.ParseError:
        raise Invalido("não é um XML válido: no MS Project use Arquivo › Salvar como › XML") from None
    if raiz.tag != f"{{{NS}}}Project":
        raise Invalido("este XML não é do MS Project (falta o elemento Project do formato MSPDI)")
    return raiz


def importar(con: sqlite3.Connection, obra_id: str, conteudo: bytes, substituir: bool = False) -> dict:
    obra = obras.obter_obra(con, obra_id)
    if planejamento._tarefas(con, obra_id) and not substituir:
        raise Invalido("esta obra já tem cronograma; confirme substituir o cronograma atual pelo do arquivo")
    raiz = _ler(conteudo)
    n = {"p": NS}

    def txt(el, campo):
        return (el.findtext(f"p:{campo}", namespaces=n) or "").strip()

    minutos = int(txt(raiz, "MinutesPerDay") or 480)
    horas_dia = Decimal(minutos) / 60
    inicio = txt(raiz, "StartDate")[:10]
    lidas = []
    for el in raiz.findall("p:Tasks/p:Task", n):
        nivel = int(txt(el, "OutlineLevel") or 0)
        nome = txt(el, "Name")
        if nivel < 1 or not nome or txt(el, "IsNull") == "1":
            continue
        resumo, marco = txt(el, "Summary") == "1", txt(el, "Milestone") == "1"
        dias = 0 if (marco or resumo) else max(1, math.ceil(_horas(txt(el, "Duration")) / horas_dia))
        nao_antes = txt(el, "ConstraintDate")[:10] if txt(el, "ConstraintType") == "4" else None
        lidas.append({"uid": txt(el, "UID"), "nivel": nivel, "nome": nome[:300],
                      "tipo": "resumo" if resumo else ("marco" if marco else "tarefa"), "duracao": dias,
                      "nao_antes": nao_antes or None,
                      "preds": [(txt(l, "PredecessorUID"), int(txt(l, "Type") or 1), int(txt(l, "LinkLag") or 0),
                                 int(txt(l, "LagFormat") or 7)) for l in el.findall("p:PredecessorLink", n)]})
    if not any(t["tipo"] != "resumo" for t in lidas):
        raise Invalido("o arquivo não tem nenhuma tarefa")
    try:
        inicio_data = date.fromisoformat(inicio) if inicio else None
    except ValueError:
        raise Invalido(f"data de início do projeto inválida: {inicio}") from None
    inicio_data = inicio_data or min((date.fromisoformat(t["nao_antes"]) for t in lidas if t["nao_antes"]),
                                     default=date.today())

    # pais pela hierarquia (nível) e folhas de cada resumo, para as ligações que o Project faz em resumos
    pai: dict[str, str | None] = {}
    pilha: list[dict] = []
    for t in lidas:
        while pilha and pilha[-1]["nivel"] >= t["nivel"]:
            pilha.pop()
        pai[t["uid"]] = pilha[-1]["uid"] if pilha else None
        pilha.append(t)
    por_uid = {t["uid"]: t for t in lidas}
    filhos: dict[str | None, list[str]] = {}
    for t in lidas:
        filhos.setdefault(pai[t["uid"]], []).append(t["uid"])

    def folhas(uid: str) -> list[str]:
        if por_uid[uid]["tipo"] != "resumo":
            return [uid]
        return [f for c in filhos.get(uid, []) for f in folhas(c)]

    ligacoes = []
    for t in lidas:
        for p_uid, tipo_p, lag, formato in t["preds"]:
            if p_uid not in por_uid or tipo_p not in DO_PROJECT:
                continue
            tipo = DO_PROJECT[tipo_p]
            corridos = formato % 2 == 0 and formato >= 4      # formatos “decorridos” do Project são os pares
            dia = MINUTOS_CORRIDOS_DIA if corridos else minutos
            defasagem = round(lag / (dia * 10))
            origem, destino = folhas(p_uid), folhas(t["uid"])
            if not origem or not destino:
                continue
            de = origem[0] if tipo in ("II", "IT") else origem[-1]
            para = destino[-1] if tipo in ("TT", "IT") else destino[0]
            if de != para:
                ligacoes.append((de, para, tipo, defasagem, int(corridos)))

    # itens do meta pelo nome: o item, ou todos os itens de uma etapa de mesmo nome
    ids = {o["tipo"]: o["id"] for o in obra["orcamentos"]}
    nos = _linhas(con, "SELECT id, pai_id, tipo, descricao FROM item_eap WHERE orcamento_id=? AND excluido_em IS NULL",
                  ids.get("meta") or "") if ids.get("meta") else []
    sob: dict[str | None, list[dict]] = {}
    for x in nos:
        sob.setdefault(x["pai_id"], []).append(x)

    def itens_de(no: dict) -> list[str]:
        if no["tipo"] == "item":
            return [no["id"]]
        return [i for f in sob.get(no["id"], []) for i in itens_de(f)]

    por_nome: dict[str, dict] = {}
    for x in nos:
        por_nome.setdefault(bases.normalizar(x["descricao"]), x)

    cfg = (planejamento._config(con, obra_id) or planejamento._config_padrao(con, obra)) | {"inicio": inicio_data.isoformat(),
                                                                                             "status_em": None}
    novo: dict[str, str] = {}
    usados: set[str] = set()
    with con:
        for tabela in ("tarefa", "tarefa_item", "dependencia"):
            _excluir(con, tabela, "obra_id=?", obra_id)
        planejamento._gravar_config(con, obra_id, cfg)
        ordem: dict[str | None, int] = {}
        for t in lidas:
            p = novo.get(pai[t["uid"]]) if pai[t["uid"]] else None
            ordem[p] = ordem.get(p, 0) + 1
            novo[t["uid"]] = _inserir(con, "tarefa", obra_id=obra_id, pai_id=p, ordem=ordem[p], tipo=t["tipo"],
                                      nome=t["nome"], duracao=t["duracao"], equipe=1, externa=0, curva="linear",
                                      nao_antes=t["nao_antes"])
            if t["tipo"] == "tarefa":
                no = por_nome.get(bases.normalizar(t["nome"]))
                for item in (itens_de(no) if no else []):
                    if item not in usados:
                        usados.add(item)
                        _inserir(con, "tarefa_item", obra_id=obra_id, tarefa_id=novo[t["uid"]], item_eap_id=item, fracao="1")
        vistos = set()
        for de, para, tipo, defasagem, corridos in ligacoes:
            if (de, para) in vistos:
                continue
            vistos.add((de, para))
            _inserir(con, "dependencia", obra_id=obra_id, predecessora_id=novo[de], sucessora_id=novo[para], tipo=tipo,
                     defasagem=defasagem, corridos=corridos)
        try:
            resposta = planejamento.plano(con, obra_id)
        except Invalido as e:
            con.rollback()
            raise Invalido(f"o cronograma do arquivo não fecha: {e}") from None
    return resposta
