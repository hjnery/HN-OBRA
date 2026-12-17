"""Obra e orçamento de venda de ponta a ponta, pela API, sobre a amostra real do SINAPI-PI 11/2026."""

import sqlite3

from conftest import BDI_REFERENCIA, ok

from hnobra.dados.banco import COLUNAS_PADRAO


def _orc(cliente, orc):
    return ok(cliente.get(f"/api/orcamentos/{orc}"))


def _por_numero(orcamento):
    return {l["numero"]: l for l in orcamento["linhas"]}


def test_casa_terrea_bate_com_o_calculo_manual(casa):
    cliente, obra, orc = casa
    o = _orc(cliente, orc)
    n = _por_numero(o)
    assert list(n) == ["1", "1.1", "2", "2.1", "2.2", "3", "3.1", "3.2"]
    assert o["bdi"]["geral"]["bdi"] == "22.23"
    # planilha de referência em tests/test_orcamento.py
    assert [(n[k]["custo_unitario"], n[k]["preco_unitario"], n[k]["preco_total"]) for k in
            ("1.1", "2.1", "2.2", "3.1", "3.2")] == [
        ("687.27", "840.05", "3654.22"), ("108.34", "132.42", "18883.09"), ("5.80", "7.09", "2022.07"),
        ("154.98", "189.43", "710.36"), ("855.97", "1046.25", "1046.25")]
    assert [n[k]["preco_total"] for k in ("1", "2", "3")] == ["3654.22", "20905.16", "1756.61"]
    assert o["totais"] == {"custo_total": "21530.21", "valor_bdi": "4785.78", "preco_total": "26315.99",
                           "preco_total_mao_obra": o["totais"]["preco_total_mao_obra"],
                           "preco_total_material": o["totais"]["preco_total_material"]}


def test_todo_preco_guarda_a_origem(casa):
    cliente, _, orc = casa
    item = _por_numero(_orc(cliente, orc))["2.1"]
    assert item["origem"] == {"tipo": "COMPOSICAO", "base": "SINAPI", "uf": "PI", "mes": "2026-11", "regime": "SD",
                              "codigo": 103328}
    assert item["unidade"] == "M2" and item["descricao"].startswith("ALVENARIA DE VEDAÇÃO")
    # mão de obra + material e equipamento = custo publicado
    assert item["custo_mao_obra"] == "68.42" and item["custo_material"] == "39.88" and item["custo_equipamento"] == "0.04"


def test_obra_exige_data_base_importada_e_codigo_existente(cliente, casa):
    r = cliente.post("/api/obras", json={"nome": "X", "uf": "PI", "base": "SINAPI", "mes": "2020-01", "regime": "SD"})
    assert r.status_code == 422 and "não foi importad" in r.json()["detail"]
    _, _, orc = casa
    etapa = _orc(cliente, orc)["linhas"][0]["id"]
    r = cliente.post(f"/api/orcamentos/{orc}/nos", json={"tipo": "item", "pai_id": etapa,
                                                        "origem": {"tipo": "COMPOSICAO", "codigo": 999999}})
    assert r.status_code == 404
    r = cliente.post(f"/api/orcamentos/{orc}/nos", json={"tipo": "item", "origem": {"tipo": "COMPOSICAO", "codigo": 87878}})
    assert r.status_code == 422 and "etapa" in r.json()["detail"]


def test_insumo_direto_como_item(casa):
    cliente, _, orc = casa
    etapa = _orc(cliente, orc)["linhas"][0]["id"]
    o = ok(cliente.post(f"/api/orcamentos/{orc}/nos", json={
        "tipo": "item", "pai_id": etapa, "quantidade": "2", "origem": {"tipo": "INSUMO", "codigo": 37395}}))
    item = _por_numero(o)["1.2"]
    assert item["custo_unitario"] == "46.23" and item["origem"]["tipo"] == "INSUMO"


