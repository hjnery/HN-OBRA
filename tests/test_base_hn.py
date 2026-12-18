"""Base HN: banco de preços da HN válido para todas as obras, mão de obra pelo que a HN paga e empreitada."""

from decimal import Decimal as D

from conftest import BDI_REFERENCIA, ok


def _salvar(cliente, **extra):
    dados = {"insumo": 1379, "uf": "PI", "preco": "0.62", "origem": "cotacao", "data": "2026-12-01",
             "fonte": {"fornecedor": "Depósito Exemplo", "documento": "orçamento 123"}} | extra
    return cliente.post("/api/base-hn/precos", json=dados)


def _lista(cliente, **params):
    return ok(cliente.get("/api/base-hn/precos", params=params))


def _meta(cliente, obra):
    orcs = ok(cliente.post(f"/api/obras/{obra['id']}/meta"))["orcamentos"]
    return next(o["id"] for o in orcs if o["tipo"] == "meta")


def test_preco_hn_guarda_a_fonte_e_vale_como_vigente(cliente):
    p = ok(_salvar(cliente))
    assert (p["insumo"], p["base"], p["preco"], p["situacao"]) == (1379, "SINAPI", "0.62", "aprovado")
    assert "CIMENTO" in p["descricao"] and p["unidade"] == "KG"
    linha = next(l for l in _lista(cliente) if l["id"] == p["id"])
    assert linha["vigente"] and not linha["vencido"]


def test_sem_fonte_ou_preco_invalido_da_erro_claro(cliente):
    assert _salvar(cliente, fonte={}).status_code == 422
    assert _salvar(cliente, preco="0").status_code == 422
    assert _salvar(cliente, origem="palpite").status_code == 422
    assert _salvar(cliente, insumo=999999).status_code == 404


def test_preco_mais_novo_substitui_e_o_velho_fica_no_historico(cliente):
    velho = ok(_salvar(cliente, preco="0.70", data="2026-09-01"))
    novo = ok(_salvar(cliente, preco="0.62", data="2026-12-01"))
    linhas = {l["id"]: l for l in _lista(cliente)}
    assert linhas[novo["id"]]["vigente"] and not linhas[velho["id"]]["vigente"]


def test_proposto_so_vale_depois_de_aprovado(cliente):
    p = ok(_salvar(cliente, situacao="proposto"))
    assert not next(l for l in _lista(cliente) if l["id"] == p["id"])["vigente"]
    ok(cliente.post(f"/api/base-hn/precos/{p['id']}/aprovar"))
    assert next(l for l in _lista(cliente) if l["id"] == p["id"])["vigente"]


def test_validade_vencida_e_avisada(cliente):
    p = ok(_salvar(cliente, data="2026-01-10", validade="2026-03-10"))
    assert next(l for l in _lista(cliente) if l["id"] == p["id"])["vencido"]


def test_excluir_preco(cliente):
    p = ok(_salvar(cliente))
    ok(cliente.delete(f"/api/base-hn/precos/{p['id']}"))
    assert all(l["id"] != p["id"] for l in _lista(cliente))


def test_mao_de_obra_pela_diaria_e_pelos_encargos_da_hn(cliente):
    simulado = ok(cliente.post("/api/base-hn/mao-obra", json={
        "insumo": 4750, "uf": "PI", "forma": "diaria", "valor": "180", "encargos": "0", "gravar": False}))
    assert simulado["preco"] == "20.45" and simulado.get("id") is None
    assert D(simulado["preco_oficial"]) > 0
    assert _lista(cliente) == []
    p = ok(cliente.post("/api/base-hn/mao-obra", json={
        "insumo": 6111, "uf": "PI", "forma": "mensal", "valor": "2500", "encargos": "70", "data": "2026-12-01",
        "gravar": True}))
    assert p["preco"] == "19.32" and p["origem"] == "mao_obra"
    assert p["fonte"]["calculo"] == {"forma": "mensal", "valor": "2500", "encargos": "70", "horas_dia": "8.8", "horas_mes": "220"}
    # insumo que não é mão de obra não tem esse cálculo
    r = cliente.post("/api/base-hn/mao-obra", json={"insumo": 1379, "uf": "PI", "forma": "diaria", "valor": "100",
                                                     "encargos": "0"})
    assert r.status_code == 422


