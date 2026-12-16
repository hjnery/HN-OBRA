from decimal import Decimal as D

from hnobra.nucleo.revisao import comparar


def _i(id, numero, qtd, preco, total, descricao="serviço"):
    return {"id": id, "tipo": "item", "numero": numero, "descricao": descricao, "unidade": "M2",
            "quantidade": qtd, "preco_unitario": preco, "preco_total": total}


def test_comparativo_aponta_exatamente_as_diferencas():
    antes = [{"id": "e1", "tipo": "grupo", "numero": "1", "descricao": "Etapa", "preco_total": "1000.00"},
             _i("a", "1.1", "10", "50.00", "500.00"), _i("b", "1.2", "5", "60.00", "300.00"),
             _i("c", "1.3", "2", "100.00", "200.00")]
    depois = [{"id": "e1", "tipo": "grupo", "numero": "1", "descricao": "Etapa", "preco_total": "1190.00"},
              _i("a", "1.1", "10", "50.00", "500.00"),  # igual: não aparece
              _i("b", "1.2", "8", "60.00", "480.00"),  # quantidade mudou
              _i("d", "1.3", "3", "70.00", "210.00")]  # c saiu, d entrou
    difs = {d.id: d for d in comparar(antes, depois)}
    assert set(difs) == {"b", "c", "d"}
    assert difs["b"].situacao == "alterado"
    assert (difs["b"].dif_quantidade, difs["b"].dif_preco, difs["b"].dif_total) == (D("3"), D("0.00"), D("180.00"))
    assert difs["c"].situacao == "excluido" and difs["c"].dif_total == D("-200.00")
    assert difs["d"].situacao == "incluido" and difs["d"].dif_total == D("210.00")
    assert sum(d.dif_total for d in difs.values()) == D("190.00")


def test_sem_diferenca_lista_vazia():
    linhas = [_i("a", "1.1", "10", "50.00", "500.00")]
    assert comparar(linhas, [dict(l) for l in linhas]) == []


def test_mudanca_de_descricao_conta():
    d = comparar([_i("a", "1.1", "1", "1.00", "1.00")], [_i("a", "1.1", "1", "1.00", "1.00", "outro nome")])
    assert d[0].situacao == "alterado" and d[0].dif_total == D("0.00")
