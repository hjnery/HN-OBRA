"""Planejamento de curto prazo: plano das próximas semanas com as restrições de cada tarefa, plano da semana com os
compromissos da equipe e o PPC, e a planilha do encarregado (vai em branco, volta preenchida e vira medição).

As datas das tarefas vêm do cronograma atual (já refeito a partir da última medição, se houver). Contratação
prevista ainda não feita vira restrição automática da tarefa; compras de material com prazo no período aparecem
numa lista à parte, porque um material atende várias tarefas.
"""

import io
import sqlite3
from datetime import date, timedelta
from decimal import Decimal

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from hnobra.dados import acompanhamento, obras, planejamento, suprimentos
from hnobra.dados.obras import Invalido, _atualizar, _excluir, _inserir, _linha, _linhas, _texto
from hnobra.nucleo import curto_prazo as regra

TIPOS = {"material": "Material", "mao_obra": "Mão de obra", "equipamento": "Equipamento", "projeto": "Projeto / definição",
         "cliente": "Liberação do cliente ou fiscalização", "contratacao": "Contratação", "anterior": "Serviço anterior",
         "outro": "Outro"}
MOTIVOS = {"material": "Falta de material", "mao_obra": "Falta de mão de obra", "equipamento": "Equipamento",
           "projeto": "Projeto / definição", "cliente": "Cliente ou fiscalização", "chuva": "Chuva",
           "anterior": "Serviço anterior atrasou", "retrabalho": "Retrabalho", "planejamento": "Meta mal dimensionada",
           "outro": "Outro"}
SEMANAS_PADRAO = 6
ABA = "Semana"
CABECALHO = ["Código", "Item", "Serviço", "Meta (%)", "Feito (%)", "Cumpriu? (S/N)", "Motivo se não cumpriu", "Observação"]
LINHA_CAB = 5


