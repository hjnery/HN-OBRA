"""Fase 5 pela API: cronograma gerado do orçamento meta, caminho crítico, calendário, linha de base e
físico-financeiro, conferidos contra contas feitas à mão.

Casa térrea (tests/test_orcamento.py), item a item, 1 profissional, dia cheio de 8 h. Horas do profissional que
comanda (coeficientes do SINAPI-PI 11/2026 abertos até o insumo):
  94971  concreto     operador de betoneira 0,877584826782 × 4,35   =   3,82 h → 0,48 →  1 dia
  103328 alvenaria    pedreiro 1,64458633188 × 142,60              = 234,52 h → 29,31 → 30 dias
  87878  chapisco     pedreiro 0,06954372 × 285,20                 =  19,83 h → 2,48 →  3 dias
  104658 piso tátil   pedreiro 0,6525468 × 3,75                    =   2,45 h → 0,31 →  1 dia
  105002 rampa        pedreiro 3,993627264 × 1                     =   3,99 h → 0,50 →  1 dia
Por etapa: Estrutura 1 · Alvenaria e revestimento (234,52 + 19,83) ÷ 8 = 31,79 → 32 · Calçada (2,45 + 3,99) ÷ 8 → 1.

Em série a partir de segunda 03/08/2026, segunda a sexta 8 h e sábado 4 h (rende 0,5 dia), 07/09 feriado:
  concreto   03/08
  alvenaria  04/08 → agosto: 4 + 0,5 (até 08/08) + 3 × 5,5 (até 29/08) + 1 (31/08) = 22
                     setembro: 01 a 04 (4) + sáb 05 (0,5) + 08 a 11 (4) = 8,5 → soma 30,5 ≥ 30: termina 11/09
  chapisco   sáb 12/09 (0,5) + 14 + 15 (2,5) + 16/09 (3,5) → termina 16/09
  piso tátil 17/09 · rampa 18/09 → fim da obra 18/09/2026

Físico-financeiro mensal (linear):
  venda  agosto   3.654,22 + 18.883,09 × 22 ÷ 30,5 (13.620,59) = 17.274,81 · setembro 9.041,18 · total 26.315,99
  meta   agosto   2.989,62 + 15.449,28 × 22 ÷ 30,5 (11.143,74) = 14.133,36 · setembro 7.396,85 · total 21.530,21

Pavimentação (tests/test_fase4.py), duração pela produção da equipe do SICRO (quantidade ÷ produção horária ÷ 8 h):
  4011209 7.000 ÷ 672,8 = 10,40 h → 2 · 4011227 1.400 ÷ 134,56 = 10,40 h → 2 · 4011276 1.050 ÷ 113,18 = 9,28 h → 2
  4011351 7.000 ÷ 1.125 = 6,22 h → 1 · 4011353 7.000 ÷ 1.500 = 4,67 h → 1 · 4011463 840 ÷ 99,6 = 8,43 h → 2
  5914389 25.200 ÷ 373,5 = 67,47 h → 9
"""

import io
from datetime import date, timedelta
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from conftest import ok
from test_fase3 import criar_meta
from test_fase4 import rua  # noqa: F401  (fixture)

INICIO = "2026-08-03"


def gerar(cliente, obra, **opcoes):
    return cliente.post(f"/api/obras/{obra['id']}/planejamento/gerar",
                        json={"inicio": INICIO, "agrupamento": "item", "sequencia": "serie"} | opcoes)


@pytest.fixture
def plano(casa):
    """Casa térrea com meta e cronograma item a item em série. Devolve (cliente, obra, plano)."""
    cliente, obra, _ = casa
    criar_meta(cliente, obra)
    return cliente, obra, ok(gerar(cliente, obra))


def folhas(p):
    return [t for t in p["tarefas"] if t["tipo"] != "resumo"]


def tarefa(p, trecho):
    return next(t for t in p["tarefas"] if trecho.lower() in t["nome"].lower())


def editar(cliente, t, **campos):
    return cliente.patch(f"/api/tarefas/{t['id']}", json=campos)


