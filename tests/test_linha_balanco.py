"""Linha de balanço: cada serviço repetido por local, para ver o ritmo da obra (pavimento a pavimento)."""
from conftest import ok
from test_fase5 import criar_meta, gerar


def test_linha_de_balanco_por_local(casa):
    cliente, obra, orc = casa
    vazio = ok(cliente.get(f"/api/obras/{obra['id']}/linha-balanco"))
    assert vazio["locais"] == [] and vazio["servicos"] == []
    obra = ok(cliente.put(f"/api/obras/{obra['id']}/locais", json=[{"nome": "Térreo", "tipo": "pavimento"},
                                                                 {"nome": "Superior", "tipo": "pavimento"}]))
    terreo, superior = (l["id"] for l in obra["locais"])
    alvenaria = next(l for l in ok(cliente.get(f"/api/orcamentos/{orc}"))["linhas"] if l.get("origem", {}).get("codigo") == 103328)
    ok(cliente.patch(f"/api/nos/{alvenaria['id']}", json={"quantidades_local": [
        {"local_id": terreo, "quantidade": "100"}, {"local_id": superior, "quantidade": "42.6"}]}))
    criar_meta(cliente, obra)
    p = ok(gerar(cliente, obra, agrupamento="etapa"))
    lb = ok(cliente.get(f"/api/obras/{obra['id']}/linha-balanco"))
    assert [l["nome"] for l in lb["locais"]] == ["Térreo", "Superior"]
    s = lb["servicos"][0]
    assert s["nome"] == "Alvenaria e revestimento"
    assert [t["local_id"] for t in s["trechos"]] == [terreo, superior]
    por_nome = {t["nome"]: t for t in p["tarefas"]}
    assert s["trechos"][0]["inicio"] == por_nome["Alvenaria e revestimento — Térreo"]["inicio"]
    assert s["trechos"][1]["termino"] == por_nome["Alvenaria e revestimento — Superior"]["termino"]
    assert lb["inicio"] <= s["trechos"][0]["inicio"] and lb["termino"] >= s["trechos"][1]["termino"]
