"""Caminho crítico: rede-teste com os quatro tipos de dependência e defasagens, conferida contra a conta à mão.

Instantes em dias úteis (0 = manhã do 1º dia). Início cedo IC, término cedo TC = IC + duração; tarde IT/TT.

  A 5 dias, sem predecessora
  B 4 dias, TI de A
  C 6 dias, II de A + 2
  D 3 dias, TT de C + 1
  E 2 dias, TI de B − 1
  F 4 dias, IT de D + 3      (F termina no mínimo 3 dias depois de D começar)
  G marco, TI de E, D e F

Ida:    A 0–5 · B 5–9 · C 2–8 (0+2) · D termina ≥ 8+1=9 → 6–9 · E começa ≥ 9−1=8 → 8–10
        F termina ≥ 6+3=9 → 5–9 · G = máx(10, 9, 9) = 10 → prazo 10
Volta:  G 10 · E TT 10, IT 8 · F TT 10, IT 6 · D TT mín(10; IT ≤ TT_F−3=7 → TT 10) = 10, IT 7
        C TT ≤ TT_D−1 = 9, IT 3 · B TT ≤ IT_E+1 = 9, IT 5 · A TT mín(IT_B=5; IT ≤ IT_C−2=1 → TT 6) = 5, IT 0
Folga total: A 0 · B 0 · C 1 · D 1 · E 0 · F 1 · G 0 → crítico A, B, E, G
Folga livre: A 0 · B (8+1−9) 0 · C (9−1−8) 0 · D mín(10−9; 9−3−6) 0 · E 0 · F (10−9) 1 · G 0
"""

import pytest

from hnobra.nucleo.cpm import Ciclo, Dependencia, Tarefa, calcular

REDE = [Tarefa("A", 5), Tarefa("B", 4), Tarefa("C", 6), Tarefa("D", 3), Tarefa("E", 2), Tarefa("F", 4), Tarefa("G", 0)]
LIGACOES = [Dependencia("A", "B", "TI", 0), Dependencia("A", "C", "II", 2), Dependencia("C", "D", "TT", 1),
            Dependencia("B", "E", "TI", -1), Dependencia("D", "F", "IT", 3),
            Dependencia("E", "G", "TI", 0), Dependencia("D", "G", "TI", 0), Dependencia("F", "G", "TI", 0)]


def test_rede_de_referencia():
    r = calcular(REDE, LIGACOES)
    assert r.prazo == 10
    datas = {i: (d.inicio_cedo, d.termino_cedo, d.inicio_tarde, d.termino_tarde) for i, d in r.tarefas.items()}
    assert datas == {"A": (0, 5, 0, 5), "B": (5, 9, 5, 9), "C": (2, 8, 3, 9), "D": (6, 9, 7, 10),
                     "E": (8, 10, 8, 10), "F": (5, 9, 6, 10), "G": (10, 10, 10, 10)}
    assert {i: d.folga_total for i, d in r.tarefas.items()} == {"A": 0, "B": 0, "C": 1, "D": 1, "E": 0, "F": 1, "G": 0}
    assert {i: d.folga_livre for i, d in r.tarefas.items()} == {"A": 0, "B": 0, "C": 0, "D": 0, "E": 0, "F": 1, "G": 0}
    assert [i for i, d in r.tarefas.items() if d.critica] == ["A", "B", "E", "G"]


def test_ciclo_e_detectado_com_as_tarefas_envolvidas():
    with pytest.raises(Ciclo) as erro:
        calcular(REDE, LIGACOES + [Dependencia("G", "B", "TI", 0)])
    assert set(erro.value.tarefas) == {"B", "E", "G"}


def test_dependencia_da_tarefa_com_ela_mesma_e_ciclo():
    with pytest.raises(Ciclo):
        calcular([Tarefa("A", 1)], [Dependencia("A", "A", "TI", 0)])


def test_nao_iniciar_antes_de_domina_a_logica():
    r = calcular([Tarefa("A", 2), Tarefa("B", 3, nao_antes=6)], [Dependencia("A", "B", "TI", 0)])
    b = r.tarefas["B"]
    assert (b.inicio_cedo, b.termino_cedo) == (6, 9) and b.restricao_domina
    assert r.tarefas["A"].folga_total == 4 and not r.tarefas["A"].restricao_domina
    # restrição mais cedo que a lógica não manda em nada
    r = calcular([Tarefa("A", 2), Tarefa("B", 3, nao_antes=1)], [Dependencia("A", "B", "TI", 0)])
    assert r.tarefas["B"].inicio_cedo == 2 and not r.tarefas["B"].restricao_domina