# ---------------------------------------------------------------- geração

def test_planejamento_exige_o_orcamento_meta(casa):
    cliente, obra, _ = casa
    assert ok(cliente.get(f"/api/obras/{obra['id']}/planejamento"))["tarefas"] == []
    r = gerar(cliente, obra)
    assert r.status_code == 422 and "meta" in r.json()["detail"]


def test_cronograma_item_a_item_em_serie(plano):
    _, _, p = plano
    f = folhas(p)
    assert [t["duracao"] for t in f] == [1, 30, 3, 1, 1]
    assert [(t["inicio"], t["termino"]) for t in f] == [
        ("2026-08-03", "2026-08-03"), ("2026-08-04", "2026-09-11"), ("2026-09-12", "2026-09-16"),
        ("2026-09-17", "2026-09-17"), ("2026-09-18", "2026-09-18")]
    assert all(t["critica"] for t in f)
    # a alvenaria poderia acabar no sábado 12/09 (meia jornada) sem atrasar o chapisco: 1 dia de folga, mas é ela
    # que comanda o prazo, então continua crítica
    assert [t["folga_total"] for t in f] == [1, 1, 0, 0, 0]
    assert p["prazo"]["inicio"] == "2026-08-03" and p["prazo"]["termino"] == "2026-09-18"
    assert p["prazo"]["dias_corridos"] == 47
    assert [(d["tipo"], d["defasagem"]) for d in p["dependencias"]] == [("TI", 0)] * 4
    alvenaria = f[1]
    assert "PEDREIRO" in alvenaria["memoria"] and "234,52" in alvenaria["memoria"]
    assert (alvenaria["valor_venda"], alvenaria["custo_meta"]) == ("18883.09", "15449.28")
    # etapas viram tarefas-resumo, com as datas e os valores dos filhos
    resumos = [t for t in p["tarefas"] if t["tipo"] == "resumo"]
    assert [(t["numero"], t["nome"], t["inicio"], t["termino"], t["valor_venda"]) for t in resumos] == [
        ("1", "Estrutura", "2026-08-03", "2026-08-03", "3654.22"),
        ("2", "Alvenaria e revestimento", "2026-08-04", "2026-09-16", "20905.16"),
        ("3", "Calçada e acessibilidade", "2026-09-17", "2026-09-18", "1756.61")]
    assert [t["numero"] for t in p["tarefas"]] == ["1", "1.1", "2", "2.1", "2.2", "3", "3.1", "3.2"]
    assert p["nao_programado"] == {"venda": "0.00", "meta": "0.00", "itens": 0}


def test_cronograma_por_etapa_e_sem_sequencia(casa):
    cliente, obra, _ = casa
    criar_meta(cliente, obra)
    p = ok(gerar(cliente, obra, agrupamento="etapa", sequencia="nenhuma", equipe=1))
    assert [(t["nome"], t["duracao"], t["tipo"]) for t in p["tarefas"]] == [
        ("Estrutura", 1, "tarefa"), ("Alvenaria e revestimento", 32, "tarefa"), ("Calçada e acessibilidade", 1, "tarefa")]
    assert p["dependencias"] == [] and all(t["inicio"] == INICIO for t in p["tarefas"])
    assert [t["critica"] for t in p["tarefas"]] == [False, True, False]
    assert p["tarefas"][0]["folga_total"] > 0 and p["tarefas"][1]["valor_venda"] == "20905.16"


def test_gerar_de_novo_so_substituindo(plano):
    cliente, obra, _ = plano
    r = gerar(cliente, obra)
    assert r.status_code == 422 and "substituir" in r.json()["detail"]
    p = ok(gerar(cliente, obra, substituir=True, equipe=2, manter_ajustes=False))  # do zero: recalcula tudo
    assert [t["duracao"] for t in folhas(p)] == [1, 15, 2, 1, 1] and len(p["dependencias"]) == 4


