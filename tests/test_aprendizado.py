"""Aprendizado: a obra medida sugere a produtividade da equipe HN; só vale depois de levada à Base HN."""
from datetime import date
from decimal import Decimal as D

from conftest import ok
from test_fase5 import criar_meta, folhas, gerar


def _rapida(p):
    return next(t for t in folhas(p) if t["calculavel"] and t["duracao"] >= 4 and t["itens"])


def test_tarefa_concluida_antes_sugere_produtividade_maior_e_so_vale_aprovada(casa):
    cliente, obra, _ = casa
    criar_meta(cliente, obra)
    p = ok(gerar(cliente, obra))
    t = _rapida(p)
    vazio = ok(cliente.get(f"/api/obras/{obra['id']}/aprendizado", params={"hoje": "2027-12-31"}))
    assert vazio["sugestoes"] == []
    inicio = date.fromisoformat(t["inicio"])
    # concluída no 2º dia útil de uma tarefa prevista para 4 ou mais
    datas = [d for d in (date.fromordinal(inicio.toordinal() + i) for i in range(10)) if d.weekday() < 5]
    ok(cliente.post(f"/api/obras/{obra['id']}/avancos", json={"data": datas[1].isoformat(), "avancos": [
        {"tarefa_id": t["id"], "percentual": "100", "inicio_real": inicio.isoformat()}]}))
    r = ok(cliente.get(f"/api/obras/{obra['id']}/aprendizado", params={"hoje": "2027-12-31"}))
    s = next(x for x in r["sugestoes"] if x["tarefa_id"] == t["id"])
    assert D(s["dias_reais"]) <= 2 and D(s["dias_previstos"]) > D(s["dias_reais"])
    servico = s["servicos"][0]
    assert D(servico["sugerida"]) > D(servico["atual"]) == D(100)
    # antes de levar, nada mudou na Base HN
    assert ok(cliente.get("/api/base-hn/produtividades"))["produtividades"] == []
    gravadas = ok(cliente.post(f"/api/obras/{obra['id']}/aprendizado", params={"hoje": "2027-12-31"},
                               json={"servicos": [{"tarefa_id": t["id"], "codigo": servico["codigo"]}]}))
    assert gravadas[0]["origem"] == "medicao" and D(gravadas[0]["produtividade"]) == D(servico["sugerida"])
    assert obra["nome"] in str(gravadas[0]["fonte"])
    # depois de levada, a sugestão continua a mesma (medida contra a base) e aparece como já levada
    depois = ok(cliente.get(f"/api/obras/{obra['id']}/aprendizado", params={"hoje": "2027-12-31"}))
    s2 = next(x for x in depois["sugestoes"] if x["tarefa_id"] == t["id"])["servicos"][0]
    assert s2["sugerida"] == servico["sugerida"] and s2["levada"] and D(s2["base_hn"]) == D(servico["sugerida"])


def test_sugestao_velha_e_recusada(casa):
    cliente, obra, _ = casa
    criar_meta(cliente, obra)
    ok(gerar(cliente, obra))
    r = cliente.post(f"/api/obras/{obra['id']}/aprendizado", json={"servicos": [{"tarefa_id": "x", "codigo": 1}]})
    assert r.status_code == 422
