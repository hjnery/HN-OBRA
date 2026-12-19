"""Curto prazo: plano de 6 semanas com restrições, plano semanal com PPC e planilha do encarregado."""
import io
from datetime import date, timedelta
from decimal import Decimal as D

import openpyxl
import pytest

from conftest import ok
from test_fase5 import criar_meta, folhas, gerar


@pytest.fixture
def obra(casa):
    cliente, obra, _ = casa
    criar_meta(cliente, obra)
    p = ok(gerar(cliente, obra))
    return cliente, obra, folhas(p)


def _segunda(iso):
    d = date.fromisoformat(iso)
    return d - timedelta(days=d.weekday())


def _lookahead(cliente, obra, inicio, semanas=6):
    return ok(cliente.get(f"/api/obras/{obra['id']}/curto-prazo", params={"inicio": inicio, "semanas": semanas}))


def test_plano_de_seis_semanas_lista_as_tarefas_do_periodo(obra):
    cliente, o, fs = obra
    la = _lookahead(cliente, o, fs[0]["inicio"])
    assert len(la["semanas"]) == 6
    ids = [t["id"] for t in la["tarefas"]]
    assert fs[0]["id"] in ids
    fim = date.fromisoformat(la["semanas"][-1]["fim"])
    for t in la["tarefas"]:
        assert date.fromisoformat(t["inicio"]) <= fim
        assert len(t["ativa"]) == 6 and any(t["ativa"])
        assert t["prontidao"] == "pronta"


def test_restricao_aberta_tira_a_tarefa_de_pronta_e_resolvida_devolve(obra):
    cliente, o, fs = obra
    t = fs[0]
    r = cliente.post(f"/api/obras/{o['id']}/restricoes",
                     json={"tarefa_id": t["id"], "tipo": "projeto", "descricao": "Projeto de fundação revisado",
                           "responsavel": "Projetista", "prazo": "2000-01-01"})
    rid = ok(r)["id"]
    la = _lookahead(cliente, o, t["inicio"])
    linha = next(x for x in la["tarefas"] if x["id"] == t["id"])
    assert linha["prontidao"] == "vencida"
    assert linha["restricoes"][0]["descricao"] == "Projeto de fundação revisado"
    assert la["resumo"]["restricoes_abertas"] == 1
    ok(cliente.patch(f"/api/restricoes/{rid}", json={"resolvida_em": "2000-01-02"}))
    linha = next(x for x in _lookahead(cliente, o, t["inicio"])["tarefas"] if x["id"] == t["id"])
    assert linha["prontidao"] == "pronta"
    assert cliente.post(f"/api/obras/{o['id']}/restricoes", json={"tarefa_id": t["id"], "tipo": "x",
                                                                 "descricao": "a"}).status_code == 422
    assert cliente.post(f"/api/obras/{o['id']}/restricoes", json={"tarefa_id": t["id"], "tipo": "material",
                                                                 "descricao": " "}).status_code == 422


def test_contratacao_pendente_vira_restricao_automatica(obra):
    cliente, o, fs = obra
    t = fs[0]
    cliente.post(f"/api/obras/{o['id']}/suprimentos/contratacoes",
                 json={"servico": "Locação de betoneira", "tarefa_id": t["id"], "antecedencia": 5, "prazo": 3})
    linha = next(x for x in _lookahead(cliente, o, t["inicio"])["tarefas"] if x["id"] == t["id"])
    auto = [r for r in linha["restricoes"] if r["automatica"]]
    assert auto and "Locação de betoneira" in auto[0]["descricao"]
    assert linha["prontidao"] != "pronta"


def test_plano_semanal_sugere_compromissos_com_a_meta_do_cronograma(obra):
    cliente, o, fs = obra
    semana = _segunda(fs[0]["inicio"]).isoformat()
    s = ok(cliente.get(f"/api/obras/{o['id']}/semana", params={"semana": semana}))
    assert s["compromissos"] == [] and s["ppc"] is None
    sug = {x["tarefa_id"]: x for x in s["sugestoes"]}
    assert fs[0]["id"] in sug
    assert D("0") < D(sug[fs[0]["id"]]["meta"]) <= 100