def test_cronograma_do_sicro_usa_a_producao_da_equipe(rua):  # noqa: F811
    cliente, obra, _ = rua
    criar_meta(cliente, obra)
    p = ok(gerar(cliente, obra))
    f = folhas(p)
    assert [t["duracao"] for t in f] == [2, 2, 2, 1, 1, 2, 9]
    assert all(t["externa"] for t in f)  # pavimentação é toda a céu aberto
    assert "672,8" in f[0]["memoria"]


# ---------------------------------------------------------------- edição

def test_equipe_recalcula_a_duracao_e_duracao_pode_ser_digitada(plano):
    cliente, _, p = plano
    alvenaria = tarefa(p, "alvenaria de")
    p = ok(editar(cliente, alvenaria, equipe=2))
    assert tarefa(p, "alvenaria de")["duracao"] == 15  # 234,52 ÷ (2 × 8) = 14,66
    assert p["prazo"]["termino"] < "2026-09-18"
    p = ok(editar(cliente, alvenaria, duracao=20, nome="Alvenaria de vedação"))
    t = tarefa(p, "Alvenaria de vedação")
    assert (t["duracao"], t["equipe"]) == (20, 2)
    assert editar(cliente, alvenaria, duracao=-1).status_code == 422
    assert editar(cliente, alvenaria, equipe=0).status_code == 422


def test_dependencias_tipos_defasagem_e_ciclo(plano):
    cliente, obra, p = plano
    f = folhas(p)
    url = f"/api/obras/{obra['id']}/planejamento/dependencias"
    # chapisco começa 5 dias úteis depois do início da alvenaria (II + 5), no lugar do TI
    antiga = next(d for d in p["dependencias"] if d["de"] == f[1]["id"] and d["para"] == f[2]["id"])
    p = ok(cliente.patch(f"/api/dependencias/{antiga['id']}", json={"tipo": "II", "defasagem": 5}))
    chapisco = folhas(p)[2]
    assert chapisco["inicio"] == "2026-08-10" and not chapisco["critica"] and chapisco["folga_total"] > 0
    assert chapisco["predecessoras"] == "2.1II+5"
    # ciclo: rampa → concreto fecha o laço e é recusada sem gravar
    r = cliente.post(url, json={"de": f[4]["id"], "para": f[0]["id"], "tipo": "TI"})
    assert r.status_code == 422 and "circular" in r.json()["detail"]
    assert cliente.post(url, json={"de": f[0]["id"], "para": f[1]["id"], "tipo": "TI"}).status_code == 422  # repetida
    assert cliente.post(url, json={"de": f[0]["id"], "para": f[0]["id"], "tipo": "TI"}).status_code == 422
    assert cliente.post(url, json={"de": f[0]["id"], "para": f[3]["id"], "tipo": "XX"}).status_code == 422
    resumo = next(t for t in p["tarefas"] if t["tipo"] == "resumo")
    assert cliente.post(url, json={"de": resumo["id"], "para": f[3]["id"], "tipo": "TI"}).status_code == 422
    antes = len(p["dependencias"])
    p = ok(cliente.post(url, json={"de": f[0]["id"], "para": f[3]["id"], "tipo": "TT", "defasagem": -2}))
    assert len(p["dependencias"]) == antes + 1
    p = ok(cliente.delete(f"/api/dependencias/{p['dependencias'][-1]['id']}"))
    assert len(p["dependencias"]) == antes


def test_restricoes_avisam_quando_dominam_a_logica(plano):
    cliente, _, p = plano
    chapisco = tarefa(p, "chapisco")
    p = ok(editar(cliente, chapisco, nao_antes="2026-09-21"))
    t = tarefa(p, "chapisco")
    assert t["inicio"] == "2026-09-21" and t["restricao_domina"]
    assert any("não iniciar antes" in a["texto"] and a["tarefa_id"] == t["id"] for a in p["avisos"])
    p = ok(editar(cliente, chapisco, nao_antes=None, limite="2026-09-10"))
    t = tarefa(p, "chapisco")
    assert t["folga_total"] < 0 and any("data limite" in a["texto"] for a in p["avisos"])
    assert editar(cliente, chapisco, limite="10/09/2026").status_code == 422