def test_mover_excluir_e_duplicar_renumeram(casa):
    cliente, _, orc = casa
    n = _por_numero(_orc(cliente, orc))
    chapisco, estrutura = n["2.2"]["id"], n["1"]["id"]
    o = ok(cliente.post(f"/api/nos/{chapisco}/mover", json={"pai_id": estrutura, "posicao": 0}))
    n = _por_numero(o)
    assert n["1.1"]["id"] == chapisco and n["1.2"]["origem"]["codigo"] == 94971 and "2.2" not in n
    assert o["totais"]["preco_total"] == "26315.99"  # mover não muda o total

    o = ok(cliente.post(f"/api/nos/{chapisco}/duplicar"))
    n = _por_numero(o)
    assert n["1.2"]["origem"]["codigo"] == 87878 and n["1.2"]["id"] != chapisco and n["1.3"]["origem"]["codigo"] == 94971

    o = ok(cliente.delete(f"/api/nos/{n['2']['id']}"))  # exclui a etapa 2 inteira
    n = _por_numero(o)
    assert n["2"]["descricao"] == "Calçada e acessibilidade" and list(n) == ["1", "1.1", "1.2", "1.3", "2", "2.1", "2.2"]

    o = ok(cliente.post(f"/api/nos/{n['2']['id']}/duplicar"))  # duplicar etapa leva os itens
    assert _por_numero(o)["3.2"]["origem"]["codigo"] == 105002


def test_editar_item_e_etapa_multiplicada(casa):
    cliente, _, orc = casa
    n = _por_numero(_orc(cliente, orc))
    o = ok(cliente.patch(f"/api/nos/{n['3.2']['id']}", json={"quantidade": "2,5", "memoria": "2 acessos + 1/2",
                                                              "descricao": "Rampa de acesso"}))
    item = _por_numero(o)["3.2"]
    assert (item["quantidade"], item["preco_total"], item["memoria"], item["descricao"]) == (
        "2.5", "2615.63", "2 acessos + 1/2", "Rampa de acesso")  # 1.046,25 × 2,5 = 2.615,625
    o = ok(cliente.patch(f"/api/nos/{n['3']['id']}", json={"multiplicador": "10"}))
    assert _por_numero(o)["3"]["preco_total"] == "33259.90"  # 10 × (710,36 + 2.615,63)
    assert o["totais"]["preco_total"] == "57819.28"
    r = cliente.patch(f"/api/nos/{n['3.2']['id']}", json={"quantidade": "abc"})
    assert r.status_code == 422


def test_bdi_diferenciado_e_sem_bdi_por_item(casa):
    cliente, _, orc = casa
    ok(cliente.put(f"/api/orcamentos/{orc}/bdi", json={"diferenciado": BDI_REFERENCIA | {"lucro": "0", "adm_central": "0"}}))
    n = _por_numero(_orc(cliente, orc))
    o = ok(cliente.patch(f"/api/nos/{n['3.2']['id']}", json={"bdi_tipo": "nenhum"}))
    assert _por_numero(o)["3.2"]["preco_unitario"] == "855.97"
    o = ok(cliente.patch(f"/api/nos/{n['3.2']['id']}", json={"bdi_tipo": "diferenciado"}))
    assert _por_numero(o)["3.2"]["bdi"] == o["bdi"]["diferenciado"]["bdi"] != "22.23"


def test_quantidade_por_local_com_repeticao(casa):
    cliente, obra, orc = casa
    locais = ok(cliente.put(f"/api/obras/{obra['id']}/locais", json=[
        {"nome": "Térreo", "tipo": "pavimento", "repeticao": 1},
        {"nome": "Tipo", "tipo": "pavimento", "repeticao": 10}]))["locais"]
    assert [l["nome"] for l in locais] == ["Térreo", "Tipo"]
    item = _por_numero(_orc(cliente, orc))["2.1"]["id"]
    o = ok(cliente.patch(f"/api/nos/{item}", json={"quantidades_local": [
        {"local_id": locais[0]["id"], "quantidade": "20.5"}, {"local_id": locais[1]["id"], "quantidade": "12"}]}))
    linha = _por_numero(o)["2.1"]
    assert linha["quantidade"] == "140.5"  # 20,5 × 1 + 12 × 10
    assert len(linha["quantidades_local"]) == 2
    # mudar a repetição do local refaz a quantidade
    locais[1]["repeticao"] = 5
    ok(cliente.put(f"/api/obras/{obra['id']}/locais", json=locais))
    assert _por_numero(_orc(cliente, orc))["2.1"]["quantidade"] == "80.5"