def test_fechar_a_semana_calcula_o_ppc_e_os_motivos(obra):
    cliente, o, fs = obra
    semana = _segunda(fs[0]["inicio"]).isoformat()
    s = ok(cliente.get(f"/api/obras/{o['id']}/semana", params={"semana": semana}))
    escolhidos = [{"tarefa_id": x["tarefa_id"], "meta": x["meta"]} for x in s["sugestoes"]][:2]
    if len(escolhidos) < 2:
        escolhidos.append({"tarefa_id": fs[1]["id"], "meta": "10", "descricao": "Adiantar"})
    s = ok(cliente.post(f"/api/obras/{o['id']}/semana", json={"semana": semana, "compromissos": escolhidos}))
    assert len(s["compromissos"]) == 2
    a, b = s["compromissos"]
    # sem motivo não fecha como não cumprido
    assert cliente.patch(f"/api/compromissos/{b['id']}", json={"concluido": False}).status_code == 422
    ok(cliente.patch(f"/api/compromissos/{a['id']}", json={"concluido": True}))
    s = ok(cliente.patch(f"/api/compromissos/{b['id']}", json={"concluido": False, "motivo": "material",
                                                               "percentual": "5"}))
    assert D(s["ppc"]) == D("50.00")
    h = ok(cliente.get(f"/api/obras/{o['id']}/ppc"))
    assert h["semanas"][0]["semana"] == semana and D(h["semanas"][0]["ppc"]) == D("50.00")
    assert h["motivos"][0]["motivo"] == "material" and h["motivos"][0]["vezes"] == 1
    # cumprido lança o avanço da meta no acompanhamento
    acomp = ok(cliente.get(f"/api/obras/{o['id']}/acompanhamento", params={"corte": "2030-01-01"}))
    real = {t["id"]: D(t["real"]) for t in acomp["tarefas"]}
    assert real[a["tarefa_id"]] == D(a["meta"])
    assert real[b["tarefa_id"]] == D("5")
    # a mesma tarefa não entra duas vezes na semana
    r = cliente.post(f"/api/obras/{o['id']}/semana", json={"semana": semana, "compromissos": [escolhidos[0]]})
    assert r.status_code == 422


def test_planilha_do_encarregado_vai_e_volta(obra):
    cliente, o, fs = obra
    semana = _segunda(fs[0]["inicio"]).isoformat()
    s = ok(cliente.get(f"/api/obras/{o['id']}/semana", params={"semana": semana}))
    escolhidos = [{"tarefa_id": x["tarefa_id"], "meta": x["meta"]} for x in s["sugestoes"]][:1]
    s = ok(cliente.post(f"/api/obras/{o['id']}/semana", json={"semana": semana, "compromissos": escolhidos}))
    r = cliente.get(f"/api/obras/{o['id']}/semana/planilha", params={"semana": semana})
    assert r.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    ws = wb["Semana"]
    cab = [c.value for c in ws[5]]
    assert cab[:7] == ["Código", "Item", "Serviço", "Meta (%)", "Feito (%)", "Cumpriu? (S/N)", "Motivo se não cumpriu"]
    ws.cell(6, 5, 30)
    ws.cell(6, 6, "N")
    ws.cell(6, 7, "Chuva")
    buf = io.BytesIO(); wb.save(buf)
    s = ok(cliente.post(f"/api/obras/{o['id']}/semana/planilha",
                        files={"arquivo": ("semana.xlsx", buf.getvalue())}))
    c = s["compromissos"][0]
    assert c["concluido"] is False and c["motivo"] == "chuva"
    acomp = ok(cliente.get(f"/api/obras/{o['id']}/acompanhamento", params={"corte": "2030-01-01"}))
    assert {t["id"]: D(t["real"]) for t in acomp["tarefas"]}[c["tarefa_id"]] == D("30")


def test_planilha_com_layout_diferente_e_recusada_sem_gravar_nada(obra):
    cliente, o, fs = obra
    semana = _segunda(fs[0]["inicio"]).isoformat()
    s = ok(cliente.get(f"/api/obras/{o['id']}/semana", params={"semana": semana}))
    ok(cliente.post(f"/api/obras/{o['id']}/semana",
                    json={"semana": semana, "compromissos": [{"tarefa_id": x["tarefa_id"], "meta": x["meta"]}
                                                             for x in s["sugestoes"]][:1]}))
    wb = openpyxl.load_workbook(io.BytesIO(cliente.get(f"/api/obras/{o['id']}/semana/planilha",
                                                       params={"semana": semana}).content))
    ws = wb["Semana"]
    ws.cell(5, 5, "Percentual")      # título mudado
    ws.cell(6, 5, 30); ws.cell(6, 6, "S")
    buf = io.BytesIO(); wb.save(buf)
    r = cliente.post(f"/api/obras/{o['id']}/semana/planilha", files={"arquivo": ("semana.xlsx", buf.getvalue())})
    assert r.status_code == 422 and "Feito (%)" in r.json()["detail"]
    # motivo inválido também recusa a planilha inteira
    ws.cell(5, 5, "Feito (%)"); ws.cell(6, 6, "N"); ws.cell(6, 7, "preguiça")
    buf = io.BytesIO(); wb.save(buf)
    r = cliente.post(f"/api/obras/{o['id']}/semana/planilha", files={"arquivo": ("semana.xlsx", buf.getvalue())})
    assert r.status_code == 422
    s = ok(cliente.get(f"/api/obras/{o['id']}/semana", params={"semana": semana}))
    assert s["compromissos"][0]["concluido"] is None
