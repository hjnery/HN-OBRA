"""Fase 3 pela API: orçamento meta, margem, troca em lote, mercado, licitação, composição HN e conferência.

Contas à mão sobre a casa térrea (SINAPI-PI 11/2026, venda R$ 26.315,99, custo R$ 21.530,21):

Alvenaria 103328 (R$ 108,34/m², 142,60 m²), item a item truncado em 2 casas:
  servente 19,05 + pedreiro 47,45 + argamassa 10,07 + pino 0,44 + tela 1,84 + bloco 27,0638 × 1,09 = 29,49
Bloco cerâmico (insumo 7271) trocado de 1,09 para 0,95:
  27,0638 × 0,95 = 25,71 → custo 108,34 − 29,49 + 25,71 = 104,56
  alvenaria: 142,60 × 104,56 = 14.910,26 (antes 15.449,28) → custo total 21.530,21 − 539,02 = 20.991,19
Margem: 26.315,99 − 21.530,21 = 4.785,78 (18,19%); depois da troca 26.315,99 − 20.991,19 = 5.324,80 (20,23%)
"""

from datetime import date, timedelta

from conftest import BDI_REFERENCIA, CASA_TERREA, ok

BLOCO = 7271
HOJE = date.today()


def dia(atras: int) -> str:
    return (HOJE - timedelta(days=atras)).isoformat()


def preco(cliente, valor, tipo="cotacao", atras=10, insumo=BLOCO, **extra):
    dados = {"insumo": insumo, "descricao": "Bloco cerâmico 9x19x19", "unidade": "UN", "preco": valor,
             "fonte_tipo": tipo, "fornecedor": "Cerâmica Teresina", "cidade": "Teresina", "data": dia(atras),
             "documento": "NF 1234" if tipo == "nf" else "", "link": "https://exemplo.com" if tipo == "web" else ""}
    return cliente.post("/api/mercado/precos", json=dados | extra)


def tres_fontes(cliente):
    ok(preco(cliente, "0.95", "nf"))
    ok(preco(cliente, "0.90"))
    ok(preco(cliente, "1.00"))


def criar_meta(cliente, obra):
    obra = ok(cliente.post(f"/api/obras/{obra['id']}/meta"))
    return next(o["id"] for o in obra["orcamentos"] if o["tipo"] == "meta")


def linha(orcamento, codigo):
    return next(l for l in orcamento["linhas"] if l["tipo"] == "item" and l["origem"]["codigo"] == codigo)


# ---------------------------------------------------------------- meta e margem

def test_meta_nasce_como_copia_da_venda_sem_bdi(casa):
    cliente, obra, venda = casa
    meta = ok(cliente.get(f"/api/orcamentos/{criar_meta(cliente, obra)}"))
    assert meta["tipo"] == "meta"
    assert meta["totais"]["custo_total"] == "21530.21"
    assert meta["totais"]["preco_total"] == "21530.21"  # meta é custo: não leva BDI
    assert [l["numero"] for l in meta["linhas"]] == [l["numero"] for l in ok(cliente.get(f"/api/orcamentos/{venda}"))["linhas"]]
    assert cliente.post(f"/api/obras/{obra['id']}/meta").status_code == 422  # só um meta por obra
    assert cliente.get(f"/api/orcamentos/{meta['id']}/bdi").status_code == 422


def test_margem_venda_meta(casa):
    cliente, obra, venda = casa
    meta = criar_meta(cliente, obra)
    m = ok(cliente.get(f"/api/obras/{obra['id']}/margem"))
    assert (m["venda"], m["meta"], m["margem"], m["margem_pct"]) == ("26315.99", "21530.21", "4785.78", "18.19")
    etapas = [l for l in m["linhas"] if l["tipo"] == "grupo"]
    assert [(e["venda"], e["meta"]) for e in etapas] == [("3654.22", "2989.62"), ("20905.16", "17103.44"), ("1756.61", "1437.15")]
    assert all(l["situacao"] == "ok" for l in m["linhas"])

    # o meta muda (quantidade menor de chapisco) e a venda não
    chapisco = linha(ok(cliente.get(f"/api/orcamentos/{meta}")), 87878)
    ok(cliente.patch(f"/api/nos/{chapisco['id']}", json={"quantidade": "200"}))  # 285,20 → 200 × 5,80 = 1.160,00 (antes 1.654,16)
    m = ok(cliente.get(f"/api/obras/{obra['id']}/margem"))
    assert (m["venda"], m["meta"], m["margem"]) == ("26315.99", "21036.05", "5279.94")
    assert ok(cliente.get(f"/api/orcamentos/{venda}"))["totais"]["preco_total"] == "26315.99"

    # item novo só no meta e item excluído do meta aparecem marcados
    etapa = next(l for l in ok(cliente.get(f"/api/orcamentos/{meta}"))["linhas"] if l["tipo"] == "grupo")
    ok(cliente.post(f"/api/orcamentos/{meta}/nos", json={"tipo": "item", "pai_id": etapa["id"], "quantidade": "1",
                                                       "origem": {"tipo": "COMPOSICAO", "codigo": 87878}}))
    ok(cliente.delete(f"/api/nos/{chapisco['id']}"))
    situacoes = {l["situacao"] for l in ok(cliente.get(f"/api/obras/{obra['id']}/margem"))["linhas"]}
    assert situacoes == {"ok", "so_meta", "so_venda"}


