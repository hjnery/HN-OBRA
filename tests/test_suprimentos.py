"""Plano de suprimentos: pedidos pela janela de consumo, lote de compra, saldo a comprar e data de contratar.

Exemplo da especificação (cimento, 1.000 sacos): consumo de 100 sacos por semana nas semanas 1 e 2, 150 nas
semanas 3 e 4 e 250 nas semanas 5 e 6; janela de 2 semanas → pedidos de 200 (20%), 300 (30%) e 500 (50%).
Depois do 1º pedido faltam 800; depois do 2º, 500.
"""

from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from hnobra.nucleo.suprimentos import (Parametros, arredondar_lote, consumo_semanal, data_de_contratar, familia_de,
                                       pedidos, situacao)

SEG = date(2026, 8, 3)  # segunda-feira
CIMENTO = [(SEG + timedelta(weeks=s), D(q)) for s, q in enumerate((100, 100, 150, 150, 250, 250))]


def test_exemplo_do_cimento():
    plano = pedidos(CIMENTO, Parametros(prazo=2, margem=1, janela=14, lote=D(1)))
    assert [(p.quantidade, p.percentual, p.saldo) for p in plano] == [
        (D(200), D("20.00"), D(800)), (D(300), D("30.00"), D(500)), (D(500), D("50.00"), D(0))]
    # precisa estar na obra no 1º dia da janela; pede-se prazo + margem antes
    assert [p.na_obra for p in plano] == [SEG, SEG + timedelta(weeks=2), SEG + timedelta(weeks=4)]
    assert plano[0].pedir_em == date(2026, 7, 31) and plano[1].pedir_em == date(2026, 8, 14)


def test_saldo_a_comprar_depois_de_cada_pedido_feito():
    s = situacao(D(1000), [D(200)])
    assert (s.pedido, s.saldo, s.pct_pedido, s.pct_falta) == (D(200), D(800), D("20.00"), D("80.00"))
    s = situacao(D(1000), [D(200), D(300)])
    assert (s.pedido, s.saldo, s.pct_pedido, s.pct_falta) == (D(500), D(500), D("50.00"), D("50.00"))
    # comprou a mais (lote): o saldo não fica negativo
    s = situacao(D(1000), [D(600), D(450)])
    assert (s.saldo, s.pct_falta) == (D(0), D("0.00"))
    assert situacao(D(0), []).pct_falta == D("0.00")


def test_o_que_ja_foi_pedido_cobre_o_comeco_do_consumo():
    # com 500 sacos já pedidos, só falta sugerir o pedido das semanas 5 e 6
    plano = pedidos(CIMENTO, Parametros(prazo=2, margem=1, janela=14, lote=D(1)), ja_pedido=D(500))
    assert [(p.na_obra, p.quantidade, p.saldo) for p in plano] == [(SEG + timedelta(weeks=4), D(500), D(0))]
    # pediu 250: sobra 50 depois das 2 primeiras semanas, que abatem do pedido seguinte
    plano = pedidos(CIMENTO, Parametros(prazo=2, margem=1, janela=14, lote=D(1)), ja_pedido=D(250))
    assert [(p.quantidade, p.saldo) for p in plano] == [(D(250), D(500)), (D(500), D(0))]


def test_arredondamento_por_lote():
    assert arredondar_lote(D("1234.5"), D(50)) == D(1250)   # cimento em kg, saco de 50 kg
    assert arredondar_lote(D(1250), D(50)) == D(1250)       # lote cheio não sobe
    assert arredondar_lote(D("3900.01"), D(1000)) == D(4000)  # blocos por milheiro
    assert arredondar_lote(D("7.3"), D("0.5")) == D("7.5")    # concreto usinado de meio em meio m³
    assert arredondar_lote(D("7.3"), D(0)) == D("7.3")        # sem lote: a quantidade exata
    assert arredondar_lote(D(0), D(50)) == D(0)


def test_sobra_do_lote_abate_do_pedido_seguinte():
    # 120 kg por semana, saco de 50 kg, janela de 1 semana:
    # 150 (sobram 30) · precisa de 90 → 100 (sobram 10) · precisa de 110 → 150 (sobram 40)
    consumo = [(SEG + timedelta(weeks=s), D(120)) for s in range(3)]
    plano = pedidos(consumo, Parametros(prazo=2, margem=0, janela=7, lote=D(50)))
    assert [p.quantidade for p in plano] == [D(150), D(100), D(150)]
    assert [p.saldo for p in plano] == [D(210), D(110), D(0)]    # 360 − 150, − 100, e o lote passa do total
    assert plano[0].percentual == D("41.67")                     # 150 ÷ 360


def test_janela_zero_compra_tudo_de_uma_vez_e_dias_fora_de_ordem():
    consumo = [(SEG + timedelta(days=9), D(3)), (SEG, D(1)), (SEG + timedelta(days=40), D(2)), (SEG, D(1))]
    plano = pedidos(consumo, Parametros(prazo=40, margem=5, janela=0, lote=D(1)))
    assert [(p.pedir_em, p.na_obra, p.quantidade, p.saldo) for p in plano] == [(SEG - timedelta(days=45), SEG, D(7), D(0))]
    assert pedidos([], Parametros(prazo=1, margem=0, janela=7, lote=D(1))) == []


