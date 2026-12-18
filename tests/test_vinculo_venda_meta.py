"""Item lançado na venda e depois no meta (ou o contrário) fica ligado ao par, como o que nasce na cópia do meta.

Sem esse vínculo o item do meta não leva o preço de venda para o físico-financeiro nem para a margem.
"""

from conftest import ok
from test_fase3 import criar_meta


def etapa(orc):
    return next(l for l in orc["linhas"] if l["tipo"] == "grupo")


def novo(cliente, orc_id, pai_id, codigo=87878, quantidade="10", tipo="item", descricao=None):
    dados = {"tipo": tipo, "pai_id": pai_id}
    if tipo == "item":
        dados |= {"quantidade": quantidade, "origem": {"tipo": "COMPOSICAO", "codigo": codigo}}
    else:
        dados |= {"descricao": descricao}
    return ok(cliente.post(f"/api/orcamentos/{orc_id}/nos", json=dados))["novo_id"]


def situacao(cliente, obra_id, venda_no=None, meta_no=None):
    linhas = ok(cliente.get(f"/api/obras/{obra_id}/margem"))["linhas"]
    return next(l["situacao"] for l in linhas if (venda_no and l["venda_id"] == venda_no) or (meta_no and l["meta_id"] == meta_no))


def test_item_lancado_na_venda_e_depois_no_meta_fica_ligado(casa):
    cliente, obra, venda = casa
    meta = criar_meta(cliente, obra)
    v = novo(cliente, venda, etapa(ok(cliente.get(f"/api/orcamentos/{venda}")))["id"])
    m = novo(cliente, meta, etapa(ok(cliente.get(f"/api/orcamentos/{meta}")))["id"])
    assert situacao(cliente, obra["id"], venda_no=v) == "ok"
    assert situacao(cliente, obra["id"], meta_no=m) == "ok"


def test_item_lancado_no_meta_e_depois_na_venda_fica_ligado(casa):
    cliente, obra, venda = casa
    meta = criar_meta(cliente, obra)
    m = novo(cliente, meta, etapa(ok(cliente.get(f"/api/orcamentos/{meta}")))["id"])
    v = novo(cliente, venda, etapa(ok(cliente.get(f"/api/orcamentos/{venda}")))["id"])
    assert situacao(cliente, obra["id"], venda_no=v) == "ok"
    assert situacao(cliente, obra["id"], meta_no=m) == "ok"


def test_etapa_nova_nos_dois_e_item_dentro_ficam_ligados(casa):
    cliente, obra, venda = casa
    meta = criar_meta(cliente, obra)
    ev = novo(cliente, venda, None, tipo="grupo", descricao="Fossa séptica")
    em = novo(cliente, meta, None, tipo="grupo", descricao="FOSSA SEPTICA")
    v = novo(cliente, venda, ev)
    m = novo(cliente, meta, em)
    assert situacao(cliente, obra["id"], venda_no=ev) == "ok"
    assert situacao(cliente, obra["id"], venda_no=v) == "ok"
    assert situacao(cliente, obra["id"], meta_no=m) == "ok"


def test_item_de_outro_codigo_ou_ja_ligado_nao_pareia(casa):
    cliente, obra, venda = casa
    meta = criar_meta(cliente, obra)
    em = etapa(ok(cliente.get(f"/api/orcamentos/{meta}")))["id"]
    # 87878 já existe na venda e no meta, ligados: o novo do meta não rouba o par
    m = novo(cliente, meta, em)
    assert situacao(cliente, obra["id"], meta_no=m) == "so_meta"
    # código diferente na venda não pareia com ele
    v = novo(cliente, venda, etapa(ok(cliente.get(f"/api/orcamentos/{venda}")))["id"], codigo=103328)
    assert situacao(cliente, obra["id"], venda_no=v) == "so_venda"


def test_parear_religa_itens_gravados_sem_vinculo(casa, tmp_path):
    """Obras gravadas antes da correção: `parear` liga o que ficou solto, sem mexer no que já está ligado."""
    from hnobra.dados.banco import abrir
    cliente, obra, venda = casa
    meta = criar_meta(cliente, obra)
    v = novo(cliente, venda, etapa(ok(cliente.get(f"/api/orcamentos/{venda}")))["id"], codigo=103328)
    m = novo(cliente, meta, etapa(ok(cliente.get(f"/api/orcamentos/{meta}")))["id"], codigo=103328)
    con = abrir(tmp_path, "obras")
    with con:
        con.execute("UPDATE item_eap SET venda_id=NULL WHERE id=?", (m,))  # como ficou o canil
    con.close()
    assert situacao(cliente, obra["id"], meta_no=m) == "so_meta"
    r = ok(cliente.post(f"/api/obras/{obra['id']}/parear"))
    assert r["ligados"] == 1
    assert situacao(cliente, obra["id"], venda_no=v) == "ok"
    assert situacao(cliente, obra["id"], meta_no=m) == "ok"
    assert ok(cliente.post(f"/api/obras/{obra['id']}/parear"))["ligados"] == 0  # idempotente
