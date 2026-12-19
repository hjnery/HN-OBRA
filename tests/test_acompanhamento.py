"""Acompanhamento da obra: avanço físico, gastos reais, previsto × real, projeção e reprogramação."""
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal as D

import pytest

from conftest import ok
from test_fase5 import criar_meta, folhas, gerar


@pytest.fixture
def obra_em_andamento(casa):
    """Casa com meta, cronograma em série e linha de base. Devolve (cliente, obra, plano)."""
    cliente, obra, _ = casa
    criar_meta(cliente, obra)
    p = ok(gerar(cliente, obra))
    p = ok(cliente.post(f"/api/obras/{obra['id']}/planejamento/linhas-base", json={"nome": "Contrato"}))
    return cliente, obra, p


def _situacao(cliente, obra, corte):
    return ok(cliente.get(f"/api/obras/{obra['id']}/acompanhamento", params={"corte": corte}))


def _avanco(cliente, obra, data, *pares):
    return cliente.post(f"/api/obras/{obra['id']}/avancos",
                        json={"data": data, "avancos": [{"tarefa_id": t, "percentual": p} for t, p in pares]})


def test_sem_avanco_o_real_e_zero_e_o_previsto_segue_a_linha_de_base(obra_em_andamento):
    cliente, obra, p = obra_em_andamento
    primeira = folhas(p)[0]
    s = _situacao(cliente, obra, primeira["termino"])
    assert s["base"]["nome"] == "Contrato"
    assert D(s["indicadores"]["fisico_real"]) == 0 and D(s["indicadores"]["fisico_previsto"]) > 0
    linha = next(t for t in s["tarefas"] if t["id"] == primeira["id"])
    assert D(linha["previsto"]) == 100 and D(linha["real"]) == 0 and linha["estado"] == "problema"


def test_avanco_lancado_entra_no_valor_agregado(obra_em_andamento):
    cliente, obra, p = obra_em_andamento
    primeira, segunda = folhas(p)[:2]
    ok(_avanco(cliente, obra, primeira["termino"], (primeira["id"], "100"), (segunda["id"], "50")))
    s = _situacao(cliente, obra, primeira["termino"])
    esperado = D(primeira["custo_meta"]) + D(segunda["custo_meta"]) / 2
    assert D(s["indicadores"]["agregado"]) == esperado.quantize(D("0.01"))
    assert D(s["indicadores"]["idp"]) > 1          # adiantada: metade da segunda já feita
    assert s["curva"][-1]["data"] == primeira["termino"]


def test_avanco_nao_volta_atras_nem_passa_de_100(obra_em_andamento):
    cliente, obra, p = obra_em_andamento
    t = folhas(p)[0]
    d1 = t["inicio"]
    d2 = (date.fromisoformat(d1) + timedelta(days=7)).isoformat()
    ok(_avanco(cliente, obra, d1, (t["id"], "60")))
    r = _avanco(cliente, obra, d2, (t["id"], "40"))
    assert r.status_code == 422 and "60" in r.json()["detail"]
    assert _avanco(cliente, obra, d2, (t["id"], "120")).status_code == 422
    # na mesma data, corrige o lançamento
    ok(_avanco(cliente, obra, d1, (t["id"], "30")))
    linha = next(x for x in _situacao(cliente, obra, d1)["tarefas"] if x["id"] == t["id"])
    assert D(linha["real"]) == 30


def test_gastos_reais_e_indice_de_custo(obra_em_andamento):
    cliente, obra, p = obra_em_andamento
    t = folhas(p)[0]
    ok(_avanco(cliente, obra, t["termino"], (t["id"], "100")))
    gasto = D(t["custo_meta"]) * D("1.25")
    ok(cliente.post(f"/api/obras/{obra['id']}/gastos", json={
        "data": t["termino"], "descricao": "Concreto usinado", "categoria": "material", "valor": str(gasto),
        "tarefa_id": t["id"], "fornecedor": "Concreteira", "documento": "NF 123"}))
    s = _situacao(cliente, obra, t["termino"])
    assert D(s["indicadores"]["real"]) == gasto.quantize(D("0.01"), rounding=ROUND_HALF_UP)
    assert D(s["indicadores"]["idc"]) == D("0.80") and s["estados"]["custo"] == "problema"
    assert s["gastos"][0]["documento"] == "NF 123"
    r = cliente.post(f"/api/obras/{obra['id']}/gastos", json={"data": t["termino"], "descricao": "x", "valor": "-1"})
    assert r.status_code == 422


def test_projecao_e_reprogramacao_a_partir_da_data_de_corte(obra_em_andamento):
    cliente, obra, p = obra_em_andamento
    primeira, longa = folhas(p)[:2]
    # na data em que a tarefa longa devia terminar, só metade foi feita: a obra atrasa
    corte = longa["termino"]
    ok(_avanco(cliente, obra, primeira["termino"], (primeira["id"], "100")))
    ok(_avanco(cliente, obra, corte, (longa["id"], "50")))
    s = _situacao(cliente, obra, corte)
    assert s["projecao"]["termino_projetado"] > s["projecao"]["termino_base"]
    previa = ok(cliente.post(f"/api/obras/{obra['id']}/reprogramar", json={"data": corte, "aplicar": False}))
    assert previa["termino_depois"] == s["projecao"]["termino_projetado"] and previa["atraso_dias"] > 0
    assert ok(cliente.get(f"/api/obras/{obra['id']}/planejamento"))["prazo"]["termino"] == previa["termino_antes"]
    novo = ok(cliente.post(f"/api/obras/{obra['id']}/reprogramar", json={"data": corte, "aplicar": True}))
    assert novo["prazo"]["termino"] == previa["termino_depois"] and novo["status_em"] == corte
    assert any("reprograma" in b["nome"].lower() for b in novo["linhas_base"])
    t = {x["id"]: x for x in novo["tarefas"]}
    assert t[longa["id"]]["inicio"] == longa["inicio"]        # o início real continua o de antes
    assert t[primeira["id"]]["inicio"] == primeira["inicio"] and t[primeira["id"]]["termino"] == primeira["termino"]


def test_relatorio_mensal_para_o_cliente_em_pdf(obra_em_andamento):
    cliente, obra, p = obra_em_andamento
    t = folhas(p)[0]
    ok(_avanco(cliente, obra, t["termino"], (t["id"], "100")))
    r = cliente.get(f"/api/obras/{obra['id']}/pdf/andamento",
                    params={"corte": t["termino"], "observacoes": "Fundação liberada pela fiscalização."})
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content[:4] == b"%PDF" and len(r.content) > 5000


def test_previsto_nunca_passa_de_100(obra_em_andamento):
    cliente, obra, p = obra_em_andamento
    s = ok(cliente.get(f"/api/obras/{obra['id']}/acompanhamento", params={"corte": "2027-12-31"}))
    for t in s["tarefas"]:
        assert D(t["previsto"]) == D(100)
    assert D(s["indicadores"]["fisico_previsto"]) == D(100)
    meio = ok(cliente.get(f"/api/obras/{obra['id']}/acompanhamento", params={"corte": "2026-11-10"}))
    assert all(D(t["previsto"]) <= 100 for t in meio["tarefas"])
