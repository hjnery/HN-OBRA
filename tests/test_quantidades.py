"""Aba Quantidades: a quantidade do item é uma só, a do orçamento de venda, e o meta acompanha.

Casa térrea: alvenaria 103328 com 142,60 m². Mudando para 150 m² na venda, o item do meta que nasceu dela também
passa a 150 m², e o custo meta da alvenaria sobe 7,40 × 108,34 = 801,72 (21.530,21 → 22.331,93).
"""

import sqlite3

from conftest import ok

ALVENARIA = 103328


def criar_meta(cliente, obra):
    obra = ok(cliente.post(f"/api/obras/{obra['id']}/meta"))
    return next(o["id"] for o in obra["orcamentos"] if o["tipo"] == "meta")


def linha(orcamento, codigo):
    return next(l for l in orcamento["linhas"] if l["tipo"] == "item" and l["origem"]["codigo"] == codigo)


def test_quantidade_da_venda_vale_para_o_meta(casa):
    cliente, obra, venda = casa
    meta = criar_meta(cliente, obra)
    item = linha(ok(cliente.get(f"/api/orcamentos/{venda}")), ALVENARIA)
    ok(cliente.patch(f"/api/nos/{item['id']}", json={"quantidade": "150", "memoria": "paredes do térreo"}))
    m = ok(cliente.get(f"/api/orcamentos/{meta}"))
    par = linha(m, ALVENARIA)
    assert par["quantidade"] == "150" and par["memoria"] == "paredes do térreo"
    assert m["totais"]["custo_total"] == "22331.93"


def test_quantidade_do_meta_ligado_a_venda_nao_se_edita_no_meta(casa):
    cliente, obra, venda = casa
    meta = criar_meta(cliente, obra)
    par = linha(ok(cliente.get(f"/api/orcamentos/{meta}")), ALVENARIA)
    r = cliente.patch(f"/api/nos/{par['id']}", json={"quantidade": "10"})
    assert r.status_code == 422 and "Quantidades" in r.json()["detail"]
    ok(cliente.patch(f"/api/nos/{par['id']}", json={"bdi_tipo": "nenhum"}))  # o resto do item continua editável


def test_aba_quantidades_lista_os_itens_e_as_divergencias(casa, tmp_path):
    cliente, obra, venda = casa
    meta = criar_meta(cliente, obra)
    par = linha(ok(cliente.get(f"/api/orcamentos/{meta}")), ALVENARIA)
    # orçamento antigo, feito antes da aba: meta com quantidade diferente da venda
    with sqlite3.connect(tmp_path / "obras.sqlite") as db:
        db.execute("UPDATE item_orcamento SET quantidade='100' WHERE item_eap_id=?", (par["id"],))
    q = ok(cliente.get(f"/api/obras/{obra['id']}/quantidades"))
    itens = [l for l in q["linhas"] if l["tipo"] == "item"]
    alv = next(l for l in itens if l["codigo"] == "103328")
    assert alv["quantidade"] == "142.60" and alv["meta"] == {"no_id": par["id"], "quantidade": "100", "igual": False}
    assert q["divergentes"] == 1 and q["tem_meta"]
    assert all(l["meta"]["igual"] for l in itens if l is not alv)
    q = ok(cliente.post(f"/api/obras/{obra['id']}/quantidades/igualar"))
    assert q["divergentes"] == 0
    assert linha(ok(cliente.get(f"/api/orcamentos/{meta}")), ALVENARIA)["quantidade"] == "142.60"


def test_item_so_do_meta_continua_com_quantidade_propria(casa):
    cliente, obra, venda = casa
    meta = criar_meta(cliente, obra)
    m = ok(cliente.get(f"/api/orcamentos/{meta}"))
    etapa = next(l for l in m["linhas"] if l["tipo"] == "grupo")
    novo = ok(cliente.post(f"/api/orcamentos/{meta}/nos", json={"tipo": "item", "pai_id": etapa["id"], "quantidade": "3",
                                                                 "origem": {"tipo": "COMPOSICAO", "codigo": ALVENARIA}}))["novo_id"]
    ok(cliente.patch(f"/api/nos/{novo}", json={"quantidade": "4"}))
    q = ok(cliente.get(f"/api/obras/{obra['id']}/quantidades"))
    so = [l for l in q["so_meta"] if l["id"] == novo]
    assert so and so[0]["quantidade"] == "4"


def test_sem_meta_a_aba_mostra_so_a_venda(casa):
    cliente, obra, venda = casa
    q = ok(cliente.get(f"/api/obras/{obra['id']}/quantidades"))
    assert not q["tem_meta"] and q["divergentes"] == 0 and q["so_meta"] == []
    assert all(l["meta"] is None for l in q["linhas"] if l["tipo"] == "item")
