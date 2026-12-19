"""Painel da obra: três sinais (prazo, custo, compras e restrições) para ver de longe como a obra está."""
from conftest import ok
from test_fase5 import criar_meta, folhas, gerar


def _painel(cliente, obra):
    return ok(cliente.get(f"/api/obras/{obra['id']}/painel"))


def test_obra_so_orcada_mostra_lucro_e_pede_cronograma(casa):
    cliente, obra, _ = casa
    p = _painel(cliente, obra)
    assert p["fase"] == "orcamento"
    assert p["prazo"]["estado"] is None and p["prazo"]["aba"] == "planejamento"
    assert p["custo"]["estado"] in ("ok", "atencao", "problema")
    assert "lucro previsto" in p["custo"]["valor"]
    assert p["compras"]["estado"] is None


def test_obra_planejada_e_em_andamento(casa):
    cliente, obra, _ = casa
    criar_meta(cliente, obra)
    fs = folhas(ok(gerar(cliente, obra)))
    ok(cliente.post(f"/api/obras/{obra['id']}/planejamento/linhas-base", json={"nome": "Contrato"}))
    p = _painel(cliente, obra)
    assert p["fase"] == "planejada"
    assert p["prazo"]["estado"] == "ok" and "término" in p["prazo"]["valor"]
    assert p["compras"]["estado"] in ("ok", "atencao", "problema")
    # medição atrasada e gasto acima do que foi feito
    ok(cliente.post(f"/api/obras/{obra['id']}/avancos",
                    json={"data": "2030-01-01", "avancos": [{"tarefa_id": fs[0]["id"], "percentual": "10"}]}))
    ok(cliente.post(f"/api/obras/{obra['id']}/gastos",
                    json={"data": "2030-01-01", "descricao": "Folha", "categoria": "mao_obra", "valor": "50000"}))
    p = ok(cliente.get(f"/api/obras/{obra['id']}/painel", params={"hoje": "2030-01-01"}))
    assert p["fase"] == "em_obra"
    assert p["prazo"]["estado"] == "problema" and p["prazo"]["aba"] == "acompanhamento"
    assert p["custo"]["estado"] == "problema" and "IDC" in p["custo"]["valor"]


def test_painel_de_todas_as_obras(casa):
    cliente, obra, _ = casa
    lista = ok(cliente.get("/api/painel"))
    assert [x["obra_id"] for x in lista] == [obra["id"]]
    assert {"prazo", "custo", "compras", "nome"} <= set(lista[0])