def test_funcoes_lista_a_mao_de_obra_com_o_preco_hn(cliente):
    ok(cliente.post("/api/base-hn/mao-obra", json={"insumo": 4750, "uf": "PI", "forma": "diaria", "valor": "180",
                                                    "encargos": "0", "gravar": True}))
    funcoes = ok(cliente.get("/api/base-hn/funcoes", params={"uf": "PI"}))
    codigos = {f["codigo"]: f for f in funcoes["funcoes"]}
    assert {4750, 6111} <= set(codigos)
    assert codigos[4750]["hn"]["preco"] == "20.45" and codigos[6111]["hn"] is None
    assert "encargos" in funcoes["padroes"]


def test_adotar_a_mediana_de_mercado_na_base_hn(cliente):
    for preco, forn in (("0.60", "A"), ("0.64", "B")):
        ok(cliente.post("/api/mercado/precos", json={"insumo": 1379, "preco": preco, "fonte_tipo": "cotacao", "fornecedor": forn,
                                                      "documento": "x", "data": "2026-12-01", "descricao": "cimento", "unidade": "KG"}))
    p = ok(cliente.post("/api/base-hn/de-mercado", json={"insumo": 1379, "uf": "PI"}))
    assert (p["preco"], p["origem"]) == ("0.62", "mercado")
    assert len(p["fonte"]["fontes"]) == 2


def test_orcamento_compara_e_aplica_a_base_hn_no_meta(casa):
    cliente, obra, venda = casa
    meta = _meta(cliente, obra)
    ok(_salvar(cliente, preco="0.50"))
    comp = ok(cliente.get(f"/api/orcamentos/{meta}/mercado"))
    cimento = next(i for i in comp["insumos"] if i["codigo"] == 1379)
    assert cimento["hn"]["preco"] == "0.50" and cimento["hn"]["origem"] == "cotacao"
    assert comp["totais"]["insumos_com_hn"] == 1
    assert D(comp["totais"]["base_hn"]) < D(comp["totais"]["oficial"])
    antes = D(ok(cliente.get(f"/api/orcamentos/{meta}"))["totais"]["custo_total"])
    r = ok(cliente.post(f"/api/orcamentos/{meta}/trocas", json={"trocas": [{"insumo": 1379, "fonte": "base_hn"}], "aplicar": True}))
    assert D(r["orcamento"]["totais"]["custo_total"]) < antes
    assert D(r["total_depois"]) == D(comp["totais"]["base_hn"])
    troca = ok(cliente.get(f"/api/orcamentos/{meta}/trocas"))[0]
    assert troca["preco"] == "0.50" and troca["fonte"]["tipo"] == "base_hn" and troca["fonte"]["fornecedor"] == "Depósito Exemplo"
    # a venda não muda
    assert ok(cliente.get(f"/api/orcamentos/{venda}"))["totais"]["custo_total"] != r["orcamento"]["totais"]["custo_total"]


def test_preco_de_outra_uf_nao_vale_na_obra(casa):
    cliente, obra, venda = casa
    ok(_salvar(cliente, uf="CE", preco="0.40"))
    cimento = next(i for i in ok(cliente.get(f"/api/orcamentos/{venda}/mercado"))["insumos"] if i["codigo"] == 1379)
    assert cimento["hn"] is None
    r = cliente.post(f"/api/orcamentos/{venda}/trocas", json={"trocas": [{"insumo": 1379, "fonte": "base_hn"}], "aplicar": False})
    assert r.status_code == 422


def test_licitacao_nao_troca_o_preco_oficial_da_venda(cliente):
    obra = ok(cliente.post("/api/obras", json={"nome": "Escola", "municipio": "Teresina", "uf": "PI", "tipologia": "outra",
                                               "modo": "licitacao", "base": "SINAPI", "mes": "2026-11", "regime": "SD"}))
    venda = obra["orcamentos"][0]["id"]
    ok(cliente.put(f"/api/orcamentos/{venda}/bdi", json={"geral": BDI_REFERENCIA}))
    etapa = ok(cliente.post(f"/api/orcamentos/{venda}/nos", json={"tipo": "grupo", "descricao": "Estrutura"}))["novo_id"]
    ok(cliente.post(f"/api/orcamentos/{venda}/nos", json={"tipo": "item", "pai_id": etapa, "quantidade": "4",
                                                           "origem": {"tipo": "COMPOSICAO", "codigo": 94971}}))
    ok(_salvar(cliente))
    r = cliente.post(f"/api/orcamentos/{venda}/trocas", json={"trocas": [{"insumo": 1379, "fonte": "base_hn"}], "aplicar": False})
    assert r.status_code == 422 and "licitação" in r.json()["detail"]
    meta = _meta(cliente, obra)
    ok(cliente.post(f"/api/orcamentos/{meta}/trocas", json={"trocas": [{"insumo": 1379, "fonte": "base_hn"}], "aplicar": True}))


