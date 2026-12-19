"""Modelos de sequência feitos a partir de uma obra: cada etapa do cronograma vira uma atividade e as ligações entre
tarefas de etapas diferentes viram dependências entre etapas. Serve para gerar a próxima obra do mesmo tipo já
ligada como a HN costuma executar. Mesmo nome e tipologia substitui o modelo anterior.
"""

import json
import re
import sqlite3

from hnobra.dados import obras, planejamento, troca
from hnobra.dados.obras import Invalido, _atualizar, _inserir
from hnobra.nucleo.pacote import chave


def _sem_local(nome: str) -> str:
    """“Alvenaria — Bloco A” → “Alvenaria”: o local é da obra, não do modelo."""
    return re.split(r"\s+—\s+", nome, maxsplit=1)[0].strip()


def salvar(con: sqlite3.Connection, obra_id: str, dados: dict) -> dict:
    obra = obras.obter_obra(con, obra_id)
    nome = str(dados.get("nome") or "").strip()
    if not nome:
        raise Invalido("dê um nome ao modelo (ex.: Casa térrea HN, Reforma de sala comercial)")
    p = planejamento.plano(con, obra_id)
    if not p["tarefas"]:
        raise Invalido("gere o cronograma antes de salvar como modelo")
    por_id = {t["id"]: t for t in p["tarefas"]}

    def etapa(tid: str) -> dict:
        t = por_id[tid]
        while t.get("pai_id"):
            t = por_id[t["pai_id"]]
        return t

    atividades: list[dict] = []
    vistas: set[str] = set()
    for t in p["tarefas"]:
        if t["nivel"] == 0:
            a = _sem_local(t["nome"])
            if chave(a) not in vistas:
                vistas.add(chave(a))
                atividades.append({"nome": a})
    dependencias, pares = [], set()
    for d in p["dependencias"]:
        a, b = _sem_local(etapa(d["de"])["nome"]), _sem_local(etapa(d["para"])["nome"])
        if chave(a) == chave(b) or (chave(a), chave(b)) in pares:
            continue
        pares.add((chave(a), chave(b)))
        dependencias.append({"de": a, "para": b, "tipo": d["tipo"], "defasagem": d["defasagem"]})
    tipologia = str(dados.get("tipologia") or obra["tipologia"])
    campos = {"tipologia": tipologia, "nome": nome, "atividades": json.dumps(atividades, ensure_ascii=False),
              "dependencias": json.dumps(dependencias, ensure_ascii=False)}
    atual = next((m for m in troca.listar_modelos(con) if m["tipologia"] == tipologia and chave(m["nome"]) == chave(nome)), None)
    with con:
        if atual:
            _atualizar(con, "modelo_sequencia", atual["id"], **campos)
            mid = atual["id"]
        else:
            mid = _inserir(con, "modelo_sequencia", **campos)
    return next(m for m in troca.listar_modelos(con) if m["id"] == mid)