def test_bdi_com_alerta_fora_da_faixa(casa):
    cliente, _, orc = casa
    b = ok(cliente.get(f"/api/orcamentos/{orc}/bdi"))
    assert b["geral"]["bdi"] == "22.23" and all(a["estado"] == "ok" for a in b["geral"]["alertas"])
    b = ok(cliente.put(f"/api/orcamentos/{orc}/bdi", json={"geral": BDI_REFERENCIA | {"lucro": "12"}}))["bdi"]
    estados = {a["componente"]: a["estado"] for a in b["geral"]["alertas"]}
    assert estados["lucro"] == "atencao" and estados["bdi"] == "erro" and estados["risco"] == "ok"
    assert cliente.put(f"/api/orcamentos/{orc}/bdi", json={"geral": BDI_REFERENCIA | {"iss": "100"}}).status_code == 422


def test_revisao_congelada_e_comparativo(casa):
    cliente, _, orc = casa
    assert _orc(cliente, orc)["pendente_revisao"] is True
    r00 = ok(cliente.post(f"/api/orcamentos/{orc}/revisoes", json={"motivo": "Emissão inicial"}))
    assert (r00["rotulo"], r00["preco_total"]) == ("R00", "26315.99")
    assert _orc(cliente, orc)["pendente_revisao"] is False

    n = _por_numero(_orc(cliente, orc))
    ok(cliente.patch(f"/api/nos/{n['2.2']['id']}", json={"quantidade": "300"}))
    ok(cliente.delete(f"/api/nos/{n['3.2']['id']}"))
    assert _orc(cliente, orc)["pendente_revisao"] is True
    r01 = ok(cliente.post(f"/api/orcamentos/{orc}/revisoes", json={"motivo": "Ajuste do chapisco; rampa retirada"}))
    assert r01["rotulo"] == "R01"

    revisoes = ok(cliente.get(f"/api/orcamentos/{orc}/revisoes"))
    assert [(r["rotulo"], r["preco_total"]) for r in revisoes] == [("R00", "26315.99"), ("R01", "25374.67")]
    # a cópia da R00 continua com o chapisco de 285,20 m² e a rampa
    copia = ok(cliente.get(f"/api/orcamentos/{orc}/revisoes/0"))
    antigos = _por_numero(copia)
    assert antigos["2.2"]["quantidade"] == "285.20" and "3.2" in antigos and copia["totais"]["preco_total"] == "26315.99"

    comp = ok(cliente.get(f"/api/orcamentos/{orc}/comparativo", params={"de": "0", "para": "1"}))
    assert {(d["situacao"], (d["depois"] or d["antes"])["numero"]) for d in comp["diferencas"]} == {
        ("alterado", "2.2"), ("excluido", "3.2")}
    assert comp["dif_total"] == "-941.32" and comp["motivo"] == "Ajuste do chapisco; rampa retirada"
    assert ok(cliente.get(f"/api/orcamentos/{orc}/comparativo", params={"de": "1", "para": "atual"}))["diferencas"] == []
    assert cliente.post(f"/api/orcamentos/{orc}/revisoes", json={"motivo": " "}).status_code == 422


def test_historico_registra_o_que_mudou(casa):
    cliente, _, orc = casa
    n = _por_numero(_orc(cliente, orc))
    ok(cliente.patch(f"/api/nos/{n['2.2']['id']}", json={"quantidade": "300"}))
    h = ok(cliente.get(f"/api/orcamentos/{orc}/historico"))
    assert (h[0]["campo"], h[0]["antes"], h[0]["depois"]) == ("quantidade", "285.20", "300")
    assert "CHAPISCO" in h[0]["descricao"]


def test_trocar_regime_gera_revisoes_e_preserva_a_anterior(casa):
    """Reajuste da data-base (aqui: mesmo mês, regime desonerado) nunca altera a revisão anterior."""
    cliente, _, orc = casa
    r = ok(cliente.post(f"/api/orcamentos/{orc}/reajustar", json={"mes": "2026-11", "regime": "CD",
                                                                 "motivo": "Edital pede desonerado"}))
    assert r["sem_preco"] == []
    o = r["orcamento"]
    assert o["regime"] == "CD" and o["totais"]["preco_total"] != "26315.99"
    assert all(l["origem"]["regime"] == "CD" for l in o["linhas"] if l["tipo"] == "item")
    revisoes = ok(cliente.get(f"/api/orcamentos/{orc}/revisoes"))
    assert [r["rotulo"] for r in revisoes] == ["R00", "R01"]
    assert revisoes[0]["preco_total"] == "26315.99" and revisoes[1]["preco_total"] == o["totais"]["preco_total"]
    assert revisoes[1]["motivo"] == "Edital pede desonerado"
    r = cliente.post(f"/api/orcamentos/{orc}/reajustar", json={"mes": "2027-01", "regime": "CD", "motivo": "x"})
    assert r.status_code == 422