def test_tarefa_nova_marco_e_exclusao(plano):
    cliente, obra, p = plano
    url = f"/api/obras/{obra['id']}/planejamento/tarefas"
    ultima = folhas(p)[-1]
    p = ok(cliente.post(url, json={"nome": "Entrega da obra", "tipo": "marco"}))
    marco = tarefa(p, "Entrega da obra")
    assert (marco["duracao"], marco["tipo"], marco["pai_id"]) == (0, "marco", None)
    p = ok(cliente.post(f"/api/obras/{obra['id']}/planejamento/dependencias", json={"de": ultima["id"], "para": marco["id"]}))
    marco = tarefa(p, "Entrega da obra")
    assert marco["inicio"] == marco["termino"] == "2026-09-18" and marco["critica"]
    p = ok(cliente.post(url, json={"nome": "Limpeza final", "duracao": 2, "pai_id": ultima["pai_id"]}))
    assert tarefa(p, "Limpeza final")["numero"] == "3.3"
    assert cliente.post(url, json={"nome": ""}).status_code == 422
    # excluir a alvenaria leva junto as dependências dela e deixa os itens sem tarefa
    p = ok(cliente.delete(f"/api/tarefas/{tarefa(p, 'alvenaria de')['id']}"))
    assert len(p["dependencias"]) == 3 and p["nao_programado"] == {"venda": "18883.09", "meta": "15449.28", "itens": 1}
    assert any("sem tarefa" in a["texto"] for a in p["avisos"])


def test_desfazer_restaura_o_estado_anterior(plano):
    cliente, obra, p = plano
    antes = p["estado"]
    depois = ok(cliente.delete(f"/api/tarefas/{tarefa(p, 'alvenaria de')['id']}"))
    assert len(folhas(depois)) == 4
    volta = ok(cliente.put(f"/api/obras/{obra['id']}/planejamento/estado", json=antes))
    assert [(t["id"], t["inicio"], t["termino"], t["valor_venda"]) for t in volta["tarefas"]] == [
        (t["id"], t["inicio"], t["termino"], t["valor_venda"]) for t in p["tarefas"]]
    assert len(volta["dependencias"]) == 4 and volta["nao_programado"]["itens"] == 0
    refaz = ok(cliente.put(f"/api/obras/{obra['id']}/planejamento/estado", json=depois["estado"]))
    assert len(folhas(refaz)) == 4


# ---------------------------------------------------------------- calendário

def test_feriado_cadastrado_e_jornada(plano):
    cliente, obra, p = plano
    url = f"/api/obras/{obra['id']}/planejamento"
    assert {"data": "2026-09-07", "nome": "Independência do Brasil", "ambito": "nacional"}.items() <= next(
        f for f in p["calendario"]["feriados"] if f["data"] == "2026-09-07").items()
    assert any(f["data"] == "2026-08-16" and f["ambito"] == "municipal" for f in p["calendario"]["feriados"])
    p = ok(cliente.post(f"{url}/feriados", json={"data": "2026-09-17", "nome": "Dia sem obra"}))
    assert [t["inicio"] for t in folhas(p)][-2:] == ["2026-09-18", "2026-09-19"]
    dia = next(f for f in p["calendario"]["feriados"] if f["data"] == "2026-09-17")
    p = ok(cliente.delete(f"/api/feriados/{dia['id']}"))
    assert p["prazo"]["termino"] == "2026-09-18"
    # a obra decide trabalhar no 7 de setembro: a alvenaria termina um dia útil antes
    p = ok(cliente.post(f"{url}/feriados", json={"data": "2026-09-07", "trabalha": True}))
    assert tarefa(p, "alvenaria de")["termino"] == "2026-09-10"
    # sem sábado: 30 dias de segunda a sexta a partir de 04/08 (com o 7/9 trabalhado) terminam em 14/09
    p = ok(cliente.put(f"{url}/calendario", json={"jornada": ["8", "8", "8", "8", "8", "0", "0"]}))
    assert tarefa(p, "alvenaria de")["termino"] == "2026-09-14"
    assert cliente.put(f"{url}/calendario", json={"jornada": ["0"] * 7}).status_code == 422
    assert cliente.put(f"{url}/calendario", json={"chuva_fator": "0"}).status_code == 422
    p = ok(cliente.put(f"{url}/calendario", json={"inicio": "2026-08-10"}))
    assert p["prazo"]["inicio"] == "2026-08-10"


