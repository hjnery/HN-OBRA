from datetime import date
from decimal import Decimal as D

from hnobra.nucleo import curto_prazo as cp


def test_semana_comeca_na_segunda():
    assert cp.segunda(date(2027, 1, 6)) == date(2027, 1, 4)   # quarta
    assert cp.segunda(date(2027, 1, 4)) == date(2027, 1, 4)
    assert cp.segunda(date(2027, 1, 10)) == date(2027, 1, 4)  # domingo


def test_semanas_do_horizonte():
    s = cp.semanas(date(2027, 1, 6), 3)
    assert s == [(date(2027, 1, 4), date(2027, 1, 10)), (date(2027, 1, 11), date(2027, 1, 17)),
                 (date(2027, 1, 18), date(2027, 1, 24))]


def test_ppc_conta_so_compromissos_fechados():
    assert cp.ppc([True, True, False, None]) == D("66.67")
    assert cp.ppc([True, True, True]) == D("100.00")
    assert cp.ppc([None, None]) is None
    assert cp.ppc([]) is None


def test_situacao_do_ppc():
    assert cp.situacao_ppc(D("85")) == "ok"
    assert cp.situacao_ppc(D("70")) == "atencao"
    assert cp.situacao_ppc(D("50")) == "problema"
    assert cp.situacao_ppc(None) == "ok"


def test_tarefa_pronta_so_sem_restricao_aberta():
    hoje = date(2027, 1, 6)
    assert cp.prontidao([], hoje) == "pronta"
    assert cp.prontidao([{"resolvida_em": "2027-01-05", "prazo": "2027-01-04"}], hoje) == "pronta"
    assert cp.prontidao([{"resolvida_em": None, "prazo": "2027-01-08"}], hoje) == "restricao"
    assert cp.prontidao([{"resolvida_em": None, "prazo": "2027-01-05"}], hoje) == "vencida"
    assert cp.prontidao([{"resolvida_em": None, "prazo": None}], hoje) == "restricao"


def test_motivos_em_ordem_de_frequencia():
    r = cp.motivos(["material", "chuva", "material", None, "mao_obra", "material", "chuva"])
    assert r == [("material", 3), ("chuva", 2), ("mao_obra", 1)]


def test_meta_da_semana_pelo_cronograma():
    dias = [date(2027, 1, 4), date(2027, 1, 5), date(2027, 1, 11), date(2027, 1, 12)]
    pesos = [D("0.25")] * 4
    assert cp.meta_ate(dias, pesos, date(2027, 1, 10)) == D("50.0")
    assert cp.meta_ate(dias, pesos, date(2027, 1, 17)) == D("100.0")
    assert cp.meta_ate([], [], date(2027, 1, 17)) == D("0.0")