# ---------------------------------------------------------------- troca em lote e mercado

def test_troca_em_lote_previa_e_aplicacao(casa):
    cliente, obra, _ = casa
    meta = criar_meta(cliente, obra)
    tres_fontes(cliente)
    pedido = {"trocas": [{"insumo": BLOCO, "fonte": "mercado"}], "motivo": "cotações de dezembro"}

    previa = ok(cliente.post(f"/api/orcamentos/{meta}/trocas", json=pedido | {"aplicar": False}))
    assert (previa["total_antes"], previa["total_depois"], previa["diferenca"]) == ("21530.21", "20991.19", "-539.02")
    assert [(i["custo_antes"], i["custo_depois"]) for i in previa["itens"]] == [("108.34", "104.56")]
    assert ok(cliente.get(f"/api/orcamentos/{meta}"))["totais"]["custo_total"] == "21530.21"  # prévia não grava

    ok(cliente.post(f"/api/orcamentos/{meta}/trocas", json=pedido | {"aplicar": True}))
    orc = ok(cliente.get(f"/api/orcamentos/{meta}"))
    alvenaria = linha(orc, 103328)
    assert orc["totais"]["custo_total"] == "20991.19"
    assert (alvenaria["custo_unitario"], alvenaria["custo_total"], alvenaria["preco_trocado"]) == ("104.56", "14910.26", True)
    assert orc["pendente_revisao"] is True
    m = ok(cliente.get(f"/api/obras/{obra['id']}/margem"))
    assert (m["margem"], m["margem_pct"]) == ("5324.80", "20.23")

    # a troca guarda a fonte de mercado (fornecedor, data, documento)
    troca = ok(cliente.get(f"/api/orcamentos/{meta}/trocas"))[0]
    assert (troca["insumo"], troca["preco"], troca["preco_oficial"]) == (BLOCO, "0.95", "1.09")
    assert troca["fonte"]["tipo"] == "mercado" and len(troca["fonte"]["fontes"]) == 3
    assert {"fornecedor", "data", "documento"} <= set(troca["fonte"]["fontes"][0])

    # desfazer a troca volta ao custo publicado
    ok(cliente.post(f"/api/orcamentos/{meta}/trocas", json={"trocas": [{"insumo": BLOCO, "fonte": "remover"}], "aplicar": True}))
    orc = ok(cliente.get(f"/api/orcamentos/{meta}"))
    assert orc["totais"]["custo_total"] == "21530.21" and linha(orc, 103328)["preco_trocado"] is False


def test_preco_de_mercado_com_uma_fonte_ou_so_da_internet(casa):
    cliente, obra, _ = casa
    meta = criar_meta(cliente, obra)
    pedido = {"trocas": [{"insumo": BLOCO, "fonte": "mercado"}], "aplicar": True}
    ok(preco(cliente, "0.70", "web"))  # só a pesquisa na internet já vale
    ok(cliente.post(f"/api/orcamentos/{meta}/trocas", json=pedido))
    troca = ok(cliente.get(f"/api/orcamentos/{meta}/trocas"))[0]
    assert troca["preco"] == "0.70" and troca["fonte"]["fontes"][0]["tipo"] == "web"
    assert troca["fonte"]["fontes"][0]["link"]  # a origem do preço fica guardada (link da pesquisa)
    ok(preco(cliente, "0.95", "cotacao"))  # com nota ou cotação, a internet sai da mediana
    ok(cliente.post(f"/api/orcamentos/{meta}/trocas", json=pedido))
    assert ok(cliente.get(f"/api/orcamentos/{meta}/trocas"))[0]["preco"] == "0.95"


