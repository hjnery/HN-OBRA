from datetime import date
from decimal import Decimal as D

import pytest

from hnobra.nucleo.calendario import JORNADA_PADRAO, Calendario, LinhaDoTempo, feriados, pascoa

SEG_A_SEX = (D(8),) * 5 + (D(0), D(0))


def cal(jornada=JORNADA_PADRAO, ano=2026, fator="1", meses=()):
    return Calendario(jornada, frozenset(d for d, _, _ in feriados(ano, "PI", "Teresina")), frozenset(meses), D(fator))


def test_pascoa():
    assert pascoa(2026) == date(2026, 4, 5) and pascoa(2027) == date(2027, 3, 28) and pascoa(2024) == date(2024, 3, 31)


def test_feriados_de_teresina_do_piaui_e_nacionais():
    teresina = {d: (nome, ambito) for d, nome, ambito in feriados(2026, "PI", "Teresina")}
    assert teresina[date(2026, 8, 16)][1] == "municipal" and teresina[date(2026, 10, 19)][1] == "estadual"
    assert teresina[date(2026, 4, 3)] == ("Paixão de Cristo", "nacional")
    for dia in [(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (11, 20), (12, 25)]:
        assert teresina[date(2026, *dia)][1] == "nacional"
    assert len(teresina) == 12
    picos = {d for d, _, _ in feriados(2026, "PI", "Picos")}
    assert date(2026, 8, 16) not in picos and date(2026, 10, 19) in picos
    assert date(2026, 10, 19) not in {d for d, _, _ in feriados(2026, "CE", "Fortaleza")}
    assert date(2026, 8, 16) in {d for d, _, _ in feriados(2026, "pi", " teresina ")}


def test_dia_util_pula_domingo_e_feriado():
    linha = LinhaDoTempo(cal(), date(2026, 8, 31))  # segunda; 7/9 é segunda e feriado
    assert [linha.data(i) for i in range(8)] == [date(2026, 8, 31), date(2026, 9, 1), date(2026, 9, 2), date(2026, 9, 3),
                                                 date(2026, 9, 4), date(2026, 9, 5), date(2026, 9, 8), date(2026, 9, 9)]
    assert linha.indice(date(2026, 9, 6)) == 6 and linha.indice(date(2026, 9, 7)) == 6 and linha.indice(date(2026, 9, 8)) == 6
    assert linha.indice(date(2026, 8, 1)) == 0  # antes do início cai no 1º dia


def test_inicio_em_dia_parado_vai_para_o_proximo_dia_util():
    assert LinhaDoTempo(cal(), date(2026, 8, 16)).data(0) == date(2026, 8, 17)  # domingo e aniversário de Teresina


def test_sabado_de_meia_jornada_rende_meio_dia():
    linha = LinhaDoTempo(cal(), date(2026, 8, 10))  # segunda
    assert linha.fim(0, 5, False) == 5  # segunda a sexta
    assert linha.fim(0, 6, False) == 7  # + sábado (0,5) + segunda
    assert linha.data(6) == date(2026, 8, 17)
    assert linha.fim(3, 0, False) == 3  # marco


def test_chuva_so_reduz_a_tarefa_externa():
    linha = LinhaDoTempo(cal(SEG_A_SEX, fator="0.5", meses=(1, 2, 3, 4, 5)), date(2026, 4, 6))
    assert linha.data(linha.fim(0, 5, False) - 1) == date(2026, 4, 10)
    assert linha.data(linha.fim(0, 5, True) - 1) == date(2026, 4, 17)  # 10 dias úteis a meio rendimento
    junho = linha.indice(date(2026, 6, 1))
    assert linha.data(linha.fim(junho, 5, True) - 1) == date(2026, 6, 5)  # fora do período chuvoso
    quinta = linha.indice(date(2026, 5, 28))
    assert linha.data(linha.fim(quinta, 3, True) - 1) == date(2026, 6, 2)  # 0,5 + 0,5 + 1 + 1


def test_rendimentos_do_intervalo():
    linha = LinhaDoTempo(cal(), date(2026, 8, 10))
    assert linha.rendimentos(4, 7, False) == [(date(2026, 8, 14), D(1)), (date(2026, 8, 15), D("0.5")), (date(2026, 8, 17), D(1))]


def test_calendario_invalido():
    with pytest.raises(ValueError):
        Calendario((D(0),) * 7, frozenset(), frozenset(), D(1))  # nenhum dia de trabalho
    with pytest.raises(ValueError):
        Calendario(JORNADA_PADRAO, frozenset(), frozenset({1}), D(0))  # fator zero nunca termina
    with pytest.raises(ValueError):
        Calendario(JORNADA_PADRAO, frozenset(), frozenset({1}), D("1.2"))


def test_defasagem_em_dias_corridos():
    """Obra de segunda a sexta começando na segunda 03/08/2026: instante 5 = fim da sexta 07/08 = manhã da segunda 10/08."""
    linha = LinhaDoTempo(cal(SEG_A_SEX), date(2026, 8, 3))
    # término → início: n dias corridos inteiros entre o dia em que uma termina e o dia em que a outra começa
    assert linha.corridos(5, 0, True, False) == 5      # termina sexta, começa segunda (igual à defasagem zero em dias úteis)
    assert linha.corridos(5, 2, True, False) == 5      # sábado e domingo já contam: segunda 10/08
    assert linha.corridos(5, 3, True, False) == 6      # terça 11/08
    assert linha.corridos(5, 7, True, False) == 10     # 15/08 é sábado → segunda 17/08 (em dias úteis seria o instante 12)
    # início → início: começa segunda 03/08; 7 dias corridos depois é a segunda 10/08
    assert linha.corridos(0, 7, False, False) == 5
    assert linha.corridos(0, 0, False, False) == 0
    # término → término: termina 3 dias corridos depois da sexta 07/08 → durante a segunda 10/08 → instante 6
    assert linha.corridos(5, 0, True, True) == 5
    assert linha.corridos(5, 3, True, True) == 6
    # início → término, sem defasagem: igual à regra em dias úteis
    assert linha.corridos(5, 0, False, True) == 5
    # defasagem negativa adianta, sem passar do início da obra
    assert linha.corridos(5, -3, True, False) == 2     # sábado 08/08 − 3 = quarta 05/08
    assert linha.corridos(1, -30, True, False) == 0