def test_chuva_so_atrasa_tarefa_externa(plano):
    cliente, obra, p = plano
    assert p["calendario"]["chuva_meses"] == [1, 2, 3, 4, 5] and p["calendario"]["chuva_fator"] == "0.7"
    assert not any(t["externa"] for t in folhas(p))
    p = ok(cliente.put(f"/api/obras/{obra['id']}/planejamento/calendario", json={"chuva_meses": [8, 9], "chuva_fator": "0.5"}))
    assert p["prazo"]["termino"] == "2026-09-18"  # nenhuma tarefa externa: nada muda
    p = ok(editar(cliente, tarefa(p, "chapisco"), externa=True))
    chapisco = tarefa(p, "chapisco")
    # 3 dias a meio rendimento: sáb 12 (0,25) + 14 a 18 (2,5) + sáb 19 (0,25) = 3,0
    assert (chapisco["inicio"], chapisco["termino"]) == ("2026-09-12", "2026-09-19")
    assert tarefa(p, "alvenaria de")["termino"] == "2026-09-11"


# ---------------------------------------------------------------- linha de base

def test_linha_de_base_guarda_o_plano_aprovado(plano):
    cliente, obra, p = plano
    url = f"/api/obras/{obra['id']}/planejamento"
    p = ok(cliente.post(f"{url}/linhas-base", json={"nome": "Plano aprovado"}))
    base = p["linhas_base"][0]
    assert base["nome"] == "Plano aprovado" and base["termino"] == "2026-09-18" and base["valor_venda"] == "26315.99"
    ok(editar(cliente, tarefa(p, "chapisco"), duracao=8))
    p = ok(cliente.get(f"{url}?base={base['id']}"))
    chapisco = tarefa(p, "chapisco")
    assert chapisco["base_termino"] == "2026-09-16" and chapisco["termino"] == "2026-09-22"
    assert chapisco["desvio_dias"] == 5  # dias úteis: 17, 18, 19, 21 e 22/09
    assert tarefa(p, "alvenaria de")["desvio_dias"] == 0
    assert p["base"]["termino"] == "2026-09-18" and p["base"]["desvio_dias"] == 5
    assert ok(cliente.get(url))["tarefas"][0].get("base_termino") is None
    p = ok(cliente.delete(f"/api/linhas-base/{base['id']}"))
    assert p["linhas_base"] == []


# ---------------------------------------------------------------- físico-financeiro

def ff(cliente, obra, periodo="mensal"):
    return ok(cliente.get(f"/api/obras/{obra['id']}/fisico-financeiro?periodo={periodo}"))


def test_fisico_financeiro_mensal_bate_com_a_conta_a_mao(plano):
    cliente, obra, _ = plano
    f = ff(cliente, obra)
    assert [p["rotulo"] for p in f["periodos"]] == ["08/2026", "09/2026"]
    assert f["venda"]["periodos"] == ["17274.81", "9041.18"] and f["venda"]["total"] == "26315.99"
    assert f["meta"]["periodos"] == ["14133.36", "7396.85"] and f["meta"]["total"] == "21530.21"
    assert f["venda"]["acumulado"] == ["17274.81", "26315.99"] and f["venda"]["acumulado_pct"] == ["65.64", "100.00"]
    assert f["saldo_acumulado"] == ["3141.45", "4785.78"]  # venda − meta
    alvenaria = f["etapas"][1]
    assert (alvenaria["numero"], alvenaria["nome"]) == ("2", "Alvenaria e revestimento")
    assert alvenaria["venda"] == ["13620.59", "7284.57"] and alvenaria["venda_total"] == "20905.16"
    assert alvenaria["venda_pct"] == ["65.15", "34.85"]
    assert f["nao_programado"] == {"venda": "0.00", "meta": "0.00", "itens": 0}