def test_preco_de_mercado_exige_origem(cliente):
    assert preco(cliente, "0.95", "nf", documento="").status_code == 422      # nota fiscal sem número
    assert preco(cliente, "0.95", "cotacao", fornecedor="").status_code == 422  # cotação sem fornecedor
    assert preco(cliente, "0.95", "web", link="").status_code == 422           # pesquisa web sem link
    assert preco(cliente, "0", "nf").status_code == 422


def test_comparativo_de_mercado(casa):
    cliente, obra, venda = casa
    tres_fontes(cliente)
    ok(cliente.post("/api/mercado/cub", json={"uf": "PI", "mes": "2026-11", "projeto": "R1-N", "valor": "2000.00"}))
    m = ok(cliente.get(f"/api/orcamentos/{venda}/mercado"))
    bloco = next(i for i in m["insumos"] if i["codigo"] == BLOCO)
    # mediana de 0,90 · 0,95 · 1,00 = 0,95; (0,95 − 1,09) ÷ 1,09 = −12,84% → amarelo
    assert (bloco["preco_oficial"], bloco["mediana"], bloco["fontes"], bloco["dif_pct"], bloco["estado"]) == \
           ("1.09", "0.95", 3, "-12.84", "atencao")
    assert bloco["mais_recente"] == dia(10) and bloco["desatualizado"] is False and bloco["pode_usar"] is True
    sem = next(i for i in m["insumos"] if i["codigo"] != BLOCO)
    assert sem["mediana"] is None and sem["estado"] is None
    assert (m["totais"]["oficial"], m["totais"]["mercado"], m["totais"]["diferenca"]) == ("21530.21", "20991.19", "-539.02")
    alvenaria = next(i for i in m["itens"] if i["codigo"] == 103328)
    assert (alvenaria["custo_oficial"], alvenaria["custo_mercado"]) == ("108.34", "104.56")
    # custo por m²: 21.530,21 ÷ 60 m² = 358,84; CUB 2.000,00
    assert (m["cub"]["custo_m2"], m["cub"]["valor"], m["cub"]["projeto"]) == ("358.84", "2000.00", "R1-N")


def test_preco_antigo_aparece_desatualizado(casa):
    cliente, _, venda = casa
    ok(preco(cliente, "0.95", "nf", atras=200))
    bloco = next(i for i in ok(cliente.get(f"/api/orcamentos/{venda}/mercado"))["insumos"] if i["codigo"] == BLOCO)
    assert bloco["desatualizado"] is True


# ---------------------------------------------------------------- modo licitação

def obra_licitacao(cliente):
    obra = ok(cliente.post("/api/obras", json={"nome": "Escola municipal", "uf": "PI", "tipologia": "comercial",
                                              "modo": "licitacao", "base": "SINAPI", "mes": "2026-11", "regime": "SD"}))
    venda = obra["orcamentos"][0]["id"]
    ok(cliente.put(f"/api/orcamentos/{venda}/bdi", json={"geral": BDI_REFERENCIA}))
    etapa = ok(cliente.post(f"/api/orcamentos/{venda}/nos", json={"tipo": "grupo", "descricao": "Alvenaria"}))["novo_id"]
    ok(cliente.post(f"/api/orcamentos/{venda}/nos", json={"tipo": "item", "pai_id": etapa, "quantidade": "142.60",
                                                        "origem": {"tipo": "COMPOSICAO", "codigo": 103328}}))
    return obra, venda


def test_licitacao_bloqueia_troca_de_preco_oficial_por_mercado(cliente):
    obra, venda = obra_licitacao(cliente)
    tres_fontes(cliente)
    pedido = {"trocas": [{"insumo": BLOCO, "fonte": "mercado"}]}
    antes = ok(cliente.get(f"/api/orcamentos/{venda}"))["totais"]

    for aplicar in (False, True):  # nem a prévia passa: a troca é proibida
        r = cliente.post(f"/api/orcamentos/{venda}/trocas", json=pedido | {"aplicar": aplicar})
        assert r.status_code == 422 and "14.133" in r.json()["detail"]
    assert ok(cliente.get(f"/api/orcamentos/{venda}"))["totais"] == antes
    assert ok(cliente.get(f"/api/orcamentos/{venda}/trocas")) == []

    # a aba de mercado continua informativa: mostra a diferença, mas não deixa usar
    bloco = next(i for i in ok(cliente.get(f"/api/orcamentos/{venda}/mercado"))["insumos"] if i["codigo"] == BLOCO)
    assert bloco["mediana"] == "0.95" and bloco["pode_usar"] is False and "14.133" in bloco["motivo"]

    # no orçamento meta (custo real da HN) o preço de mercado pode entrar
    meta = criar_meta(cliente, obra)
    ok(cliente.post(f"/api/orcamentos/{meta}/trocas", json=pedido | {"aplicar": True}))
    assert linha(ok(cliente.get(f"/api/orcamentos/{meta}")), 103328)["custo_unitario"] == "104.56"
    assert ok(cliente.get(f"/api/orcamentos/{venda}"))["totais"] == antes


