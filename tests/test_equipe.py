"""Composição da equipe: homem-hora por função tirado das composições do orçamento meta e espalhado pelas datas
do cronograma (mesmos pesos do físico-financeiro). Pessoas num dia = horas da função no dia ÷ jornada do dia."""

from datetime import date
from decimal import Decimal

import pytest

from conftest import ok
from hnobra.nucleo import equipe
from test_fase5 import editar, folhas, plano, tarefa  # noqa: F401  (fixture)


# ---------------------------------------------------------------- núcleo

@pytest.mark.parametrize("descricao, funcao", [
    ("PEDREIRO (HORISTA)", "Pedreiro"),
    ("SERVENTE DE OBRAS (HORISTA)", "Servente de obras"),
    ("CARPINTEIRO DE FORMAS COM ENCARGOS COMPLEMENTARES", "Carpinteiro de formas"),
    ("ENGENHEIRO CIVIL DE OBRA JUNIOR (MENSALISTA)", "Engenheiro civil de obra junior"),
])
def test_nome_da_funcao_sai_limpo_da_descricao_do_insumo(descricao, funcao):
    assert equipe.funcao(descricao) == funcao


@pytest.mark.parametrize("descricao, gente", [
    ("PEDREIRO (HORISTA)", True),
    ("EPI - FAMILIA PEDREIRO - HORISTA (ENCARGOS COMPLEMENTARES)", False),
    ("ALIMENTACAO - HORISTA (ENCARGOS COMPLEMENTARES)", False),
    ("TRANSPORTE - HORISTA (ENCARGOS COMPLEMENTARES)", False),
])
def test_encargo_complementar_nao_e_gente(descricao, gente):
    assert equipe.e_gente(descricao) is gente


def test_pessoas_arredonda_para_cima_e_zero_sem_horas():
    assert equipe.pessoas(Decimal("7.7"), Decimal(8)) == 1
    assert equipe.pessoas(Decimal("8.01"), Decimal(8)) == 2
    assert equipe.pessoas(Decimal(0), Decimal(8)) == 0
    assert equipe.pessoas(Decimal(3), Decimal(0)) == 0


def test_espalhar_horas_pelos_pesos_fecha_o_total():
    partes = equipe.espalhar(Decimal("10"), [Decimal(1), Decimal(1), Decimal("0.5")])
    assert partes == [Decimal(4), Decimal(4), Decimal(2)] and sum(partes) == 10


# ---------------------------------------------------------------- pela API, na casa térrea da fase 5

def ver(cliente, obra, periodo="mensal"):
    return ok(cliente.get(f"/api/obras/{obra['id']}/equipe?periodo={periodo}"))


def funcao(e, trecho):
    return next(f for f in e["funcoes"] if trecho.lower() in f["nome"].lower())


def test_pedreiro_soma_as_horas_dos_itens_que_ele_faz(plano):
    """Alvenaria 234,52 + chapisco 19,83 + piso tátil 2,45 + rampa 3,99 (cabeçalho de tests/test_fase5.py)."""
    cliente, obra, _ = plano
    e = ver(cliente, obra)
    pedreiro = funcao(e, "pedreiro")
    assert Decimal(pedreiro["horas"]) == pytest.approx(Decimal("260.79"), abs=Decimal("0.05"))
    # 1 pedreiro por tarefa (equipe 1): nunca precisa de mais de um ao mesmo tempo
    assert pedreiro["pico"] == 1
    assert [p["rotulo"] for p in e["periodos"]] == ["08/2026", "09/2026"]
    assert sum(Decimal(h) for h in pedreiro["horas_periodos"]) == Decimal(pedreiro["horas"])
    assert sum(Decimal(f["horas"]) for f in e["funcoes"]) == Decimal(e["total"]["horas"])
    assert all(f["nome"] and "ENCARGOS" not in f["nome"].upper() for f in e["funcoes"])
    # mais horas primeiro
    horas = [Decimal(f["horas"]) for f in e["funcoes"]]
    assert horas == sorted(horas, reverse=True)


def test_equipe_maior_na_tarefa_aumenta_o_pico(plano):
    cliente, obra, p = plano
    ok(editar(cliente, tarefa(p, "alvenaria de"), equipe=2))
    e = ver(cliente, obra)
    assert funcao(e, "pedreiro")["pico"] == 2
    alvenaria = next(t for t in e["tarefas"] if "alvenaria de" in t["nome"].lower())
    linha = next(x for x in alvenaria["equipe"] if "pedreiro" in x["funcao"].lower())
    assert linha["pessoas"] == 2 and alvenaria["dias"] == 15


def test_tarefas_trazem_a_equipe_de_cada_servico(plano):
    cliente, obra, _ = plano
    e = ver(cliente, obra, "semanal")
    assert len(e["periodos"]) == 7
    alvenaria = next(t for t in e["tarefas"] if "alvenaria de" in t["nome"].lower())
    assert alvenaria["inicio"] == "2026-08-04" and alvenaria["termino"] == "2026-09-11"
    nomes = [x["funcao"].lower() for x in alvenaria["equipe"]]
    assert any("pedreiro" in n for n in nomes) and any("servente" in n for n in nomes)
    # semana a semana, a soma dos dias bate com o total
    for f in e["funcoes"]:
        assert sum(Decimal(h) for h in f["horas_periodos"]) == Decimal(f["horas"])
        assert len(f["pessoas_periodos"]) == 7


def test_equipe_equivalente_nao_arredonda_cada_funcao(plano):
    """Equivalente = horas de todas as funções no dia ÷ jornada; o pico soma cada função já arredondada."""
    cliente, obra, _ = plano
    e = ver(cliente, obra, "semanal")
    eq = [Decimal(x) for x in e["total"]["equivalente_periodos"]]
    assert len(eq) == len(e["periodos"])
    assert all(x <= p for x, p in zip(eq, e["total"]["pessoas_periodos"]))
    assert Decimal(e["total"]["equivalente"]) == max(eq) and Decimal(e["total"]["equivalente"]) > 0


def test_sem_cronograma_responde_vazio(casa):
    cliente, obra, _ = casa
    e = ver(cliente, obra)
    assert e["funcoes"] == [] and e["periodos"] == [] and e["total"]["horas"] == "0.0"


def test_periodo_invalido_e_recusado(plano):
    cliente, obra, _ = plano
    assert cliente.get(f"/api/obras/{obra['id']}/equipe?periodo=anual").status_code == 422