@pytest.mark.parametrize("periodo", ["mensal", "quinzenal", "semanal"])
def test_soma_dos_periodos_e_o_total_do_orcamento(plano, periodo):
    cliente, obra, p = plano
    for t in folhas(p)[:3]:  # curvas diferentes não mudam o total
        ok(editar(cliente, t, curva="inicio" if t["duracao"] > 5 else "fim"))
    f = ff(cliente, obra, periodo)
    for visao, total in (("venda", "26315.99"), ("meta", "21530.21")):
        assert sum(Decimal(v) for v in f[visao]["periodos"]) == Decimal(total)
        assert sum(Decimal(e[f"{visao}_total"]) for e in f["etapas"]) == Decimal(total)
        for i in range(len(f["periodos"])):
            assert sum(Decimal(e[visao][i]) for e in f["etapas"]) == Decimal(f[visao]["periodos"][i])
        assert f[visao]["acumulado"][-1] == total
    assert len(f["periodos"]) == {"mensal": 2, "quinzenal": 4, "semanal": 7}[periodo]
    assert cliente.get(f"/api/obras/{obra['id']}/fisico-financeiro?periodo=anual").status_code == 422


def test_curva_inicio_carregado_antecipa_o_desembolso(plano):
    cliente, obra, p = plano
    linear = ff(cliente, obra)["venda"]["periodos"][0]
    ok(editar(cliente, tarefa(p, "alvenaria de"), curva="inicio"))
    assert Decimal(ff(cliente, obra)["venda"]["periodos"][0]) > Decimal(linear)
    ok(editar(cliente, tarefa(p, "alvenaria de"), curva="fim"))
    assert Decimal(ff(cliente, obra)["venda"]["periodos"][0]) < Decimal(linear)
    assert editar(cliente, tarefa(p, "alvenaria de"), curva="s").status_code == 422


def test_item_novo_no_meta_fica_sem_tarefa_ate_ser_ligado(plano):
    cliente, obra, p = plano
    meta = next(o["id"] for o in ok(cliente.get(f"/api/obras/{obra['id']}"))["orcamentos"] if o["tipo"] == "meta")
    etapa = next(l for l in ok(cliente.get(f"/api/orcamentos/{meta}"))["linhas"] if l["tipo"] == "grupo")
    novo = ok(cliente.post(f"/api/orcamentos/{meta}/nos", json={
        "tipo": "item", "pai_id": etapa["id"], "quantidade": "10", "origem": {"tipo": "COMPOSICAO", "codigo": 87878}}))
    f = ff(cliente, obra)
    assert f["nao_programado"] == {"venda": "0.00", "meta": "58.00", "itens": 1}  # 10 × 5,80; não existe na venda
    assert f["meta"]["total"] == "21530.21" and f["meta"]["orcamento"] == "21588.21"
    concreto = folhas(p)[0]
    assert [i["id"] for i in concreto["itens"]] == [i["id"] for i in ok(cliente.get(
        f"/api/obras/{obra['id']}/planejamento"))["tarefas"][1]["itens"]]
    p = ok(editar(cliente, concreto, itens=[i["id"] for i in concreto["itens"]] + [novo["novo_id"]]))
    assert p["nao_programado"]["itens"] == 0 and folhas(p)[0]["custo_meta"] == "3047.62"
    f = ff(cliente, obra)
    assert f["meta"]["total"] == "21588.21" and sum(Decimal(v) for v in f["meta"]["periodos"]) == Decimal("21588.21")
    # item que já está inteiro em outra tarefa não pode ser ligado de novo
    alvenaria = tarefa(p, "alvenaria de")
    assert editar(cliente, alvenaria, itens=[i["id"] for i in alvenaria["itens"]] + [novo["novo_id"]]).status_code == 422


