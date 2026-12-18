"""Aba Caminho crítico: cadeia crítica, folgas (quanto cada tarefa aguenta atrasar sem mexer no prazo) e as
checagens de qualidade do cronograma. Casa térrea item a item em série (cabeçalho de tests/test_fase5.py):
1.1 concreto → 2.1 alvenaria → 2.2 chapisco → 3.1 piso tátil → 3.2 rampa, todas críticas."""

from conftest import ok
from test_fase5 import editar, folhas, plano, tarefa  # noqa: F401  (fixture)


def analise(cliente, obra):
    return ok(cliente.get(f"/api/obras/{obra['id']}/planejamento/analise"))


def checagem(a, codigo):
    return next(c for c in a["checagens"] if c["codigo"] == codigo)


def test_em_serie_tudo_e_critico_e_a_cadeia_segue_a_ordem(plano):
    cliente, obra, _ = plano
    a = analise(cliente, obra)
    assert a["resumo"]["criticas"] == 5 and a["resumo"]["tarefas"] == 5
    assert a["resumo"]["termino"] == "2026-09-18"
    assert [t["numero"] for t in a["cadeia"]] == ["1.1", "2.1", "2.2", "3.1", "3.2"]
    assert checagem(a, "criticas")["estado"] == "atencao"  # 100% crítico: qualquer atraso atrasa a obra


def test_tarefa_com_folga_sai_da_cadeia_e_mostra_quanto_aguenta(plano):
    cliente, obra, p = plano
    ok(editar(cliente, tarefa(p, "rampa"), predecessoras="2.1"))
    a = analise(cliente, obra)
    rampa = next(t for t in a["tarefas"] if t["numero"] == "3.2")
    assert not rampa["critica"] and rampa["folga_total"] > 0
    assert rampa["estado"] in ("folga", "quase")
    assert "3.2" not in [t["numero"] for t in a["cadeia"]]
    # rampa ficou sem sucessora e não é a que fecha a obra: lógica aberta
    aberta = checagem(a, "logica_aberta")
    assert aberta["estado"] == "atencao" and "3.2" in aberta["tarefas"]


def test_defasagem_negativa_e_apontada(plano):
    cliente, obra, p = plano
    ok(editar(cliente, tarefa(p, "chapisco"), predecessoras="2.1TT-1"))
    c = checagem(analise(cliente, obra), "defasagem_negativa")
    assert c["estado"] == "atencao" and "2.2" in c["tarefas"]


def test_duracao_digitada_longe_da_mao_de_obra_e_tarefa_longa(plano):
    cliente, obra, p = plano
    a = analise(cliente, obra)
    assert "2.1" in checagem(a, "longas")["tarefas"]  # 30 dias úteis
    assert checagem(a, "duracao_digitada")["estado"] == "ok"
    ok(editar(cliente, tarefa(p, "alvenaria de"), duracao=60))  # a mão de obra dá 30
    c = checagem(analise(cliente, obra), "duracao_digitada")
    assert c["estado"] == "atencao" and "2.1" in c["tarefas"]


def test_linha_de_base_e_itens_sem_tarefa(plano):
    cliente, obra, _ = plano
    a = analise(cliente, obra)
    assert checagem(a, "linha_base")["estado"] == "atencao"
    assert checagem(a, "sem_tarefa")["estado"] == "ok"
    ok(cliente.post(f"/api/obras/{obra['id']}/planejamento/linhas-base", json={"nome": "Base"}))
    assert checagem(analise(cliente, obra), "linha_base")["estado"] == "ok"


def test_todas_as_checagens_tem_estado_e_o_que_fazer(plano):
    cliente, obra, _ = plano
    a = analise(cliente, obra)
    assert len(a["checagens"]) >= 9
    for c in a["checagens"]:
        assert c["estado"] in ("ok", "atencao", "problema") and c["titulo"] and c["detalhe"]
        if c["estado"] != "ok":
            assert c["o_que_fazer"]


def test_sem_cronograma_responde_vazio(casa):
    cliente, obra, _ = casa
    a = analise(cliente, obra)
    assert a["tarefas"] == [] and a["cadeia"] == [] and a["checagens"] == []


def test_orientacao_dos_marcos_muda_entre_obra_publica_e_privada(plano):
    cliente, obra, _ = plano
    privada = checagem(analise(cliente, obra), "marcos")["o_que_fazer"]
    assert "parcelas" in privada and "medição" not in privada
    ok(cliente.patch(f"/api/obras/{obra['id']}", json={"modo": "licitacao"}))
    a = analise(cliente, obra)
    assert "medição" in checagem(a, "marcos")["o_que_fazer"]
    assert "aditivo" in checagem(a, "linha_base")["o_que_fazer"]
