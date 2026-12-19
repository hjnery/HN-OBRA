"""Linha de balanço: as tarefas que o cronograma repartiu por local (pavimento, bloco, unidade) agrupadas por serviço,
para desenhar o ritmo da obra — cada serviço é uma faixa que sobe de local em local ao longo do tempo. Serviços que
andam mais rápido que o anterior “alcançam” o da frente: é aí que as equipes se atropelam.
"""

import sqlite3

from hnobra.dados import obras, planejamento
from hnobra.dados.modelos import _sem_local


def linha_balanco(con: sqlite3.Connection, obra_id: str) -> dict:
    obra = obras.obter_obra(con, obra_id)
    locais = [{"id": l["id"], "nome": l["nome"]} for l in obra["locais"]]
    p = planejamento.plano(con, obra_id) if planejamento._tarefas(con, obra_id) else {"tarefas": []}
    ordem = {l["id"]: i for i, l in enumerate(locais)}
    servicos: dict[str, dict] = {}
    for t in p["tarefas"]:
        if t["tipo"] == "resumo" or not t.get("local_id") or t["local_id"] not in ordem or not t["inicio"]:
            continue
        nome = _sem_local(t["nome"])
        s = servicos.setdefault(nome, {"nome": nome, "trechos": []})
        s["trechos"].append({"tarefa_id": t["id"], "numero": t["numero"], "local_id": t["local_id"],
                             "inicio": t["inicio"], "termino": t["termino"], "critica": bool(t["critica"])})
    lista = []
    for s in servicos.values():
        s["trechos"].sort(key=lambda x: ordem[x["local_id"]])
        lista.append(s)
    lista.sort(key=lambda s: min(x["inicio"] for x in s["trechos"]))
    usados = {x["local_id"] for s in lista for x in s["trechos"]}
    datas = [x[k] for s in lista for x in s["trechos"] for k in ("inicio", "termino")]
    return {"obra_id": obra_id, "locais": [l for l in locais if l["id"] in usados], "servicos": lista,
            "inicio": min(datas) if datas else None, "termino": max(datas) if datas else None}