def test_total_nos_dois_regimes(casa):
    cliente, _, orc = casa
    r = ok(cliente.get(f"/api/orcamentos/{orc}/regimes"))
    assert r["SD"]["preco_total"] == "26315.99" and r["SD"]["atual"] is True
    assert r["CD"]["preco_total"] != r["SD"]["preco_total"] and r["CD"]["sem_preco"] == 0


def test_curva_abc_de_servicos_e_de_insumos(casa):
    cliente, _, orc = casa
    s = ok(cliente.get(f"/api/orcamentos/{orc}/abc", params={"tipo": "servicos"}))
    assert [(l["codigo"], l["faixa"]) for l in s["linhas"]] == [
        (103328, "A"), (94971, "B"), (87878, "B"), (105002, "C"), (104658, "C")]
    assert s["linhas"][0]["valor"] == "18883.09" and s["linhas"][-1]["acumulado"] == "100.00"
    assert s["total"] == "26315.99"

    i = ok(cliente.get(f"/api/orcamentos/{orc}/abc", params={"tipo": "insumos"}))
    valores = [float(l["valor"]) for l in i["linhas"]]
    assert valores == sorted(valores, reverse=True) and i["linhas"][0]["faixa"] == "A"
    assert all(l["quantidade"] and l["unidade"] for l in i["linhas"])
    # a soma dos insumos difere do custo direto só pelos truncamentos do SINAPI (centavos por composição)
    assert abs(float(i["total"]) - 21530.21) < 0.005 * 21530.21


def test_exclusao_logica_da_obra(casa):
    cliente, obra, _ = casa
    assert len(ok(cliente.get("/api/obras"))) == 1
    assert ok(cliente.get("/api/obras"))[0]["preco_total"] == "26315.99"
    ok(cliente.patch(f"/api/obras/{obra['id']}", json={"situacao": "contratada", "area": "62,5"}))
    assert ok(cliente.get(f"/api/obras/{obra['id']}"))["area"] == "62.5"
    ok(cliente.delete(f"/api/obras/{obra['id']}"))
    assert ok(cliente.get("/api/obras")) == []
    assert cliente.get(f"/api/obras/{obra['id']}").status_code == 404


def test_toda_tabela_tem_as_colunas_padrao(casa, tmp_path):
    con = sqlite3.connect(tmp_path / "obras.sqlite")
    tabelas = [t for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    assert {"obra", "local", "orcamento", "bdi", "item_eap", "item_orcamento", "quantidade_local", "revisao",
            "historico_alteracao"} <= set(tabelas)
    for t in tabelas:
        assert set(COLUNAS_PADRAO) <= {c[1] for c in con.execute(f"PRAGMA table_info({t})")}, t


def test_desfazer_exclusao_devolve_tudo_ao_lugar(casa):
    cliente, _, orc = casa
    antes = _orc(cliente, orc)
    n = _por_numero(antes)
    etapa, item = n["2"]["id"], n["3.1"]["id"]
    ok(cliente.delete(f"/api/nos/{etapa}"))
    o = ok(cliente.post(f"/api/nos/{etapa}/restaurar"))
    assert [(l["numero"], l["id"]) for l in o["linhas"]] == [(l["numero"], l["id"]) for l in antes["linhas"]]
    assert o["totais"] == antes["totais"]
    ok(cliente.delete(f"/api/nos/{item}"))
    assert _por_numero(ok(cliente.post(f"/api/nos/{item}/restaurar")))["3.1"]["id"] == item
    assert cliente.post(f"/api/nos/{item}/restaurar").status_code == 422  # não está excluído
    # item cuja etapa foi excluída depois não volta sozinho
    ok(cliente.delete(f"/api/nos/{item}"))
    ok(cliente.delete(f"/api/nos/{n['3']['id']}"))
    r = cliente.post(f"/api/nos/{item}/restaurar")
    assert r.status_code == 422 and "etapa" in r.json()["detail"]