def _br(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _folhas(pl: dict) -> list[dict]:
    return [t for t in pl["tarefas"] if t["tipo"] != "resumo"]


def _ancestrais(t: dict, por_id: dict) -> set[str]:
    out, pai = set(), t.get("pai_id")
    while pai and pai not in out:
        out.add(pai)
        pai = por_id.get(pai, {}).get("pai_id")
    return out


# ---------------------------------------------------------------- restrições

def criar_restricao(con: sqlite3.Connection, obra_id: str, dados: dict) -> dict:
    obras.obter_obra(con, obra_id)
    tarefa_id = dados.get("tarefa_id")
    if not _linhas(con, "SELECT id FROM tarefa WHERE id=? AND obra_id=? AND excluido_em IS NULL", tarefa_id, obra_id):
        raise Invalido("tarefa da restrição não encontrada nesta obra")
    campos = _campos_restricao(dados)
    with con:
        rid = _inserir(con, "restricao", obra_id=obra_id, tarefa_id=tarefa_id, **campos)
    return {"id": rid}


def _campos_restricao(dados: dict, atual: dict | None = None) -> dict:
    atual = atual or {}
    tipo = dados.get("tipo", atual.get("tipo")) or "outro"
    if tipo not in TIPOS:
        raise Invalido(f"tipo da restrição: use um de {', '.join(TIPOS.values())}")
    descricao = str(dados.get("descricao", atual.get("descricao")) or "").strip()
    if not descricao:
        raise Invalido("descreva a restrição (ex.: aço da fundação entregue, projeto elétrico aprovado)")
    prazo = dados.get("prazo", atual.get("prazo"))
    prazo = planejamento._data(prazo, "prazo da restrição").isoformat() if prazo else None
    resolvida = dados.get("resolvida_em", atual.get("resolvida_em"))
    resolvida = planejamento._data(resolvida, "data em que foi resolvida").isoformat() if resolvida else None
    return {"tipo": tipo, "descricao": descricao, "prazo": prazo, "resolvida_em": resolvida,
            "responsavel": str(dados.get("responsavel", atual.get("responsavel")) or "").strip() or None}


def atualizar_restricao(con: sqlite3.Connection, restricao_id: str, dados: dict) -> dict:
    atual = _linha(con, "SELECT * FROM restricao WHERE id=? AND excluido_em IS NULL", restricao_id)
    with con:
        _atualizar(con, "restricao", restricao_id, **_campos_restricao(dados, dict(atual)))
    return {"id": restricao_id, "obra_id": atual["obra_id"]}


def excluir_restricao(con: sqlite3.Connection, restricao_id: str) -> str:
    atual = _linha(con, "SELECT obra_id FROM restricao WHERE id=? AND excluido_em IS NULL", restricao_id)
    with con:
        _excluir(con, "restricao", "id=?", restricao_id)
    return atual["obra_id"]


# ---------------------------------------------------------------- plano das próximas semanas

def lookahead(con: sqlite3.Connection, con_bases: sqlite3.Connection, obra_id: str, inicio: date | None = None,
              quantas: int = SEMANAS_PADRAO, hoje: date | None = None) -> dict:
    """Tarefas não concluídas que acontecem nas próximas semanas, com as restrições e a prontidão de cada uma."""
    hoje = hoje or date.today()
    if not 1 <= quantas <= 12:
        raise Invalido("o plano de curto prazo vai de 1 a 12 semanas")
    pl = planejamento.plano(con, obra_id)
    inicio = inicio or hoje
    semanas = regra.semanas(inicio, quantas)
    ini, fim = semanas[0][0].isoformat(), semanas[-1][1].isoformat()
    avancos = planejamento.avancos_ate(con, obra_id, max(hoje, semanas[-1][1]))
    por_id = {t["id"]: t for t in pl["tarefas"]}
    manuais: dict[str, list] = {}
    for r in _linhas(con, "SELECT * FROM restricao WHERE obra_id=? AND excluido_em IS NULL ORDER BY criado_em", obra_id):
        manuais.setdefault(r["tarefa_id"], []).append(
            {"id": r["id"], "tipo": r["tipo"], "tipo_nome": TIPOS[r["tipo"]], "descricao": r["descricao"],
             "responsavel": r["responsavel"], "prazo": r["prazo"], "resolvida_em": r["resolvida_em"], "automatica": False})
    sup = suprimentos.plano(con, con_bases, obra_id, hoje) if pl["tarefas"] else {"contratacoes": [], "agenda": []}
    contratos = [c for c in sup["contratacoes"] if c["situacao"] == "a_contratar" and c["tarefa_id"]]

    linhas = []
    for t in _folhas(pl):
        if not t["inicio"] or t["inicio"] > fim or t["termino"] < ini:
            continue
        real = avancos.get(t["id"], {}).get("percentual", Decimal(0))
        if real >= 100:
            continue
        acima = _ancestrais(t, por_id) | {t["id"]}
        auto = [{"id": None, "tipo": "contratacao", "tipo_nome": TIPOS["contratacao"],
                 "descricao": f"Contratar {c['servico']}" + (f" até {_br(date.fromisoformat(c['contratar_em']))}"
                                                            if c["contratar_em"] else ""),
                 "responsavel": None, "prazo": c["contratar_em"], "resolvida_em": None, "automatica": True}
                for c in contratos if c["tarefa_id"] in acima]
        restricoes = auto + manuais.get(t["id"], [])
        linhas.append({"id": t["id"], "numero": t["numero"], "nome": t["nome"], "inicio": t["inicio"],
                       "termino": t["termino"], "critica": bool(t.get("critica")), "real": _texto(real),
                       "ativa": [t["inicio"] <= b.isoformat() and t["termino"] >= a.isoformat() for a, b in semanas],
                       "restricoes": restricoes, "prontidao": regra.prontidao(restricoes, hoje)})
    compras = [a for a in sup["agenda"] if a["tipo"] == "pedido" and a["na_obra"] <= fim]
    abertas = sum(1 for l in linhas for r in l["restricoes"] if not r["resolvida_em"])
    return {"obra_id": obra_id, "hoje": hoje.isoformat(),
            "semanas": [{"inicio": a.isoformat(), "fim": b.isoformat()} for a, b in semanas],
            "tarefas": linhas, "compras": compras, "tipos": TIPOS,
            "resumo": {"tarefas": len(linhas), "prontas": sum(1 for l in linhas if l["prontidao"] == "pronta"),
                       "restricoes_abertas": abertas,
                       "vencidas": sum(1 for l in linhas if l["prontidao"] == "vencida"),
                       "compras_atrasadas": sum(1 for c in compras if c["prazo"] == "atrasado")}}


# ---------------------------------------------------------------- plano da semana e PPC

def _semana(valor) -> date:
    return regra.segunda(planejamento._data(valor, "semana"))


def _compromissos(con: sqlite3.Connection, obra_id: str, semana: date) -> list[dict]:
    return [dict(r) for r in _linhas(con, "SELECT * FROM compromisso WHERE obra_id=? AND semana=? AND excluido_em IS NULL "
                                          "ORDER BY criado_em", obra_id, semana.isoformat())]


def semana(con: sqlite3.Connection, obra_id: str, valor, hoje: date | None = None) -> dict:
    """Compromissos da semana, o PPC dela e as sugestões: tarefas do período com a meta que o cronograma prevê."""
    obras.obter_obra(con, obra_id)
    seg = _semana(valor)
    dom = seg + timedelta(days=6)
    p = planejamento._Plano(con, obra_id)
    pl = planejamento.plano(con, obra_id)
    por_id = {t["id"]: t for t in pl["tarefas"]}
    avancos = planejamento.avancos_ate(con, obra_id, dom)
    lista = []
    for c in _compromissos(con, obra_id, seg):
        t = por_id.get(c["tarefa_id"], {})
        lista.append({"id": c["id"], "tarefa_id": c["tarefa_id"], "numero": t.get("numero"), "nome": t.get("nome"),
                      "descricao": c["descricao"], "responsavel": c["responsavel"], "meta": c["meta"],
                      "real": _texto(avancos.get(c["tarefa_id"], {}).get("percentual", Decimal(0))),
                      "concluido": None if c["concluido"] is None else bool(c["concluido"]),
                      "motivo": c["motivo"], "motivo_nome": MOTIVOS.get(c["motivo"]), "observacao": c["observacao"]})
    ja = {c["tarefa_id"] for c in lista}
    sugestoes = []
    if p.cpm:
        for t in p.folhas:
            d = p.datas(t)
            if t["id"] in ja or d["inicio"] > dom or d["termino"] < seg:
                continue
            real = avancos.get(t["id"], {}).get("percentual", Decimal(0))
            dias, pesos = p.distribuicao(t)
            meta = regra.meta_ate(dias, pesos, dom)
            if real >= 100 or meta <= real:
                continue
            sugestoes.append({"tarefa_id": t["id"], "numero": por_id[t["id"]]["numero"], "nome": t["nome"],
                              "meta": _texto(meta), "real": _texto(real)})
        sugestoes.sort(key=lambda s: [int(x) for x in s["numero"].split(".") if x.isdigit()])
    valor_ppc = regra.ppc([c["concluido"] for c in lista])
    return {"obra_id": obra_id, "semana": seg.isoformat(), "fim": dom.isoformat(), "compromissos": lista,
            "ppc": _texto(valor_ppc) if valor_ppc is not None else None, "estado": regra.situacao_ppc(valor_ppc),
            "sugestoes": sugestoes, "motivos": MOTIVOS}


def adicionar_compromissos(con: sqlite3.Connection, obra_id: str, dados: dict) -> dict:
    seg = _semana(dados.get("semana"))
    itens = dados.get("compromissos")
    if not isinstance(itens, list) or not itens:
        raise Invalido("escolha pelo menos um serviço para a semana")
    ja = {c["tarefa_id"] for c in _compromissos(con, obra_id, seg)}
    pl = planejamento.plano(con, obra_id)
    folhas = {t["id"]: t for t in _folhas(pl)}
    novos = []
    for i in itens:
        t = folhas.get(i.get("tarefa_id"))
        if not t:
            raise Invalido("tarefa não encontrada neste cronograma (resumos não entram no plano da semana)")
        if t["id"] in ja:
            raise Invalido(f"{t['numero']} {t['nome']} já está no plano desta semana")
        ja.add(t["id"])
        meta = obras._decimal(i.get("meta"), f"meta de {t['numero']}")
        if not 0 < meta <= 100:
            raise Invalido(f"meta de {t['numero']}: entre 0 e 100% acumulado")
        novos.append({"tarefa_id": t["id"], "meta": _texto(meta),
                      "descricao": str(i.get("descricao") or "").strip() or None,
                      "responsavel": str(i.get("responsavel") or "").strip() or None})
    with con:
        for n in novos:
            _inserir(con, "compromisso", obra_id=obra_id, semana=seg.isoformat(), **n)
    return semana(con, obra_id, seg)


def _data_do_fechamento(seg: date, hoje: date) -> date:
    dom = seg + timedelta(days=6)
    return dom if hoje > dom or hoje < seg else hoje


def _validar_fechamento(c: dict, concluido, motivo, percentual) -> tuple[bool, str | None, Decimal | None]:
    if concluido is None:
        return None, None, None
    concluido = bool(concluido)
    if not concluido and motivo not in MOTIVOS:
        raise Invalido("diga por que não cumpriu: " + ", ".join(MOTIVOS.values()))
    if percentual not in (None, ""):
        pct = obras._decimal(percentual, "feito (%)")
        if not 0 <= pct <= 100:
            raise Invalido("feito (%): entre 0 e 100")
    else:
        pct = Decimal(c["meta"]) if concluido else None
    return concluido, (None if concluido else motivo), pct


def fechar_compromisso(con: sqlite3.Connection, compromisso_id: str, dados: dict, hoje: date | None = None) -> dict:
    """Cumpriu ou não; sem cumprir, o motivo é obrigatório. O feito (%) entra como medição no acompanhamento
    (cumprido sem número: a meta)."""
    c = dict(_linha(con, "SELECT * FROM compromisso WHERE id=? AND excluido_em IS NULL", compromisso_id))
    concluido, motivo, pct = _validar_fechamento(c, dados.get("concluido"), dados.get("motivo"), dados.get("percentual"))
    seg = date.fromisoformat(c["semana"])
    if pct is not None:
        dia = planejamento._data(dados["data"], "data") if dados.get("data") else _data_do_fechamento(seg, hoje or date.today())
        acompanhamento.lancar_avanco(con, c["obra_id"], {"data": dia.isoformat(),
                                                        "avancos": [{"tarefa_id": c["tarefa_id"], "percentual": _texto(pct)}]})
    with con:
        _atualizar(con, "compromisso", compromisso_id, concluido=None if concluido is None else int(concluido),
                   motivo=motivo, observacao=str(dados.get("observacao", c["observacao"]) or "").strip() or None)
    return semana(con, c["obra_id"], seg)


def excluir_compromisso(con: sqlite3.Connection, compromisso_id: str) -> dict:
    c = _linha(con, "SELECT obra_id, semana FROM compromisso WHERE id=? AND excluido_em IS NULL", compromisso_id)
    with con:
        _excluir(con, "compromisso", "id=?", compromisso_id)
    return semana(con, c["obra_id"], c["semana"])


def historico(con: sqlite3.Connection, obra_id: str) -> dict:
    """PPC de cada semana fechada e os motivos de não cumprir, do mais frequente ao menos."""
    obras.obter_obra(con, obra_id)
    linhas = _linhas(con, "SELECT semana, concluido, motivo FROM compromisso WHERE obra_id=? AND excluido_em IS NULL "
                          "ORDER BY semana", obra_id)
    por_semana: dict[str, list] = {}
    for r in linhas:
        por_semana.setdefault(r["semana"], []).append(r)
    semanas = []
    for s, rs in por_semana.items():
        v = regra.ppc([None if r["concluido"] is None else bool(r["concluido"]) for r in rs])
        semanas.append({"semana": s, "compromissos": len(rs), "fechados": sum(1 for r in rs if r["concluido"] is not None),
                        "ppc": _texto(v) if v is not None else None, "estado": regra.situacao_ppc(v)})
    geral = regra.ppc([None if r["concluido"] is None else bool(r["concluido"]) for r in linhas])
    return {"semanas": semanas, "ppc_geral": _texto(geral) if geral is not None else None,
            "estado": regra.situacao_ppc(geral),
            "motivos": [{"motivo": m, "nome": MOTIVOS[m], "vezes": n} for m, n in regra.motivos([r["motivo"] for r in linhas])]}


# ---------------------------------------------------------------- planilha do encarregado

def planilha(con: sqlite3.Connection, obra_id: str, valor) -> bytes:
    """Planilha da semana para o encarregado preencher na obra: feito (%), cumpriu e motivo."""
    obra = obras.obter_obra(con, obra_id)
    s = semana(con, obra_id, valor)
    if not s["compromissos"]:
        raise Invalido("monte o plano da semana antes de gerar a planilha do encarregado")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = ABA
    seg, dom = date.fromisoformat(s["semana"]), date.fromisoformat(s["fim"])
    ws["A1"] = "HN Engenharia · plano da semana"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = f"Obra: {obra['nome']}"
    ws["A3"] = f"Semana de {_br(seg)} a {_br(dom)}. Preencha só as colunas em amarelo e devolva o arquivo."
    for i, t in enumerate(CABECALHO, start=1):
        c = ws.cell(LINHA_CAB, i, t)
        c.font = Font(bold=True)
        c.alignment = Alignment(wrap_text=True, vertical="center")
    amarelo = PatternFill("solid", fgColor="FFF4C2")
    for n, c in enumerate(s["compromissos"], start=LINHA_CAB + 1):
        servico = c["nome"] + (f" — {c['descricao']}" if c["descricao"] else "")
        valores = [c["id"], c["numero"], servico, float(Decimal(c["meta"])), None, None, None, None]
        for i, v in enumerate(valores, start=1):
            cel = ws.cell(n, i, v)
            if i >= 5:
                cel.fill = amarelo
            if i == 3:
                cel.alignment = Alignment(wrap_text=True)
    fim = LINHA_CAB + len(s["compromissos"])
    sn = DataValidation(type="list", formula1='"S,N"', allow_blank=True)
    mot = DataValidation(type="list", formula1='"' + ",".join(MOTIVOS.values()) + '"', allow_blank=True)
    for v, col in ((sn, "F"), (mot, "G")):
        ws.add_data_validation(v)
        v.add(f"{col}{LINHA_CAB + 1}:{col}{fim}")
    for col, larg in zip("ABCDEFGH", (8, 8, 60, 10, 10, 14, 28, 30)):
        ws.column_dimensions[col].width = larg
    ws.column_dimensions["A"].hidden = True
    meta = wb.create_sheet("_hnobra")
    meta["A1"], meta["B1"] = "obra", obra_id
    meta["A2"], meta["B2"] = "semana", s["semana"]
    meta.sheet_state = "hidden"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def importar_planilha(con: sqlite3.Connection, obra_id: str, conteudo: bytes, hoje: date | None = None) -> dict:
    """Lê a planilha preenchida. Qualquer problema recusa o arquivo inteiro: nada é gravado (regra 6)."""
    try:
        wb = openpyxl.load_workbook(io.BytesIO(conteudo), data_only=True)
    except Exception as e:  # arquivo que não é xlsx
        raise Invalido(f"não consegui abrir a planilha: use o arquivo gerado pelo HN OBRA ({e.__class__.__name__})")
    if ABA not in wb.sheetnames or "_hnobra" not in wb.sheetnames:
        raise Invalido("esta não é a planilha do encarregado gerada pelo HN OBRA (faltam as abas “Semana” e de controle)")
    meta = wb["_hnobra"]
    if meta["B1"].value != obra_id:
        raise Invalido("esta planilha é de outra obra")
    seg = _semana(meta["B2"].value)
    ws = wb[ABA]
    cab = [ws.cell(LINHA_CAB, i).value for i in range(1, len(CABECALHO) + 1)]
    for esperado, achado in zip(CABECALHO, cab):
        if (achado or "").strip() != esperado:
            raise Invalido(f"layout diferente: na linha {LINHA_CAB} esperava a coluna “{esperado}” e achei "
                           f"“{achado or 'vazio'}”. Gere a planilha de novo pelo programa.")
    compromissos = {c["id"]: c for c in _compromissos(con, obra_id, seg)}
    por_nome = {v.lower(): k for k, v in MOTIVOS.items()} | {k: k for k in MOTIVOS}
    fechamentos, avancos = [], []
    for n in range(LINHA_CAB + 1, ws.max_row + 1):
        cid = ws.cell(n, 1).value
        if not cid:
            continue
        c = compromissos.get(cid)
        if not c:
            raise Invalido(f"linha {n}: compromisso que não está no plano desta semana (foi excluído?)")
        feito, cumpriu = ws.cell(n, 5).value, str(ws.cell(n, 6).value or "").strip().upper()
        motivo_txt = str(ws.cell(n, 7).value or "").strip()
        if not cumpriu and feito in (None, ""):
            continue
        if cumpriu not in ("S", "N", ""):
            raise Invalido(f"linha {n}: em “Cumpriu?” use S ou N")
        motivo = por_nome.get(motivo_txt.lower()) if motivo_txt else None
        if motivo_txt and not motivo:
            raise Invalido(f"linha {n}: motivo “{motivo_txt}” não existe; use um da lista")
        concluido = None if not cumpriu else cumpriu == "S"
        try:
            concluido, motivo, pct = _validar_fechamento(c, concluido, motivo, feito)
        except Invalido as e:
            raise Invalido(f"linha {n}: {e}") from None
        if concluido is None and feito not in (None, ""):
            pct = obras._decimal(feito, f"linha {n}, feito (%)")
            if not 0 <= pct <= 100:
                raise Invalido(f"linha {n}: feito (%) entre 0 e 100")
        if pct is not None:
            avancos.append({"tarefa_id": c["tarefa_id"], "percentual": _texto(pct)})
        fechamentos.append((cid, concluido, motivo, str(ws.cell(n, 8).value or "").strip() or None))
    if not fechamentos:
        raise Invalido("a planilha voltou sem nada preenchido")
    if avancos:   # valida tudo antes de gravar; se a medição for recusada, nada é gravado
        acompanhamento.lancar_avanco(con, obra_id, {"data": _data_do_fechamento(seg, hoje or date.today()).isoformat(),
                                                    "avancos": avancos})
    with con:
        for cid, concluido, motivo, obs in fechamentos:
            _atualizar(con, "compromisso", cid, concluido=None if concluido is None else int(concluido),
                       motivo=motivo, observacao=obs)
    return semana(con, obra_id, seg)
