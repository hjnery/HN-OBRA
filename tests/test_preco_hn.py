"""Preço HN do serviço: no meta (e na venda de obra privada) o engenheiro informa o custo unitário que considera
correto; o item passa a ter origem HN, com motivo e data, e nenhum recálculo pela base o desfaz."""

from decimal import Decimal as D

from conftest import ok


def _meta(cliente, obra):
    orcs = ok(cliente.post(f"/api/obras/{obra['id']}/meta"))["orcamentos"]
    return next(o["id"] for o in orcs if o["tipo"] == "meta")


def _item(cliente, orc, n=0):
    return [l for l in ok(cliente.get(f"/api/orcamentos/{orc}"))["linhas"] if l["tipo"] == "item"][n]


def test_preco_hn_do_servico_no_meta(casa):
    cliente, obra, venda = casa
    meta = _meta(cliente, obra)
    item = _item(cliente, meta)
    antes = D(item["custo_unitario"])
    orc = ok(cliente.post(f"/api/nos/{item['id']}/preco-hn", json={"custo_unitario": "100.00", "motivo": "empreiteiro de Teresina"}))
    novo = next(l for l in orc["linhas"] if l["id"] == item["id"])
    assert novo["custo_unitario"] == "100.00"
    assert novo["origem"]["preco_hn"]["motivo"] == "empreiteiro de Teresina"
    assert novo["origem"]["preco_hn"]["antes"] == str(antes)
    # repartido na proporção que o serviço tinha (material, mão de obra, equipamento)
    assert D(novo["custo_material"]) + D(novo["custo_mao_obra"]) + D(novo["custo_equipamento"]) == D("100.00")
    if D(item["custo_mao_obra"]):
        assert D(novo["custo_mao_obra"]) > 0
    # a venda não muda
    assert _item(cliente, venda)["custo_unitario"] == item["custo_unitario"]
    assert any(h["campo"] == "custo_unitario" for h in ok(cliente.get(f"/api/orcamentos/{meta}/historico")))


def test_preco_hn_com_partes_e_volta_para_a_base(casa):
    cliente, obra, _ = casa
    meta = _meta(cliente, obra)
    item = _item(cliente, meta)
    orc = ok(cliente.post(f"/api/nos/{item['id']}/preco-hn",
                          json={"material": "30", "mao_obra": "50", "equipamento": "0", "motivo": "cotação"}))
    novo = next(l for l in orc["linhas"] if l["id"] == item["id"])
    assert (novo["custo_material"], novo["custo_mao_obra"], novo["custo_unitario"]) == ("30.00", "50.00", "80.00")
    orc = ok(cliente.post(f"/api/nos/{item['id']}/preco-hn", json={"remover": True}))
    volta = next(l for l in orc["linhas"] if l["id"] == item["id"])
    assert volta["custo_unitario"] == item["custo_unitario"] and "preco_hn" not in volta["origem"]


def test_recalculo_pela_base_nao_desfaz_o_preco_hn(casa):
    cliente, obra, _ = casa
    meta = _meta(cliente, obra)
    item = _item(cliente, meta)
    ok(cliente.post(f"/api/nos/{item['id']}/preco-hn", json={"custo_unitario": "100", "motivo": "x"}))
    # trocar o preço de um insumo recalcula o orçamento inteiro
    ok(cliente.post("/api/mercado/precos", json={"insumo": 1379, "preco": "1.00", "fonte_tipo": "nf", "fornecedor": "A",
                                                  "documento": "1", "data": "2026-11-10", "descricao": "cimento", "unidade": "KG"}))
    ok(cliente.post(f"/api/orcamentos/{meta}/trocas", json={"trocas": [{"insumo": 1379, "fonte": "mercado"}], "aplicar": True}))
    assert _item(cliente, meta)["custo_unitario"] == "100.00"


def test_preco_hn_pede_motivo_e_valor_positivo(casa):
    cliente, obra, _ = casa
    item = _item(cliente, _meta(cliente, obra))
    assert cliente.post(f"/api/nos/{item['id']}/preco-hn", json={"custo_unitario": "100"}).status_code == 422
    assert cliente.post(f"/api/nos/{item['id']}/preco-hn", json={"custo_unitario": "0", "motivo": "x"}).status_code == 422


def test_licitacao_nao_troca_o_preco_oficial_da_venda(cliente):
    obra = ok(cliente.post("/api/obras", json={"nome": "Escola", "cliente": "Prefeitura", "municipio": "Teresina", "uf": "PI",
                                               "tipologia": "comercial", "modo": "licitacao", "base": "SINAPI",
                                               "mes": "2026-11", "regime": "SD"}))
    venda = obra["orcamentos"][0]["id"]
    g = ok(cliente.post(f"/api/orcamentos/{venda}/nos", json={"tipo": "grupo", "descricao": "Etapa"}))
    ok(cliente.post(f"/api/orcamentos/{venda}/nos", json={"tipo": "item", "pai_id": g["novo_id"], "quantidade": "10",
                                                          "origem": {"tipo": "COMPOSICAO", "codigo": 87878}}))
    item = _item(cliente, venda)
    r = cliente.post(f"/api/nos/{item['id']}/preco-hn", json={"custo_unitario": "1", "motivo": "x"})
    assert r.status_code == 422 and "licitação" in r.json()["detail"]


def test_preco_hn_de_insumo_vale_em_todas_as_composicoes_do_meta(casa):
    cliente, obra, venda = casa
    meta = _meta(cliente, obra)
    antes = ok(cliente.get(f"/api/orcamentos/{meta}"))["totais"]["custo_total"]
    sim = ok(cliente.post(f"/api/orcamentos/{meta}/trocas", json={
        "trocas": [{"insumo": 1379, "fonte": "hn", "preco": "0.50", "motivo": "cimento a R$ 25/saco na loja X",
                    "referencias": [{"link": "https://exemplo/cimento", "preco": "25.00", "data": "2026-12-18"}]}],
        "aplicar": True, "motivo": "preço HN"}))
    assert D(sim["total_depois"]) < D(antes)
    troca = next(t for t in ok(cliente.get(f"/api/orcamentos/{meta}/trocas")) if t["insumo"] == 1379)
    assert troca["preco"] == "0.50" and troca["fonte"]["tipo"] == "hn"
    assert troca["fonte"]["motivo"].startswith("cimento") and troca["fonte"]["referencias"][0]["link"]
    assert ok(cliente.get(f"/api/orcamentos/{venda}"))["totais"]["custo_total"] == antes   # a venda não muda


def test_preco_hn_de_insumo_pede_preco_e_motivo(casa):
    cliente, obra, _ = casa
    meta = _meta(cliente, obra)
    r = cliente.post(f"/api/orcamentos/{meta}/trocas", json={"trocas": [{"insumo": 1379, "fonte": "hn", "preco": "1"}], "aplicar": True})
    assert r.status_code == 422
