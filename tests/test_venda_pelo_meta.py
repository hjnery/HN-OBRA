"""Fase 4 da Base HN: na obra particular a venda sai do custo real (meta) + BDI, e o preço por m² é conferido com o CUB."""

from decimal import Decimal as D

from conftest import BDI_REFERENCIA, ok


def _meta(cliente, obra):
    orcs = ok(cliente.post(f"/api/obras/{obra['id']}/meta"))["orcamentos"]
    return next(o["id"] for o in orcs if o["tipo"] == "meta")


def _meta_mais_barato(cliente, obra):
    meta = _meta(cliente, obra)
    ok(cliente.post("/api/base-hn/precos", json={"insumo": 1379, "uf": "PI", "preco": "0.50", "origem": "cotacao",
                                                 "data": "2026-12-01", "fonte": {"fornecedor": "Depósito Exemplo"}}))
    ok(cliente.post(f"/api/orcamentos/{meta}/trocas", json={"trocas": [{"insumo": 1379, "fonte": "base_hn"}], "aplicar": True}))
    return meta


def test_previa_mostra_a_venda_pelo_custo_do_meta(casa):
    cliente, obra, venda = casa
    meta = _meta_mais_barato(cliente, obra)
    v, m = ok(cliente.get(f"/api/orcamentos/{venda}")), ok(cliente.get(f"/api/orcamentos/{meta}"))
    assert D(m["totais"]["custo_total"]) < D(v["totais"]["custo_total"])
    p = ok(cliente.post(f"/api/obras/{obra['id']}/venda-pelo-meta", json={"aplicar": False}))
    assert p["custo_antes"] == v["totais"]["custo_total"] and p["preco_antes"] == v["totais"]["preco_total"]
    assert D(p["custo_depois"]) == D(m["totais"]["custo_total"])
    assert D(p["preco_depois"]) < D(p["preco_antes"])
    assert p["itens_mudam"] > 0 and p["so_no_meta"] == [] and p["so_na_venda"] == []
    # a prévia não grava
    assert ok(cliente.get(f"/api/orcamentos/{venda}"))["totais"]["custo_total"] == v["totais"]["custo_total"]


def test_aplicar_leva_o_custo_do_meta_e_mantem_o_bdi(casa):
    cliente, obra, venda = casa
    meta = _meta_mais_barato(cliente, obra)
    p = ok(cliente.post(f"/api/obras/{obra['id']}/venda-pelo-meta", json={"aplicar": False}))
    r = ok(cliente.post(f"/api/obras/{obra['id']}/venda-pelo-meta", json={"aplicar": True, "motivo": "obra particular"}))
    v = r["orcamento"]
    assert v["totais"]["custo_total"] == ok(cliente.get(f"/api/orcamentos/{meta}"))["totais"]["custo_total"]
    assert v["totais"]["preco_total"] == p["preco_depois"]
    assert v["pendente_revisao"]
    # a troca de preço do meta vale também na venda (fica a fonte)
    trocas = ok(cliente.get(f"/api/orcamentos/{venda}/trocas"))
    assert any(t["insumo"] == 1379 for t in trocas)


def test_licitacao_nao_monta_a_venda_pelo_meta(cliente):
    obra = ok(cliente.post("/api/obras", json={"nome": "Escola", "municipio": "Teresina", "uf": "PI", "tipologia": "outra",
                                               "modo": "licitacao", "base": "SINAPI", "mes": "2026-11", "regime": "SD"}))
    ok(cliente.put(f"/api/orcamentos/{obra['orcamentos'][0]['id']}/bdi", json={"geral": BDI_REFERENCIA}))
    _meta(cliente, obra)
    r = cliente.post(f"/api/obras/{obra['id']}/venda-pelo-meta", json={"aplicar": False})
    assert r.status_code == 422 and "licitação" in r.json()["detail"]


def test_sem_meta_da_erro_claro(casa):
    cliente, obra, _ = casa
    r = cliente.post(f"/api/obras/{obra['id']}/venda-pelo-meta", json={"aplicar": False})
    assert r.status_code in (404, 422) and "meta" in r.json()["detail"]


def test_resumo_confere_o_preco_por_m2_com_o_cub(casa):
    cliente, obra, _ = casa
    ok(cliente.post("/api/mercado/cub", json={"uf": "PI", "mes": "2026-11", "projeto": "R1-N", "valor": "2000.00"}))
    r = ok(cliente.get(f"/api/obras/{obra['id']}/resumo"))
    cub = r["cub"]
    assert cub["projeto"] == "R1-N" and cub["valor"] == "2000.00" and cub["mes"] == "2026-11"
    assert D(cub["dif_preco_pct"]) == (D(r["preco_m2"]) / D("2000") * 100 - 100).quantize(D("0.01"))
    assert D(cub["dif_custo_pct"]) == (D(r["custo_m2"]) / D("2000") * 100 - 100).quantize(D("0.01"))
    assert [c["projeto"] for c in cub["opcoes"]] == ["R1-N"]