def test_licitacao_pede_justificativa_para_composicao_propria(cliente):
    _, venda = obra_licitacao(cliente)
    item = linha(ok(cliente.get(f"/api/orcamentos/{venda}")), 103328)
    r = cliente.post(f"/api/nos/{item['id']}/personalizar", json={"motivo": "perda menor"})
    assert r.status_code == 422 and "justificativa" in r.json()["detail"]
    ok(cliente.post(f"/api/nos/{item['id']}/personalizar",
                    json={"motivo": "perda menor", "justificativa": "Paginação de alvenaria aprovada no projeto"}))


# ---------------------------------------------------------------- composição HN e conferência

def test_composicao_hn_copiada_de_uma_oficial(casa):
    cliente, obra, _ = casa
    meta = criar_meta(cliente, obra)
    item = linha(ok(cliente.get(f"/api/orcamentos/{meta}")), 103328)
    r = ok(cliente.post(f"/api/nos/{item['id']}/personalizar", json={"motivo": "perda de bloco medida nas obras HN"}))
    hn = r["composicao_hn_id"]
    alvenaria = next(l for l in r["orcamento"]["linhas"] if l["id"] == item["id"])
    assert alvenaria["origem"]["tipo"] == "HN" and alvenaria["origem"]["codigo"] == "HN-0001"
    assert alvenaria["custo_unitario"] == "108.34"  # cópia fiel custa o mesmo que a oficial

    comp = ok(cliente.get(f"/api/composicoes-hn/{hn}", params={"orcamento": meta}))
    assert comp["origem"]["codigo"] == 103328 and comp["custo"] == "108.34" and len(comp["itens"]) == 6
    # coeficiente do bloco de 27,0638 para 25: 25 × 1,09 = 27,25 → 108,34 − 29,49 + 27,25 = 106,10
    itens = [i | {"coeficiente": "25"} if i["codigo"] == BLOCO else i for i in comp["itens"]]
    comp = ok(cliente.put(f"/api/composicoes-hn/{hn}", json={"itens": itens, "motivo": "perda de bloco medida nas obras HN"},
                          params={"orcamento": meta}))
    assert comp["custo"] == "106.10"
    assert any("27,0638" in a and "25" in a for a in comp["alteracoes"])  # origem registrada: de X para Y

    orc = ok(cliente.get(f"/api/orcamentos/{meta}"))  # o orçamento que usa a composição é recalculado
    alvenaria = next(l for l in orc["linhas"] if l["id"] == item["id"])
    assert (alvenaria["custo_unitario"], alvenaria["custo_total"]) == ("106.10", "15129.86")  # 142,60 × 106,10
    assert cliente.delete(f"/api/composicoes-hn/{hn}").status_code == 422  # em uso

    conf = ok(cliente.get(f"/api/orcamentos/{meta}/conferencia"))
    situacoes = {l["codigo"]: l["situacao"] for l in conf["linhas"]}
    assert situacoes == {94971: "confere", "HN-0001": "propria", 87878: "confere", 104658: "confere", 105002: "confere"}
    assert conf["resumo"] == {"confere": 4, "propria": 1}


