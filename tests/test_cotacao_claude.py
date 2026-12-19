"""Robô de cotação: o Claude do app pesquisa na internet os insumos que mais pesam e devolve os preços com o link."""

from conftest import ok


def _pedir(cliente, obra):
    return ok(cliente.post(f"/api/obras/{obra['id']}/claude/cotar"))


def _web(codigo, preco="10.00", link="https://loja.exemplo/produto", unidade="KG"):
    return {"codigo": str(codigo), "descricao": "produto achado", "unidade": unidade, "preco": preco,
            "fornecedor": "Loja Exemplo", "cidade": "Teresina", "link": link, "data": "2026-12-18", "observacao": ""}


def test_pedido_de_cotacao_nao_precisa_de_projeto_e_lista_os_insumos_a_e_b(casa):
    cliente, obra, _ = casa
    p = _pedir(cliente, obra)
    assert p["etapa"] == "cotar" and p["situacao"] == "aguardando"
    f = ok(cliente.get("/api/claude/pedidos"))[0]
    assert "COTAR" in f["tarefa"] and f["esquema"]["required"] == ["precos", "observacoes"]
    assert f["insumos"] and {i["faixa"] for i in f["insumos"]} <= {"A", "B"}
    i = f["insumos"][0]
    assert {"codigo", "descricao", "unidade", "preco_orcamento", "quantidade"} <= set(i)


def test_leitura_pela_api_nao_faz_cotacao(casa):
    cliente, obra, _ = casa
    r = cliente.post(f"/api/obras/{obra['id']}/ia/cotar")
    assert r.status_code == 422 and "Pedir ao Claude" in r.json()["detail"]


def test_precos_devolvidos_viram_pesquisa_web_da_obra_e_aparecem_no_mercado(casa):
    cliente, obra, venda = casa
    p = _pedir(cliente, obra)
    insumo = ok(cliente.get("/api/claude/pedidos"))[0]["insumos"][0]
    feito = ok(cliente.post(f"/api/claude/pedidos/{p['id']}/resultado", json={
        "precos": [_web(insumo["codigo"], "11.00", unidade=insumo["unidade"]),
                   _web(insumo["codigo"], "13.00", "https://outra.exemplo/x", insumo["unidade"])],
        "observacoes": ["preços à vista, sem frete"]}))
    assert feito["situacao"] == "concluida" and len(feito["resultado"]["precos"]) == 2
    precos = ok(cliente.get("/api/mercado/precos", params={"insumo": insumo["codigo"]}))
    assert {x["fonte_tipo"] for x in precos} == {"web"} and {x["obra_id"] for x in precos} == {obra["id"]}
    linha = next(l for l in ok(cliente.get(f"/api/orcamentos/{venda}/mercado"))["insumos"] if str(l["codigo"]) == str(insumo["codigo"]))
    assert linha["fontes_web"] == 2 and linha["mediana"] == "12.00" and linha["indicativa"]
    assert {r["link"] for r in linha["referencias"]} == {"https://loja.exemplo/produto", "https://outra.exemplo/x"}


def test_cotacao_fora_da_lista_ou_sem_link_e_recusada_inteira(casa):
    cliente, obra, _ = casa
    p = _pedir(cliente, obra)
    insumo = ok(cliente.get("/api/claude/pedidos"))[0]["insumos"][0]
    for ruim in (_web("999999"), _web(insumo["codigo"], link=""), _web(insumo["codigo"], preco="0"),
                 _web(insumo["codigo"], preco="doze")):
        r = cliente.post(f"/api/claude/pedidos/{p['id']}/resultado", json={"precos": [_web(insumo["codigo"]), ruim],
                                                                         "observacoes": []})
        assert r.status_code == 422, ruim
    assert ok(cliente.get("/api/mercado/precos", params={"insumo": insumo["codigo"]})) == []
    assert ok(cliente.get(f"/api/leituras/{p['id']}"))["situacao"] == "aguardando"
