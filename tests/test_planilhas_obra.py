"""Planilhas e outros arquivos da obra: anexar, ler a planilha, comparar com o orçamento e levar os itens."""

import io

from openpyxl import Workbook

from conftest import ok


def _xlsx(linhas) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Orçamento"
    for l in linhas:
        ws.append(l)
    wb.create_sheet("Capa").append(["Prefeitura"])
    f = io.BytesIO()
    wb.save(f)
    return f.getvalue()


LICITADA = [
    ["Planilha licitada", None, None, None, None, None, None],
    ["ITEM", "CÓDIGO", "BANCO", "DESCRIÇÃO", "UNID", "QUANT", "PREÇO UNITÁRIO"],
    ["1", None, None, "ALVENARIA", None, None, None],
    ["1.1", 87878, "SINAPI", "Chapisco", "M2", 300, "5,00"],
    ["1.2", 103328, "SINAPI", "Alvenaria", "M2", "142,60", 100],
    ["2", None, None, "OUTROS", None, None, None],
    ["2.1", "CPU-01", "PRÓPRIA", "Placa da obra", "UN", 1, 850],
    [None, None, None, "TOTAL", None, None, None],
]


def _anexar(cliente, obra, nome, conteudo):
    return cliente.post(f"/api/obras/{obra['id']}/arquivos", files={"arquivo": (nome, conteudo)})


def test_arquivos_gerais_ficam_separados_dos_projetos(casa):
    cliente, obra, _ = casa
    a = ok(_anexar(cliente, obra, "licitada.xlsx", _xlsx(LICITADA)))
    ok(_anexar(cliente, obra, "memorial.docx", b"PK\x03\x04 qualquer"))
    assert a["tipo"] == "arquivo" and a["planilha"] is True and a["nome"] == "licitada.xlsx"
    assert [x["nome"] for x in ok(cliente.get(f"/api/obras/{obra['id']}/arquivos"))] == ["licitada.xlsx", "memorial.docx"]
    assert ok(cliente.get(f"/api/obras/{obra['id']}/anexos")) == []          # projetos em PDF continuam à parte
    r = cliente.post(f"/api/obras/{obra['id']}/claude/analisar")             # planilha não conta como projeto
    assert r.status_code == 422
    baixado = cliente.get(f"/api/anexos/{a['id']}/arquivo")
    assert baixado.status_code == 200 and baixado.content[:2] == b"PK"
    assert "attachment" in baixado.headers["content-disposition"]
    assert _anexar(cliente, obra, "vazio.txt", b"").status_code == 422


def test_ler_planilha_sugere_o_mapa_e_mostra_o_que_entendeu(casa):
    cliente, obra, _ = casa
    a = ok(_anexar(cliente, obra, "licitada.xlsx", _xlsx(LICITADA)))
    p = ok(cliente.get(f"/api/anexos/{a['id']}/planilha"))
    assert p["abas"] == ["Orçamento", "Capa"] and p["aba"] == "Orçamento"
    assert p["mapa"]["descricao"] == 3 and p["inicio"] == 2
    assert p["linhas"][1][3] == "DESCRIÇÃO"
    r = p["leitura"]
    assert len(r["itens"]) == 3 and r["erros"] == [] and r["total"] == "16610.00"
    assert r["itens"][1]["quantidade"] == "142.60" and r["itens"][1]["etapa"] == "ALVENARIA"


def test_comparar_casa_codigo_por_codigo_com_o_orcamento(casa):
    cliente, obra, venda = casa
    a = ok(_anexar(cliente, obra, "licitada.xlsx", _xlsx(LICITADA)))
    ok(cliente.put(f"/api/anexos/{a['id']}/planilha", json={"aba": "Orçamento", "inicio": 2,
        "mapa": {"item": 0, "codigo": 1, "base": 2, "descricao": 3, "unidade": 4, "quantidade": 5, "preco_unitario": 6}}))
    c = ok(cliente.get(f"/api/anexos/{a['id']}/comparar", params={"orcamento": venda}))
    por_item = {l["item"]: l for l in c["linhas"]}
    chapisco = por_item["1.1"]
    assert chapisco["nosso"]["quantidade"] == "285.20" and chapisco["dif_quantidade_pct"] == "-4.93"
    assert chapisco["nosso"]["unitario"] and chapisco["dif_unitario_pct"] is not None
    assert por_item["2.1"]["nosso"] is None                       # composição própria da licitação: sem par
    assert {l["codigo"] for l in c["so_no_orcamento"]} == {"94971", "104658", "105002"}
    assert c["totais"]["planilha"] == "16610.00" and c["comparado"] == "preco_unitario"


def test_levar_os_itens_da_planilha_vira_proposta_com_previa(casa):
    cliente, obra, venda = casa
    a = ok(_anexar(cliente, obra, "licitada.xlsx", _xlsx(LICITADA)))
    l = ok(cliente.post(f"/api/anexos/{a['id']}/levar"))
    assert l["etapa"] == "orcar" and l["situacao"] == "concluida" and l["modelo"] == "planilha"
    conteudo = l["resultado"]["pacote"]["conteudo"]
    assert [i["composicao_sugerida"] for i in conteudo] == [{"base": "SINAPI", "codigo": "87878"},
                                                            {"base": "SINAPI", "codigo": "103328"}, None]
    assert "licitada.xlsx" in conteudo[0]["memoria"] and "850" in conteudo[2]["observacoes"]
    previa = ok(cliente.post(f"/api/leituras/{l['id']}/previa", json={"orcamento": "venda", "escolhas": {}}))
    assert previa  # a prévia de sempre decide o que entra; nada foi gravado no orçamento
    assert ok(cliente.get(f"/api/orcamentos/{venda}"))["totais"]["custo_total"] == "21530.21"


def test_planilha_com_quantidade_ilegivel_nao_e_levada(casa):
    cliente, obra, _ = casa
    ruim = LICITADA[:4] + [["1.2", 103328, "SINAPI", "Alvenaria", "M2", "cento e quarenta", 100]]
    a = ok(_anexar(cliente, obra, "ruim.xlsx", _xlsx(ruim)))
    assert ok(cliente.get(f"/api/anexos/{a['id']}/planilha"))["leitura"]["erros"] == ["linha 5: quantidade “cento e quarenta” não é número"]
    r = cliente.post(f"/api/anexos/{a['id']}/levar")
    assert r.status_code == 422 and "linha 5" in r.json()["detail"]


def test_csv_tambem_e_lido(casa):
    cliente, obra, _ = casa
    texto = "ITEM;CODIGO;DESCRICAO;UND;QUANT;PRECO UNIT\n1;;ALVENARIA;;;\n1.1;87878;Chapisco;M2;300;5,00\n"
    a = ok(_anexar(cliente, obra, "orcamento anterior.csv", texto.encode("cp1252")))
    p = ok(cliente.get(f"/api/anexos/{a['id']}/planilha"))
    assert p["leitura"]["itens"][0]["codigo"] == "87878" and p["leitura"]["total"] == "1500.00"