def test_data_limite_estourada_da_folga_negativa():
    r = calcular([Tarefa("A", 5), Tarefa("B", 4, limite=7)], [Dependencia("A", "B", "TI", 0)])
    assert r.tarefas["B"].folga_total == -2 and r.tarefas["A"].folga_total == -2
    assert r.tarefas["B"].critica and r.tarefas["B"].restricao_domina
    folgado = calcular([Tarefa("A", 5), Tarefa("B", 4, limite=20)], [Dependencia("A", "B", "TI", 0)])
    assert folgado.tarefas["B"].folga_total == 0 and not folgado.tarefas["B"].restricao_domina


def test_defasagem_negativa_nao_leva_para_antes_do_inicio():
    r = calcular([Tarefa("A", 2), Tarefa("B", 3)], [Dependencia("A", "B", "II", -5)])
    assert r.tarefas["B"].inicio_cedo == 0


def test_duracao_que_depende_da_data():
    """Calendário com dias que rendem menos (chuva, sábado): a função `fim` dá o término para cada início."""
    def fim(t, inicio):  # tarefa X rende metade nos instantes 0 a 3
        if t.id != "X":
            return inicio + t.duracao
        feito, i = 0.0, inicio
        while feito < t.duracao:
            feito += 0.5 if i < 4 else 1
            i += 1
        return i
    r = calcular([Tarefa("X", 3), Tarefa("Y", 2)], [Dependencia("X", "Y", "TT", 0)], fim)
    x, y = r.tarefas["X"], r.tarefas["Y"]
    assert (x.inicio_cedo, x.termino_cedo) == (0, 5)  # 4 × 0,5 + 1
    assert (y.inicio_cedo, y.termino_cedo) == (3, 5)
    assert r.prazo == 5 and x.critica and y.critica


def test_tipo_desconhecido_e_tarefa_inexistente():
    with pytest.raises(ValueError):
        calcular([Tarefa("A", 1), Tarefa("B", 1)], [Dependencia("A", "B", "XX", 0)])
    with pytest.raises(ValueError):
        calcular([Tarefa("A", 1)], [Dependencia("A", "Z", "TI", 0)])


def test_caminho_mais_longo_e_critico_mesmo_com_folga_de_calendario():
    """Y rende metade no instante 2: X pode acabar em 3 em vez de 2 sem mudar o fim de Y, mas é X que comanda."""
    def fim(t, inicio):
        if t.id != "Y":
            return inicio + t.duracao
        return 4 if inicio in (2, 3) else inicio + t.duracao  # começando em 2: 0,5 + 1 → termina em 4; em 3: 1 → 4
    r = calcular([Tarefa("X", 2), Tarefa("Y", 1), Tarefa("Z", 1)], [Dependencia("X", "Y", "TI", 0)], fim)
    assert r.prazo == 4
    assert (r.tarefas["X"].folga_total, r.tarefas["X"].critica) == (1, True)
    assert (r.tarefas["Z"].folga_total, r.tarefas["Z"].critica) == (3, False)


def test_defasagem_em_dias_corridos_usa_a_conversao_do_calendario():
    """Semana de 5 dias úteis: A (5 dias) → B com 7 dias corridos de cura → C; D depende de A sem defasagem.

    A: 0–5 (segunda a sexta). 7 dias corridos depois da sexta é o sábado seguinte → B começa na 3ª segunda (instante 10).
    Em dias úteis, +7 daria o instante 12.
    """
    def corridos(instante, n, de_termino, para_termino):
        dia = (instante - 1) // 5 * 7 + (instante - 1) % 5 if de_termino else instante // 5 * 7 + instante % 5
        alvo = dia + n + (1 if de_termino and not para_termino else 0)
        semana, resto = divmod(max(alvo, 0), 7)
        indice = semana * 5 + resto if resto < 5 else (semana + 1) * 5
        return indice + 1 if de_termino and para_termino else indice

    tarefas = [Tarefa("A", 5), Tarefa("B", 2), Tarefa("C", 1), Tarefa("D", 1)]
    deps = [Dependencia("A", "B", "TI", 7, corridos=True), Dependencia("B", "C", "TI"), Dependencia("A", "D", "TI")]
    r = calcular(tarefas, deps, corridos=corridos)
    assert (r.tarefas["B"].inicio_cedo, r.tarefas["B"].termino_cedo, r.prazo) == (10, 12, 13)
    assert r.tarefas["A"].termino_tarde == 5 and r.tarefas["A"].folga_total == 0 and r.tarefas["A"].critica
    assert r.tarefas["A"].folga_livre == 0
    assert r.tarefas["D"].folga_total == 7 and not r.tarefas["D"].critica
    # sem a conversão do calendário, dias corridos não têm como ser calculados
    with pytest.raises(ValueError, match="corridos"):
        calcular(tarefas, deps)
    # a mesma rede em dias úteis
    uteis = calcular(tarefas, [Dependencia("A", "B", "TI", 7), deps[1], deps[2]])
    assert uteis.tarefas["B"].inicio_cedo == 12