def test_mudar_o_orcamento_refaz_os_valores_do_cronograma(plano):
    cliente, obra, p = plano
    # a quantidade se muda na venda (aba Quantidades) e o meta acompanha
    venda = next(o["id"] for o in ok(cliente.get(f"/api/obras/{obra['id']}"))["orcamentos"] if o["tipo"] == "venda")
    chapisco = next(l for l in ok(cliente.get(f"/api/orcamentos/{venda}"))["linhas"] if l.get("origem", {}).get("codigo") == 87878)
    ok(cliente.patch(f"/api/nos/{chapisco['id']}", json={"quantidade": "200"}))
    assert tarefa(ok(cliente.get(f"/api/obras/{obra['id']}/planejamento")), "chapisco")["custo_meta"] == "1160.00"
    assert ff(cliente, obra)["meta"]["total"] == "21036.05"


# ---------------------------------------------------------------- relatórios

def test_excel_do_cronograma_e_do_fisico_financeiro(plano):
    cliente, obra, _ = plano
    r = cliente.get(f"/api/obras/{obra['id']}/excel/cronograma?periodo=mensal")
    assert r.status_code == 200 and "cronograma" in r.headers["content-disposition"]
    pasta = load_workbook(io.BytesIO(r.content))
    assert pasta.sheetnames == ["Cronograma", "Físico-financeiro venda", "Físico-financeiro meta"]
    cron = [[c.value for c in l] for l in pasta["Cronograma"].iter_rows()]
    assert any(l[0] == "2.1" and l[2] == 30 for l in cron)
    venda = [[c.value for c in l] for l in pasta["Físico-financeiro venda"].iter_rows()]
    etapa = next(l for l in venda if l[0] == "2")
    assert [float(v) for v in etapa[2:4]] == [13620.59, 7284.57] and str(etapa[4]).startswith("=SUM(")


def test_pdf_do_cronograma(plano):
    cliente, obra, _ = plano
    r = cliente.get(f"/api/obras/{obra['id']}/pdf/cronograma?periodo=mensal")
    assert r.status_code == 200 and r.content[:4] == b"%PDF"


# ---------------------------------------------------------------- predecessoras digitadas, ordem e locais

def test_predecessoras_digitadas_como_no_excel(plano):
    cliente, _, p = plano
    rampa = folhas(p)[-1]
    p = ok(editar(cliente, rampa, predecessoras="1.1; 2.1II+3, 2.2tt-1"))
    assert tarefa(p, rampa["nome"])["predecessoras"] == "1.1; 2.1II+3; 2.2TT-1"
    assert len(p["dependencias"]) == 6
    assert editar(cliente, rampa, predecessoras="9.9").status_code == 422
    assert editar(cliente, rampa, predecessoras="2.1 depois").status_code == 422
    assert editar(cliente, rampa, predecessoras="3.2").status_code == 422  # ela mesma
    r = editar(cliente, folhas(p)[0], predecessoras="3.2")  # fecharia o ciclo
    assert r.status_code == 422 and "circular" in r.json()["detail"]
    p = ok(editar(cliente, rampa, predecessoras=""))
    assert tarefa(p, rampa["nome"])["predecessoras"] == "" and len(p["dependencias"]) == 3


def test_mover_tarefa_dentro_da_etapa(plano):
    cliente, _, p = plano
    chapisco = tarefa(p, "chapisco")
    assert chapisco["numero"] == "2.2"
    p = ok(editar(cliente, chapisco, mover=-1))
    assert tarefa(p, "chapisco")["numero"] == "2.1" and tarefa(p, "alvenaria de")["numero"] == "2.2"
    p = ok(editar(cliente, chapisco, mover=-1))  # já é a primeira: fica onde está
    assert tarefa(p, "chapisco")["numero"] == "2.1"


