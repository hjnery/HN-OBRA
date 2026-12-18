"""Busca geral (Ctrl+K): obras, itens dos orçamentos e composições/insumos da base da obra."""

from conftest import ok


def test_busca_geral(casa):
    cliente, obra, orc = casa
    r = ok(cliente.get("/api/busca", params={"q": "chapisco"}))
    assert r["obras"] == []
    item = r["itens"][0]
    assert item["obra_id"] == obra["id"] and item["orcamento"] == "venda" and item["codigo"] == "87878"
    assert "CHAPISCO" in item["descricao"] and item["obra"] == "Casa térrea de teste" and item["no_id"]
    assert 87878 in [c["codigo"] for c in r["composicoes"]] and r["base"] == {"base": "SINAPI", "uf": "PI", "regime": "SD", "mes": "2026-11"}
    # sem acento e em qualquer caixa; obra pelo nome ou pelo cliente
    assert [o["id"] for o in ok(cliente.get("/api/busca", params={"q": "TERREA"}))["obras"]] == [obra["id"]]
    assert [o["id"] for o in ok(cliente.get("/api/busca", params={"q": "hn engenharia"}))["obras"]] == [obra["id"]]
    # pelo código: item do orçamento, composição e insumo
    r = ok(cliente.get("/api/busca", params={"q": "1379"}))
    assert [i["codigo"] for i in r["insumos"]] == [1379] and r["composicoes"] == []
    r = ok(cliente.get("/api/busca", params={"q": "87878"}))
    assert r["itens"][0]["codigo"] == "87878" and r["composicoes"][0]["codigo"] == 87878
    # termo curto demais ou sem resultado
    vazio = {"obras": [], "itens": [], "composicoes": [], "insumos": []}
    assert {k: ok(cliente.get("/api/busca", params={"q": "c"}))[k] for k in vazio} == vazio
    assert {k: ok(cliente.get("/api/busca", params={"q": "xyzxyz"}))[k] for k in vazio} == vazio


def test_busca_sem_obra_usa_a_base_mais_recente(cliente):
    r = ok(cliente.get("/api/busca", params={"q": "chapisco"}))
    assert r["itens"] == [] and r["composicoes"] and r["base"]["mes"] == "2026-11"
