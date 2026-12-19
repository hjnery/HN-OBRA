"""Aprender a produtividade da equipe HN com a obra: tarefas concluídas (avanço 100%) que levaram mais ou menos
dias úteis que o previsto pelas horas da mão de obra viram sugestões de produtividade por composição. A sugestão só
vale depois que o usuário a leva à Base HN (regra 7): aí ela é gravada com origem “medição em obra” e a fonte.
"""
import sqlite3
from datetime import date, timedelta
from decimal import Decimal

from hnobra.dados import base_hn, obras, planejamento
from hnobra.dados.obras import Invalido, _texto
from hnobra.nucleo import aprendizado as regra
from hnobra.nucleo import codigos


def _dias_efetivos(cal, inicio: date, termino: date, externa: bool) -> Decimal:
    total, dia = Decimal(0), inicio
    while dia <= termino:
        total += cal.rendimento(dia, externa) if cal.horas(dia) > 0 else Decimal(0)
        dia += timedelta(days=1)
    return total


def sugestoes(con: sqlite3.Connection, obra_id: str, hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    p = planejamento._Plano(con, obra_id, hoje)
    obra = p.obra
    orc = next((o for o in obra["orcamentos"] if o["tipo"] == "meta"), None) or obra["orcamentos"][0]
    base = orc["base"]
    if base == "SICRO":
        return {"obra_id": obra_id, "base": base, "sugestoes": [], "aviso": "no SICRO a produtividade é a da equipe da composição"}
    vigentes = base_hn.produtividades_vigentes(con, base)
    fator = planejamento._produtividade(p.cfg)
    horas_dia = max(Decimal(h) for h in p.cfg["jornada"])
    meta = p.valores.meta
    origem = {l["id"]: (l.get("origem") or {}) | {"descricao": l.get("descricao") or ""} for l in (meta["linhas"] if meta else [])}
    itens_de: dict[str, list[str]] = {}
    for v in p.vinculos:
        itens_de.setdefault(v["tarefa_id"], []).append(v["item_eap_id"])
    saida = []
    for t in p.folhas:
        a = p.avancos.get(t["id"]) or {}
        if t["tipo"] != "tarefa" or not a.get("termino_real") or not a.get("inicio_real"):
            continue
        if not t["horas"] or Decimal(t["horas"]) <= 0:
            continue
        inicio, termino = a["inicio_real"], a["termino_real"]
        cal = planejamento._calendario(obra, p.cfg, p.proprios, inicio.year)
        dias = _dias_efetivos(cal, inicio, termino, bool(t["externa"]))
        if dias <= 0:
            continue
        rend = regra.rendimento_medido(Decimal(t["horas"]), int(t["equipe"]), horas_dia, fator, dias)
        servicos, vistos = [], set()
        for item_id in itens_de.get(t["id"], []):
            o = origem.get(item_id) or {}
            codigo = o.get("codigo")
            if o.get("tipo") != "COMPOSICAO" or codigo in vistos:
                continue
            vistos.add(codigo)
            # item ainda na composição oficial: as horas da tarefa são as da base (100%) × o fator da obra. Item já
            # trocado pela composição HN produtiva não chega aqui (a origem deixa de ser COMPOSICAO).
            sugerida = regra.produtividade_sugerida(Decimal(100), fator, rend)
            na_base = vigentes.get(codigo)
            servicos.append({"codigo": codigo, "codigo_texto": codigos.texto(base, codigo),
                             "descricao": o.get("descricao") or "", "atual": _texto(Decimal(100) * fator),
                             "sugerida": _texto(sugerida), "base_hn": na_base["produtividade"] if na_base else None,
                             "levada": bool(na_base and na_base["origem"] == "medicao"
                                            and Decimal(na_base["produtividade"]) == sugerida
                                            and obra["nome"] in str(na_base.get("fonte")))})
        if not servicos:
            continue
        previstos = Decimal(t["horas"]) / (fator * int(t["equipe"]) * horas_dia)
        saida.append({"tarefa_id": t["id"], "numero": t["numero"], "nome": t["nome"], "equipe": t["equipe"],
                      "inicio_real": inicio.isoformat(), "termino_real": termino.isoformat(),
                      "dias_previstos": _texto(previstos.quantize(Decimal("0.1"))), "dias_reais": _texto(dias.quantize(Decimal("0.1"))),
                      "rendimento": _texto((rend * 100).quantize(Decimal(1))), "servicos": servicos})
    return {"obra_id": obra_id, "base": base, "fator_obra": _texto(fator), "sugestoes": saida}


def levar_a_base(con: sqlite3.Connection, con_bases: sqlite3.Connection, obra_id: str, dados: dict,
                 hoje: date | None = None) -> list[dict]:
    """Grava na Base HN as produtividades escolhidas pelo usuário (aprovadas por ele, com a obra como fonte)."""
    hoje = hoje or date.today()
    escolhidos = dados.get("servicos")
    if not isinstance(escolhidos, list) or not escolhidos:
        raise Invalido("escolha pelo menos um serviço para levar à Base HN")
    atuais = {(s["codigo"], x["tarefa_id"]): (s, x) for x in sugestoes(con, obra_id, hoje)["sugestoes"] for s in x["servicos"]}
    obra = obras.obter_obra(con, obra_id)
    base = sugestoes(con, obra_id, hoje)["base"]
    gravados = []
    for e in escolhidos:
        par = atuais.get((e.get("codigo"), e.get("tarefa_id")))
        if not par:
            raise Invalido("a sugestão mudou (medição nova ou corrigida); recarregue a tela")
        s, x = par
        valor = e.get("produtividade") or s["sugerida"]
        gravados.append(base_hn.salvar_produtividade(con, con_bases, {
            "base": base, "codigo": s["codigo"], "produtividade": valor, "origem": "medicao",
            "situacao": "aprovado", "data": hoje.isoformat(),
            "fonte": {"obra": obra["nome"], "observacao": f"{x['numero']} {x['nome']}: {x['dias_reais']} dias reais para "
                      f"{x['dias_previstos']} previstos (equipe de {x['equipe']}), de {x['inicio_real']} a {x['termino_real']}"}}, hoje))
    return gravados