def test_tarefas_por_etapa_e_local(casa):
    """Alvenaria repartida em dois pavimentos (100 + 42,6 m²): uma tarefa por local, cada uma com a sua parte."""
    cliente, obra, orc = casa
    obra = ok(cliente.put(f"/api/obras/{obra['id']}/locais", json=[{"nome": "Térreo", "tipo": "pavimento"},
                                                                 {"nome": "Superior", "tipo": "pavimento"}]))
    terreo, superior = (l["id"] for l in obra["locais"])
    alvenaria = next(l for l in ok(cliente.get(f"/api/orcamentos/{orc}"))["linhas"] if l.get("origem", {}).get("codigo") == 103328)
    ok(cliente.patch(f"/api/nos/{alvenaria['id']}", json={"quantidades_local": [
        {"local_id": terreo, "quantidade": "100"}, {"local_id": superior, "quantidade": "42.6"}]}))
    criar_meta(cliente, obra)
    p = ok(gerar(cliente, obra, agrupamento="etapa"))
    nomes = [(t["numero"], t["nome"], t["tipo"]) for t in p["tarefas"]]
    assert nomes == [("1", "Estrutura", "tarefa"), ("2", "Alvenaria e revestimento", "resumo"),
                     ("2.1", "Alvenaria e revestimento — Térreo", "tarefa"),
                     ("2.2", "Alvenaria e revestimento — Superior", "tarefa"),
                     ("2.3", "Alvenaria e revestimento", "tarefa"), ("3", "Calçada e acessibilidade", "tarefa")]
    t, s, resto = p["tarefas"][2:5]
    # 15.449,28 × 100 ÷ 142,6 = 10.834,00 e o resto 4.615,28; horas 164,46 → 21 dias e 70,06 → 9 dias
    assert (t["custo_meta"], s["custo_meta"], resto["custo_meta"]) == ("10834.00", "4615.28", "1654.16")
    assert (t["duracao"], s["duracao"], resto["duracao"]) == (21, 9, 3)
    assert p["nao_programado"]["itens"] == 0
    f = ok(cliente.get(f"/api/obras/{obra['id']}/fisico-financeiro"))
    assert f["venda"]["total"] == "26315.99" and f["meta"]["total"] == "21530.21"


# ---------------------------------------------------------------- defasagem em dias corridos

def test_defasagem_em_dias_corridos_na_predecessora(plano):
    """“1.1TI+7c” = 7 dias corridos (cura do concreto); “1.1TI+7” = 7 dias úteis da obra."""
    cliente, obra, p = plano
    f = folhas(p)
    antes, depois = f[0], f[1]
    termino = date.fromisoformat(antes["termino"])
    p = ok(editar(cliente, depois, predecessoras=f"{antes['numero']}ti+7C"))
    t = next(x for x in p["tarefas"] if x["id"] == depois["id"])
    assert t["predecessoras"] == f"{antes['numero']}TI+7c"
    d = next(x for x in p["dependencias"] if x["para"] == depois["id"])
    assert d["corridos"] is True and d["defasagem"] == 7
    inicio = date.fromisoformat(t["inicio"])
    # começa no primeiro dia de trabalho depois de 7 dias corridos inteiros (domingo ou feriado empurra)
    assert timedelta(days=8) <= inicio - termino <= timedelta(days=10)
    uteis = ok(editar(cliente, depois, predecessoras=f"{antes['numero']}TI+7"))
    tu = next(x for x in uteis["tarefas"] if x["id"] == depois["id"])
    assert tu["predecessoras"] == f"{antes['numero']}TI+7" and date.fromisoformat(tu["inicio"]) > inicio
    # pela dependência: troca a unidade sem mexer no número
    du = next(x for x in uteis["dependencias"] if x["para"] == depois["id"])
    assert du["corridos"] is False
    p = ok(cliente.patch(f"/api/dependencias/{du['id']}", json={"corridos": True}))
    assert next(x for x in p["tarefas"] if x["id"] == depois["id"])["inicio"] == t["inicio"]
    # desfazer (estado) preserva a unidade
    assert all("corridos" in x for x in p["estado"]["dependencias"])
    ok(cliente.put(f"/api/obras/{obra['id']}/planejamento/estado", json=uteis["estado"]))
    p = ok(cliente.get(f"/api/obras/{obra['id']}/planejamento"))
    assert next(x for x in p["dependencias"] if x["para"] == depois["id"])["corridos"] is False
