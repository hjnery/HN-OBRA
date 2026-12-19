"""Produtividade da equipe HN e nivelamento da equipe no planejamento.

Produtividade: quanto a equipe da HN rende em relação ao SINAPI (1,25 = 25% a mais). As horas da composição
viram horas ÷ produtividade na duração calculada e na aba Equipe; o custo do orçamento não muda.

Nivelamento: com um limite de pessoas na obra (equipe equivalente por dia), o programa atrasa tarefas (restrição
"não iniciar antes de") até o pico caber no limite e mostra o prazo que resulta. A prévia não grava nada.
"""

from decimal import Decimal

import pytest

from conftest import ok
from test_fase5 import editar, folhas, plano, tarefa  # noqa: F401  (fixture)


def url(obra):
    return f"/api/obras/{obra['id']}"


def equipe(cliente, obra, periodo="semanal"):
    return ok(cliente.get(f"{url(obra)}/equipe?periodo={periodo}"))


# ---------------------------------------------------------------- produtividade

def test_produtividade_padrao_e_1_e_aparece_no_calendario(plano):
    cliente, obra, p = plano
    assert p["calendario"]["produtividade"] == "1"


def test_produtividade_divide_as_horas_da_equipe(plano):
    cliente, obra, _ = plano
    antes = Decimal(equipe(cliente, obra)["total"]["horas"])
    ok(cliente.put(f"{url(obra)}/planejamento/calendario", json={"produtividade": "1.25"}))
    depois = Decimal(equipe(cliente, obra)["total"]["horas"])
    assert depois == pytest.approx(antes / Decimal("1.25"), abs=Decimal("0.5"))


def test_produtividade_entra_na_duracao_calculada_e_na_memoria(plano):
    """Alvenaria: 234,52 h de pedreiro. Equipe 2, 8 h/dia: SINAPI 234,52 ÷ 16 = 14,66 → 15 dias;
    com produtividade 1,25: 234,52 ÷ 1,25 = 187,62 h ÷ 16 = 11,73 → 12 dias."""
    cliente, obra, p = plano
    ok(cliente.put(f"{url(obra)}/planejamento/calendario", json={"produtividade": "1.25"}))
    p = ok(editar(cliente, tarefa(p, "alvenaria de"), equipe=2))
    alvenaria = tarefa(p, "alvenaria de")
    assert alvenaria["duracao"] == 12
    assert "1,25" in alvenaria["memoria"] and "12 dias" in alvenaria["memoria"]


@pytest.mark.parametrize("valor", ["0", "-1", "3.5", "abc"])
def test_produtividade_fora_da_faixa_e_recusada(plano, valor):
    cliente, obra, _ = plano
    assert cliente.put(f"{url(obra)}/planejamento/calendario", json={"produtividade": valor}).status_code == 422


# ---------------------------------------------------------------- nivelamento

def _paralelo(cliente, obra, p):
    """Põe todas as tarefas em paralelo (sem dependência) com equipe 3: o pico fica bem acima da média."""
    for t in folhas(p):
        ok(editar(cliente, t, predecessoras="", equipe=3))
    return ok(cliente.get(f"{url(obra)}/planejamento"))


def test_previa_do_nivelamento_nao_grava_e_respeita_o_limite(plano):
    cliente, obra, p = plano
    p = _paralelo(cliente, obra, p)
    pico = Decimal(equipe(cliente, obra)["total"]["equivalente"])
    limite = (pico / 2).to_integral_value()
    r = ok(cliente.post(f"{url(obra)}/planejamento/nivelar", json={"limite": str(limite)}))
    assert Decimal(r["pico_antes"]) == pico
    assert Decimal(r["pico_depois"]) <= limite
    assert r["termino_depois"] >= r["termino_antes"]
    assert r["movidas"] and all(m["nao_antes"] > m["inicio_antes"] for m in r["movidas"])
    # nada mudou
    assert Decimal(equipe(cliente, obra)["total"]["equivalente"]) == pico


def test_aplicar_nivelamento_grava_as_restricoes(plano):
    cliente, obra, p = plano
    p = _paralelo(cliente, obra, p)
    pico = Decimal(equipe(cliente, obra)["total"]["equivalente"])
    limite = (pico / 2).to_integral_value()
    r = ok(cliente.post(f"{url(obra)}/planejamento/nivelar", json={"limite": str(limite), "aplicar": True}))
    assert Decimal(equipe(cliente, obra)["total"]["equivalente"]) <= limite
    plano_novo = ok(cliente.get(f"{url(obra)}/planejamento"))
    assert plano_novo["prazo"]["termino"] == r["termino_depois"]
    movidas = {m["id"] for m in r["movidas"]}
    assert all(t["nao_antes"] for t in folhas(plano_novo) if t["id"] in movidas)


def test_limite_ja_atendido_nao_move_nada(plano):
    cliente, obra, _ = plano
    pico = Decimal(equipe(cliente, obra)["total"]["equivalente"])
    r = ok(cliente.post(f"{url(obra)}/planejamento/nivelar", json={"limite": str(pico + 1)}))
    assert r["movidas"] == [] and r["termino_depois"] == r["termino_antes"]


def test_limite_invalido_e_recusado(plano):
    cliente, obra, _ = plano
    assert cliente.post(f"{url(obra)}/planejamento/nivelar", json={"limite": "0"}).status_code == 422


def test_limite_impossivel_nao_empurra_a_obra_para_anos_depois(plano):
    """Tarefas presas início-início andam juntas: atrasar uma arrasta a outra e o dia nunca melhora. O nivelamento
    não pode ficar empurrando dia após dia (no canil o término foi para 2043); só aceita o que baixa a carga."""
    cliente, obra, p = plano
    anterior = None
    for t in folhas(p):
        ok(editar(cliente, t, predecessoras=f"{anterior}II" if anterior else "", equipe=3))
        anterior = t["numero"]
    r = ok(cliente.post(f"{url(obra)}/planejamento/nivelar", json={"limite": "1"}))
    from datetime import date
    antes, depois = date.fromisoformat(r["termino_antes"]), date.fromisoformat(r["termino_depois"])
    assert (depois - antes).days <= 120
    assert Decimal(r["pico_depois"]) <= Decimal(r["pico_antes"])
