"""Colar do Excel: linhas copiadas da planilha (código e quantidade) viram itens do orçamento, com prévia."""

from decimal import Decimal as D

from conftest import ok
from hnobra.nucleo.colar import ler

COLADO = ("Código\tDescrição\tUn\tQuantidade\r\n"
          "103328\tALVENARIA DE VEDAÇÃO 9X19X19\tM2\t1.234,56\r\n"
          "87878\t50\r\n"
          "\r\n"
          "94971;4,35\r\n"
          "103328\tsem quantidade\r\n"
          "87878\tCHAPISCO\tM2\t0\r\n"
          "88309\t12.5\n")


def test_le_codigo_e_quantidade_de_cada_linha():
    linhas = ler(COLADO, "SINAPI")
    assert [(l.n, l.codigo, l.quantidade, l.problema) for l in linhas] == [
        (1, None, None, "sem código de composição ou insumo"),         # cabeçalho
        (2, 103328, D("1234.56"), ""),                                # número como o Excel em português mostra
        (3, 87878, D("50"), ""),
        (5, 94971, D("4.35"), ""),                                    # separado por ponto e vírgula (CSV)
        (6, 103328, None, "sem quantidade"),
        (7, 87878, None, "quantidade precisa ser maior que zero"),
        (8, 88309, D("12.5"), ""),                                    # sem vírgula, o ponto é decimal
    ]


def test_codigo_do_sicro_e_texto_vazio():
    assert [(l.codigo, l.quantidade) for l in ler("4011209\t7.000,00\nM0191\t3", "SICRO")] == [(4011209, D("7000.00")), (20191, D("3"))]
    assert ler("  \n\n", "SINAPI") == []


def test_colar_mostra_a_previa_e_so_grava_tudo_ou_nada(casa):
    cliente, _, orc = casa
    antes = ok(cliente.get(f"/api/orcamentos/{orc}"))
    etapa = next(l for l in antes["linhas"] if l["descricao"] == "Estrutura")
    texto = "Código\tQtd\n87878\t50\n999999\t2\n94971\t1,5\n"
    p = ok(cliente.post(f"/api/orcamentos/{orc}/colar", json={"texto": texto, "pai_id": etapa["id"]}))
    assert p["aplicado"] is False and [l["situacao"] for l in p["linhas"]] == ["ignorada", "entra", "erro", "entra"]
    assert p["linhas"][1]["descricao"].startswith("CHAPISCO") and p["linhas"][1]["unidade"] == "M2"
    assert "999999" in p["linhas"][2]["detalhe"] and p["resumo"] == {"entra": 2, "erro": 1, "ignorada": 1}
    assert ok(cliente.get(f"/api/orcamentos/{orc}"))["totais"] == antes["totais"]            # prévia não grava
    # com erro, não aplica nada
    r = cliente.post(f"/api/orcamentos/{orc}/colar", json={"texto": texto, "pai_id": etapa["id"], "aplicar": True})
    assert r.status_code == 422 and "linha 3" in r.json()["detail"] and "nada foi colado" in r.json()["detail"]
    assert len(ok(cliente.get(f"/api/orcamentos/{orc}"))["linhas"]) == len(antes["linhas"])
    # sem o erro, entra tudo na etapa escolhida, na ordem colada
    bom = "87878\t50\n94971\t1,5\n"
    depois = ok(cliente.post(f"/api/orcamentos/{orc}/colar", json={"texto": bom, "pai_id": etapa["id"], "aplicar": True}))
    assert depois["aplicado"] is True
    o = depois["orcamento"]
    novos = [l for l in o["linhas"] if l["pai"] == etapa["id"]][-2:]
    assert [(l["origem"]["codigo"], l["quantidade"]) for l in novos] == [(87878, "50"), (94971, "1.5")]
    velho = next(l for l in antes["linhas"] if l["tipo"] == "item" and l["origem"]["codigo"] == 87878)
    assert novos[0]["custo_unitario"] == velho["custo_unitario"]
    # nada para colar e etapa inexistente
    r = cliente.post(f"/api/orcamentos/{orc}/colar", json={"texto": "abc\tdef", "pai_id": etapa["id"], "aplicar": True})
    assert r.status_code == 422 and "nenhuma linha" in r.json()["detail"]