def test_parametros_invalidos():
    for errado in (dict(prazo=-1), dict(margem=-1), dict(janela=-1), dict(lote=D(-1))):
        with pytest.raises(ValueError):
            Parametros(**(dict(prazo=1, margem=0, janela=7, lote=D(1)) | errado))


def test_consumo_por_semana():
    consumo = [(date(2026, 8, 5), D(2)), (date(2026, 8, 8), D(3)), (date(2026, 8, 10), D(4)), (date(2026, 8, 24), D(1))]
    assert consumo_semanal(consumo) == [(date(2026, 8, 3), D(5)), (date(2026, 8, 10), D(4)), (date(2026, 8, 17), D(0)),
                                        (date(2026, 8, 24), D(1))]


def test_data_de_contratar():
    # esquadria sob medida: instala em 01/10; 10 dias para contratar e 40 de fabricação
    assert data_de_contratar(date(2026, 10, 1), antecedencia=10, prazo=40) == date(2026, 8, 12)
    with pytest.raises(ValueError):
        data_de_contratar(date(2026, 10, 1), antecedencia=-1, prazo=0)


def test_familia_pelo_nome_do_insumo():
    assert familia_de("CIMENTO PORTLAND COMPOSTO CP II-32") == "cimento"
    assert familia_de("ARGAMASSA INDUSTRIALIZADA MULTIUSO") == "cimento"
    assert familia_de("AREIA MEDIA - POSTO JAZIDA/FORNECEDOR") == "areia_brita"
    assert familia_de("PEDRA BRITADA N. 1 (9,5 a 19 MM)") == "areia_brita"
    assert familia_de("ACO CA-50, 10,0 MM, VERGALHAO") == "aco"
    assert familia_de("BLOCO CERAMICO / TIJOLO VAZADO PARA ALVENARIA DE VEDACAO") == "blocos"
    assert familia_de("CONCRETO USINADO BOMBEAVEL, CLASSE DE RESISTENCIA C25") == "concreto"
    assert familia_de("REVESTIMENTO CERÂMICO PARA PISO") == "ceramica"
    assert familia_de("BACIA SANITARIA (VASO) CONVENCIONAL") == "loucas"
    assert familia_de("JANELA DE ALUMINIO DE CORRER") == "esquadrias"
    assert familia_de("ELEVADOR DE PASSAGEIROS") == "elevador"
    assert familia_de("PREGO DE ACO POLIDO COM CABECA 18 X 30") == "outros"


def test_residuo_de_divisao_nao_vira_pedido():
    # 1 unidade repartida em 3 dias: a soma das dízimas fica um fio abaixo de 1 e não pode gerar um pedido de zero
    terco = D(1) / D(3)
    consumo = [(SEG + timedelta(days=d), terco) for d in range(3)]
    plano = pedidos(consumo, Parametros(prazo=1, margem=0, janela=2, lote=D(0)), ja_pedido=terco + terco)
    assert len(plano) == 1 and plano[0].na_obra == SEG + timedelta(days=2)
    assert pedidos(consumo, Parametros(prazo=1, margem=0, janela=2, lote=D(0)), ja_pedido=D(1) - D("1e-20")) == []


def test_perfil_dobrado_de_terca_e_de_estoque_nao_estrutura_metalica_fabricada():
    # perfil U enrijecido (terça) se compra pronto na loja; não espera os 45 dias de fabricação
    assert familia_de('PERFIL "U" ENRIJECIDO, EM CHAPA DOBRADA DE ACO LAMINADO, E = 3,75 MM') == "perfil"
    assert familia_de('PERFIL "I" DE ACO LAMINADO, ALMA 4"') == "metalica"


def test_pedido_infimo_antes_do_consumo_principal_vira_compra_local():
    # 2 L de tinta na 1ª semana (placa de obra) e 300 L dois meses depois: os 2 L não são o 1º pedido "de verdade";
    # saem como compra local, 1 dia antes, sem o prazo e a margem da família
    consumo = [(SEG, D(2)), (SEG + timedelta(weeks=8), D(300))]
    plano = pedidos(consumo, Parametros(prazo=3, margem=10, janela=14, lote=D(0)))
    assert [(p.quantidade, p.local) for p in plano] == [(D(2), True), (D(300), False)]
    assert plano[0].pedir_em == SEG - timedelta(days=1)
    assert plano[1].pedir_em == SEG + timedelta(weeks=8) - timedelta(days=13)
    # pedido pequeno que é o único (ou o último) segue a regra normal
    unico = pedidos([(SEG, D(2))], Parametros(prazo=3, margem=10, janela=14, lote=D(0)))
    assert not unico[0].local and unico[0].pedir_em == SEG - timedelta(days=13)