def _item(cliente, orc, codigo):
    return next(l for l in ok(cliente.get(f"/api/orcamentos/{orc}"))["linhas"]
                if l["tipo"] == "item" and l["origem"].get("codigo") == codigo)


def test_empreitada_troca_a_mao_de_obra_da_composicao_pelo_preco_do_empreiteiro(casa):
    cliente, obra, venda = casa
    meta = _meta(cliente, obra)
    item = _item(cliente, meta, 103328)  # alvenaria: pedreiro + servente + argamassa + blocos
    r = ok(cliente.post(f"/api/nos/{item['id']}/empreitada", json={
        "preco": "28.00", "fonte": "Empreiteiro José, proposta de 10/12/2026", "motivo": "alvenaria por empreitada"}))
    novo = next(l for l in r["orcamento"]["linhas"] if l["id"] == item["id"])
    assert novo["origem"]["tipo"] == "HN"
    # o empreiteiro entra com R$ 28/m²; o preparo da argamassa (auxiliar quase toda material) continua o da base
    assert D(novo["custo_mao_obra"]) == D("28.00") + D(r["mao_obra_restante"])
    assert D(r["mao_obra_restante"]) > 0
    assert D(novo["custo_material"]) > 0
    comp = ok(cliente.get(f"/api/composicoes-hn/{r['composicao_hn_id']}"))
    livres = [i for i in comp["itens"] if i["tipo"] == "LIVRE"]
    assert len(livres) == 1 and livres[0]["classe"] == "mao_obra" and livres[0]["preco"] == "28.00"
    assert {i["codigo"] for i in comp["itens"]} & {88309, 88316} == set()
    assert {r["codigo"] for r in r["retirados"]} == {88309, 88316}
    # a venda continua com a composição oficial
    assert _item(cliente, venda, 103328)["origem"]["tipo"] == "COMPOSICAO"


def test_empreitada_exige_preco_e_fonte(casa):
    cliente, obra, _ = casa
    meta = _meta(cliente, obra)
    item = _item(cliente, meta, 103328)
    assert cliente.post(f"/api/nos/{item['id']}/empreitada", json={"preco": "28", "fonte": "", "motivo": "x"}).status_code == 422
    assert cliente.post(f"/api/nos/{item['id']}/empreitada", json={"preco": "0", "fonte": "y", "motivo": "x"}).status_code == 422


def test_epi_e_alimentacao_nao_sao_funcoes(cliente):
    codigos = {f["codigo"] for f in ok(cliente.get("/api/base-hn/funcoes", params={"uf": "PI"}))["funcoes"]}
    assert 37370 not in codigos and 43489 not in codigos
    r = cliente.post("/api/base-hn/mao-obra", json={"insumo": 37370, "uf": "PI", "forma": "hora", "valor": "3", "encargos": "0"})
    assert r.status_code == 422


# ---------------------------------------------------------------- produtividade HN (fase 3)

def _produtividade(cliente, **extra):
    dados = {"codigo": 103328, "produtividade": "125", "origem": "medicao", "data": "2026-12-01",
             "fonte": {"observacao": "medido na obra Casa X: 12 m²/dia por pedreiro"}} | extra
    return cliente.post("/api/base-hn/produtividades", json=dados)


def _comp_hn(cliente, id):
    return ok(cliente.get(f"/api/composicoes-hn/{id}"))


def test_produtividade_guarda_a_fonte_e_mostra_as_horas_da_base(cliente):
    p = ok(_produtividade(cliente))
    assert (p["codigo"], p["base"], p["produtividade"], p["situacao"]) == (103328, "SINAPI", "125", "aprovado")
    assert "ALVENARIA" in p["descricao"].upper() and p["unidade"] == "M2"
    linha = next(l for l in ok(cliente.get("/api/base-hn/produtividades"))["produtividades"] if l["id"] == p["id"])
    assert linha["vigente"]
    # mão de obra da composição: horas da base e com a produtividade HN
    assert {m["codigo"] for m in linha["mao_obra"]} == {88309, 88316}
    for m in linha["mao_obra"]:
        assert D(m["coeficiente_hn"]) == (D(m["coeficiente"]) / D("1.25")).quantize(D("0.0000001")).normalize()


def test_produtividade_invalida_da_erro_claro(cliente):
    assert _produtividade(cliente, produtividade="40").status_code == 422
    assert _produtividade(cliente, fonte={}).status_code == 422
    assert _produtividade(cliente, origem="chute").status_code == 422
    assert _produtividade(cliente, codigo=999999).status_code == 404


