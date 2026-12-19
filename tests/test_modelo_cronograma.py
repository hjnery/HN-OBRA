"""Salvar o cronograma de uma obra como modelo de sequência e usá-lo na próxima obra do mesmo tipo."""
from conftest import ok
from test_fase5 import criar_meta, gerar


def test_salvar_como_modelo_e_gerar_outra_obra_por_ele(casa):
    cliente, obra, _ = casa
    criar_meta(cliente, obra)
    p = ok(gerar(cliente, obra, agrupamento="etapa", sequencia="construtiva"))
    etapas = [t["nome"] for t in p["tarefas"] if t["nivel"] == 0]
    m = ok(cliente.post(f"/api/obras/{obra['id']}/modelo-sequencia", json={"nome": "Casa térrea HN"}))
    assert m["tipologia"] == obra["tipologia"]
    assert [a["nome"] for a in m["atividades"]] == etapas
    assert m["dependencias"], "as ligações entre etapas viram dependências do modelo"
    # mesmo nome e tipologia: substitui, não duplica
    ok(cliente.post(f"/api/obras/{obra['id']}/modelo-sequencia", json={"nome": "Casa térrea HN"}))
    assert sum(1 for x in ok(cliente.get("/api/modelos-sequencia")) if x["nome"] == "Casa térrea HN") == 1
    # gerar de novo pelo modelo liga as etapas e não deixa atividade sem par
    q = ok(gerar(cliente, obra, agrupamento="etapa", sequencia="modelo", modelo_id=m["id"], substituir=True))
    assert q["dependencias"]
    assert not any(a["tipo"] == "modelo" for a in q["avisos"])


def test_modelo_sem_cronograma_ou_sem_nome_e_recusado(casa):
    cliente, obra, _ = casa
    r = cliente.post(f"/api/obras/{obra['id']}/modelo-sequencia", json={"nome": "X"})
    assert r.status_code == 422
    criar_meta(cliente, obra)
    ok(gerar(cliente, obra))
    assert cliente.post(f"/api/obras/{obra['id']}/modelo-sequencia", json={"nome": " "}).status_code == 422
