"""Limites e faixas configuráveis (especificação: "faixas de BDI e de alerta" em Configurações).

Curva ABC da casa térrea com limites 50 / 80 em vez de 80 / 95; mercado com verde até 5% e amarelo até 12%:
cimento oficial 1,16; nota fiscal a 1,25 → +7,76% → verde com 10 / 25, amarelo com 5 / 12.
"""

from conftest import ok

PADRAO = {"mercado_ok": "10", "mercado_atencao": "25", "mercado_meses": 6, "abc_a": "80", "abc_b": "95"}


def test_limites_padrao_e_gravacao(cliente):
    assert ok(cliente.get("/api/configuracoes/limites")) == PADRAO
    novo = ok(cliente.put("/api/configuracoes/limites", json={"mercado_ok": "5", "mercado_meses": 3}))
    assert novo == PADRAO | {"mercado_ok": "5", "mercado_meses": 3}
    assert ok(cliente.get("/api/configuracoes/limites")) == novo
    assert ok(cliente.put("/api/configuracoes/limites", json={"padrao": True})) == PADRAO


def test_limite_invalido_e_recusado(cliente):
    for dados, trecho in (({"mercado_ok": "30"}, "menor que o limite amarelo"), ({"abc_a": "96"}, "menor que o limite B"),
                          ({"abc_b": "120"}, "100"), ({"mercado_meses": 0}, "meses"), ({"mercado_ok": "abc"}, "número"),
                          ({"outro": 1}, "outro")):
        r = cliente.put("/api/configuracoes/limites", json=dados)
        assert r.status_code == 422 and trecho in r.json()["detail"], (dados, r.text)
    assert ok(cliente.get("/api/configuracoes/limites")) == PADRAO


def test_curva_abc_usa_os_limites_configurados(casa):
    cliente, _, orc = casa
    antes = ok(cliente.get(f"/api/orcamentos/{orc}/abc"))
    assert antes["limite_a"] == "80" and antes["limite_b"] == "95"
    ok(cliente.put("/api/configuracoes/limites", json={"abc_a": "50", "abc_b": "80"}))
    depois = ok(cliente.get(f"/api/orcamentos/{orc}/abc"))
    assert depois["limite_a"] == "50" and depois["limite_b"] == "80"
    conta = lambda abc, f: sum(1 for l in abc["linhas"] if l["faixa"] == f)  # noqa: E731
    assert conta(depois, "A") <= conta(antes, "A") and conta(depois, "C") > conta(antes, "C")
    # o limite passado na consulta continua valendo sobre o configurado
    assert ok(cliente.get(f"/api/orcamentos/{orc}/abc", params={"limite_a": "80", "limite_b": "95"})) == antes


def test_mercado_usa_os_limites_configurados(casa):
    cliente, _, orc = casa
    ok(cliente.post("/api/mercado/precos", json={"insumo": 1379, "descricao": "Cimento", "unidade": "KG", "preco": "1.25",
                                                 "fonte_tipo": "nf", "data": "2026-12-01", "fornecedor": "Loja",
                                                 "documento": "NF 1"}))
    cimento = lambda: next(l for l in ok(cliente.get(f"/api/orcamentos/{orc}/mercado"))["insumos"] if l["codigo"] == 1379)  # noqa: E731
    assert cimento()["dif_pct"] == "7.76" and cimento()["estado"] == "ok"
    ok(cliente.put("/api/configuracoes/limites", json={"mercado_ok": "5", "mercado_atencao": "12"}))
    m = ok(cliente.get(f"/api/orcamentos/{orc}/mercado"))
    assert m["limite_ok"] == "5" and m["limite_atencao"] == "12" and m["meses"] == 6
    assert cimento()["estado"] == "atencao"
    ok(cliente.put("/api/configuracoes/limites", json={"mercado_ok": "5", "mercado_atencao": "7"}))
    assert cimento()["estado"] == "erro"


def test_faixas_de_bdi_configuraveis(casa):
    cliente, _, orc = casa
    f = ok(cliente.get("/api/configuracoes/faixas-bdi"))
    assert f["edificios"]["lucro"] == ["6.16", "7.40", "8.96"] and f["edificios"]["bdi"] == ["20.34", "22.12", "25.00"]
    assert set(f) == {"edificios", "rodovias", "fornecimento", "proprias"} and f["proprias"] == []
    bdi = ok(cliente.get(f"/api/orcamentos/{orc}"))["bdi"]["geral"]
    assert bdi["lucro"] == "7.40" and all(a["estado"] == "ok" for a in bdi["alertas"])
    # aperta a faixa de lucro: 7,40 passa a ficar fora
    novo = ok(cliente.put("/api/configuracoes/faixas-bdi", json={"edificios": {"lucro": ["5.00", "6.00", "7.00"]}}))
    assert novo["edificios"]["lucro"] == ["5.00", "6.00", "7.00"] and novo["proprias"] == ["edificios.lucro"]
    assert novo["edificios"]["bdi"] == ["20.34", "22.12", "25.00"]
    bdi = ok(cliente.get(f"/api/orcamentos/{orc}"))["bdi"]["geral"]
    lucro = next(a for a in bdi["alertas"] if a["componente"] == "lucro")
    assert lucro["estado"] == "atencao" and lucro["maximo"] == "7.00" and bdi["faixas"]["lucro"] == ["5.00", "6.00", "7.00"]
    r = cliente.put("/api/configuracoes/faixas-bdi", json={"edificios": {"lucro": ["8", "7", "9"]}})
    assert r.status_code == 422 and "ordem crescente" in r.json()["detail"]
    r = cliente.put("/api/configuracoes/faixas-bdi", json={"pontes": {"lucro": ["1", "2", "3"]}})
    assert r.status_code == 422 and "pontes" in r.json()["detail"]
    voltou = ok(cliente.put("/api/configuracoes/faixas-bdi", json={"padrao": True}))
    assert voltou == f