def test_aplicar_produtividade_no_meta_com_previa(casa):
    cliente, obra, venda = casa
    meta = _meta(cliente, obra)
    ok(_produtividade(cliente))
    antes = _item(cliente, meta, 103328)
    previa = ok(cliente.post(f"/api/orcamentos/{meta}/produtividade", json={"aplicar": False}))
    linha = next(l for l in previa["itens"] if l["no_id"] == antes["id"])
    assert linha["produtividade"] == "125"
    assert D(linha["custo_depois"]) < D(linha["custo_antes"]) == D(antes["custo_total"])
    assert D(linha["horas_depois"]) < D(linha["horas_antes"])
    assert _item(cliente, meta, 103328)["origem"]["tipo"] == "COMPOSICAO"  # a prévia não grava
    r = ok(cliente.post(f"/api/orcamentos/{meta}/produtividade", json={"aplicar": True}))
    novo = next(l for l in r["orcamento"]["linhas"] if l["id"] == antes["id"])
    assert novo["origem"]["tipo"] == "HN"
    assert D(novo["custo_total"]) == D(linha["custo_depois"])
    assert D(novo["custo_material"]) == D(antes["custo_material"])  # material não muda
    comp = _comp_hn(cliente, novo["origem"]["composicao_hn_id"])
    coef = {i["codigo"]: D(i["coeficiente"]) for i in comp["itens"]}
    base = {m["codigo"]: D(m["coeficiente"]) for m in ok(cliente.get("/api/base-hn/produtividades"))["produtividades"][0]["mao_obra"]}
    for codigo, c in base.items():
        assert coef[codigo] == (c / D("1.25")).quantize(D("0.0000001")).normalize()
    # a venda não muda
    assert _item(cliente, venda, 103328)["origem"]["tipo"] == "COMPOSICAO"


def test_produtividade_reusa_a_mesma_composicao_hn(casa):
    cliente, obra, venda = casa
    meta = _meta(cliente, obra)
    ok(_produtividade(cliente))
    no_meta, no_venda = _item(cliente, meta, 103328)["id"], _item(cliente, venda, 103328)["id"]
    m = ok(cliente.post(f"/api/orcamentos/{meta}/produtividade", json={"aplicar": True}))["orcamento"]
    v = ok(cliente.post(f"/api/orcamentos/{venda}/produtividade", json={"aplicar": True}))["orcamento"]
    hn_meta = next(l for l in m["linhas"] if l["id"] == no_meta)["origem"]["composicao_hn_id"]
    assert hn_meta == next(l for l in v["linhas"] if l["id"] == no_venda)["origem"]["composicao_hn_id"]
    assert sum("PRODUTIVIDADE HN" in c["descricao"] for c in ok(cliente.get("/api/composicoes-hn"))) == 1


def test_produtividade_proposta_so_vale_depois_de_aprovada(casa):
    cliente, obra, _ = casa
    meta = _meta(cliente, obra)
    p = ok(_produtividade(cliente, situacao="proposto"))
    assert ok(cliente.post(f"/api/orcamentos/{meta}/produtividade", json={"aplicar": False}))["itens"] == []
    ok(cliente.post(f"/api/base-hn/produtividades/{p['id']}/aprovar"))
    assert len(ok(cliente.post(f"/api/orcamentos/{meta}/produtividade", json={"aplicar": False}))["itens"]) == 1


def test_licitacao_nao_aplica_produtividade_na_venda(cliente):
    obra = ok(cliente.post("/api/obras", json={"nome": "Escola", "municipio": "Teresina", "uf": "PI", "tipologia": "outra",
                                               "modo": "licitacao", "base": "SINAPI", "mes": "2026-11", "regime": "SD"}))
    venda = obra["orcamentos"][0]["id"]
    ok(cliente.put(f"/api/orcamentos/{venda}/bdi", json={"geral": BDI_REFERENCIA}))
    etapa = ok(cliente.post(f"/api/orcamentos/{venda}/nos", json={"tipo": "grupo", "descricao": "Paredes"}))["novo_id"]
    ok(cliente.post(f"/api/orcamentos/{venda}/nos", json={"tipo": "item", "pai_id": etapa, "quantidade": "10",
                                                           "origem": {"tipo": "COMPOSICAO", "codigo": 103328}}))
    ok(_produtividade(cliente))
    r = cliente.post(f"/api/orcamentos/{venda}/produtividade", json={"aplicar": False})
    assert r.status_code == 422 and "licitação" in r.json()["detail"]
    meta = _meta(cliente, obra)
    assert len(ok(cliente.post(f"/api/orcamentos/{meta}/produtividade", json={"aplicar": True}))["orcamento"]["linhas"]) > 0
