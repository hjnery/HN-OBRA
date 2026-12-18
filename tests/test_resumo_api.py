"""Aba Resumo: números macro da obra e o lucro desejado."""

from decimal import Decimal as D

from conftest import ok


def test_resumo_da_casa_sem_meta(casa):
    cliente, obra, venda = casa
    r = ok(cliente.get(f"/api/obras/{obra['id']}/resumo"))
    orc = ok(cliente.get(f"/api/orcamentos/{venda}"))
    assert r["preco_venda"] == orc["totais"]["preco_total"]
    assert r["custo_direto"] == orc["totais"]["custo_total"]
    assert r["meta_estimado"] is True and r["custo_meta"] == r["custo_direto"]
    partes = D(r["custo_material"]) + D(r["custo_mao_obra"]) + D(r["custo_equipamento"])
    assert abs(partes - D(r["custo_direto"])) <= D("0.05")  # arredondamento item a item
    assert D(r["lucro"]) == D(r["preco_venda"]) - D(r["tributos"]) - D(r["custo_meta"]) - D(r["despesas_indiretas"])
    assert r["bdi_pct"] == orc["bdi"]["geral"]["bdi"] and r["lucro_bdi_pct"] == "7.40"
    assert r["area"] == "60" and D(r["preco_m2"]) == (D(r["preco_venda"]) / 60).quantize(D("0.01"))
    assert r["prazo"] is None


def test_resumo_usa_o_meta_quando_existe(casa):
    cliente, obra, _ = casa
    ok(cliente.post(f"/api/obras/{obra['id']}/meta"))
    r = ok(cliente.get(f"/api/obras/{obra['id']}/resumo"))
    assert r["meta_estimado"] is False


def test_simular_e_aplicar_margem_desejada(casa):
    cliente, obra, venda = casa
    sim = ok(cliente.post(f"/api/obras/{obra['id']}/resumo/lucro", json={"alvo": "margem", "valor": "12"}))
    assert sim["aplicado"] is False
    assert abs(D(sim["depois"]["lucro_pct"]) - 12) <= D("0.05")
    assert ok(cliente.get(f"/api/orcamentos/{venda}/bdi"))["geral"]["lucro"] == "7.40"  # simular não grava

    feito = ok(cliente.post(f"/api/obras/{obra['id']}/resumo/lucro", json={"alvo": "margem", "valor": "12", "aplicar": True}))
    assert feito["aplicado"] is True
    r = ok(cliente.get(f"/api/obras/{obra['id']}/resumo"))
    assert abs(D(r["lucro_pct"]) - 12) <= D("0.05")
    assert r["lucro_bdi_pct"] == sim["lucro_bdi"]


def test_bdi_total_desejado(casa):
    cliente, obra, venda = casa
    ok(cliente.post(f"/api/obras/{obra['id']}/resumo/lucro", json={"alvo": "bdi", "valor": "25", "aplicar": True}))
    assert ok(cliente.get(f"/api/orcamentos/{venda}/bdi"))["geral"]["bdi"] == "25.00"


def test_alvo_invalido(casa):
    cliente, obra, _ = casa
    assert cliente.post(f"/api/obras/{obra['id']}/resumo/lucro", json={"alvo": "margem", "valor": "95"}).status_code == 422
    assert cliente.post(f"/api/obras/{obra['id']}/resumo/lucro", json={"alvo": "outro", "valor": "10"}).status_code == 422


def test_resumo_separa_material_e_mao_de_obra_da_venda_e_do_meta(casa):
    cliente, obra, venda = casa
    orcs = ok(cliente.post(f"/api/obras/{obra['id']}/meta"))["orcamentos"]
    meta = next(o["id"] for o in orcs if o["tipo"] == "meta")
    # no meta a HN espera gastar menos: corta a quantidade do primeiro item pela metade
    item = next(l for l in ok(cliente.get(f"/api/orcamentos/{meta}"))["linhas"] if l["tipo"] == "item")
    ok(cliente.patch(f"/api/nos/{item['id']}", json={"quantidade": str(D(item["quantidade"]) / 2)}))
    r = ok(cliente.get(f"/api/obras/{obra['id']}/resumo"))
    v, m = r["venda"], r["meta"]
    assert v["total"] == r["preco_venda"] and m["total"] == r["custo_meta"]
    assert D(v["material"]) + D(v["mao_obra"]) == D(v["total"])               # preço de venda, com BDI
    assert abs(D(m["material"]) + D(m["mao_obra"]) + D(m["equipamento"]) - D(m["total"])) <= D("0.05")
    assert D(m["total"]) < D(r["custo_direto"])                               # o meta é outro orçamento
    assert m["estimado"] is False


def test_resumo_sem_meta_mostra_o_meta_estimado_pelo_custo_da_venda(casa):
    cliente, obra, _ = casa
    r = ok(cliente.get(f"/api/obras/{obra['id']}/resumo"))
    assert r["meta"]["estimado"] is True and r["meta"]["total"] == r["custo_direto"]
    assert r["meta"]["material"] == r["custo_material"]