def test_composicao_hn_do_zero_com_item_livre(casa):
    cliente, obra, venda = casa
    dados = {"descricao": "Limpeza final da obra", "unidade": "m2", "motivo": "serviço sem composição no SINAPI",
             "itens": [{"tipo": "COMPOSICAO", "codigo": 88316, "coeficiente": "0.5"},           # servente 23,66 → 11,83
                       {"tipo": "LIVRE", "descricao": "Kit de limpeza", "unidade": "un", "coeficiente": "0.1",
                        "preco": "35.00", "classe": "material", "fonte": "Cotação Casa do Construtor, 10/12/2026"}]}  # 3,50
    comp = ok(cliente.post("/api/composicoes-hn", json=dados, params={"orcamento": venda}))
    assert comp["codigo"] == "HN-0001" and comp["custo"] == "15.33"
    sem_fonte = dados | {"itens": [dados["itens"][1] | {"fonte": ""}]}
    assert cliente.post("/api/composicoes-hn", json=sem_fonte).status_code == 422  # todo preço guarda a fonte

    etapa = next(l for l in ok(cliente.get(f"/api/orcamentos/{venda}"))["linhas"] if l["tipo"] == "grupo")
    orc = ok(cliente.post(f"/api/orcamentos/{venda}/nos", json={
        "tipo": "item", "pai_id": etapa["id"], "quantidade": "60", "origem": {"tipo": "HN", "composicao_hn_id": comp["id"]}}))
    novo = next(l for l in orc["linhas"] if l["id"] == orc["novo_id"])
    # 15,33 × 1,2223 = 18,74; × 60 = 1.124,40; mão de obra 11,83 de 15,33
    assert (novo["custo_unitario"], novo["preco_unitario"], novo["preco_total"]) == ("15.33", "18.74", "1124.40")
    assert (novo["custo_mao_obra"], novo["custo_material"]) == ("11.83", "3.50")
    abc = ok(cliente.get(f"/api/orcamentos/{venda}/abc", params={"tipo": "insumos"}))
    assert any(l["descricao"] == "Kit de limpeza" for l in abc["linhas"])


def test_conferencia_aponta_preco_trocado(casa):
    cliente, obra, venda = casa
    conf = ok(cliente.get(f"/api/orcamentos/{venda}/conferencia"))
    assert conf["resumo"] == {"confere": 5} and conf["aprovado"] is True
    tres_fontes(cliente)
    ok(cliente.post(f"/api/orcamentos/{venda}/trocas", json={"trocas": [{"insumo": BLOCO, "fonte": "mercado"}], "aplicar": True}))
    conf = ok(cliente.get(f"/api/orcamentos/{venda}/conferencia"))
    alvenaria = next(l for l in conf["linhas"] if l["codigo"] == 103328)
    assert (alvenaria["situacao"], alvenaria["custo"], alvenaria["custo_oficial"]) == ("preco_trocado", "104.56", "108.34")
    assert "7271" in alvenaria["motivo"] and "1,09" in alvenaria["motivo"] and "0,95" in alvenaria["motivo"]


def test_data_base_nova_mantem_trocas_e_gera_revisao(casa):
    cliente, obra, venda = casa
    tres_fontes(cliente)
    ok(cliente.post(f"/api/orcamentos/{venda}/trocas", json={"trocas": [{"insumo": BLOCO, "fonte": "mercado"}], "aplicar": True}))
    r = ok(cliente.post(f"/api/orcamentos/{venda}/reajustar", json={"mes": "2026-11", "regime": "CD", "motivo": "regime"}))
    alvenaria = linha(r["orcamento"], 103328)
    assert alvenaria["preco_trocado"] is True and alvenaria["origem"]["regime"] == "CD"
    assert len(ok(cliente.get(f"/api/orcamentos/{venda}/revisoes"))) == 2


# ---------------------------------------------------------------- cadastro de mercado e relatórios

def test_fornecedores(cliente):
    f = ok(cliente.post("/api/mercado/fornecedores", json={"nome": "Cerâmica Teresina", "cnpj": "00.000.000/0001-00",
                                                            "cidade": "Teresina", "contato": "(86) 0000-0000",
                                                            "familias": "blocos, telhas"}))
    assert cliente.post("/api/mercado/fornecedores", json={"nome": " "}).status_code == 422
    ok(cliente.put(f"/api/mercado/fornecedores/{f['id']}", json={"contato": "vendas@exemplo.com"}))
    assert ok(cliente.get("/api/mercado/fornecedores"))[0]["contato"] == "vendas@exemplo.com"
    ok(cliente.delete(f"/api/mercado/fornecedores/{f['id']}"))
    assert ok(cliente.get("/api/mercado/fornecedores")) == []


def test_relatorios_da_fase_3(casa):
    cliente, obra, venda = casa
    meta = criar_meta(cliente, obra)
    tres_fontes(cliente)
    for orc, qual in ((venda, "sintetico"), (meta, "sintetico"), (venda, "margem"), (venda, "mercado"), (venda, "conferencia")):
        r = cliente.get(f"/api/orcamentos/{orc}/pdf/{qual}")
        assert r.status_code == 200 and r.content[:5] == b"%PDF-", (qual, r.text[:200])
    for qual in ("margem", "mercado", "conferencia"):
        r = cliente.get(f"/api/orcamentos/{venda}/excel/{qual}")
        assert r.status_code == 200 and r.content[:2] == b"PK", qual
