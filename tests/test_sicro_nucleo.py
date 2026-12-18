"""Regra de cálculo do SICRO, conferida à mão com duas composições reais do SICRO-PI 07/2026.

0307731 (aparelho de apoio de neoprene, produção 2 dm³/h, FIC 0,02031):
  mão de obra: 2 × 29,3230 = 58,6460 → execução 58,6460 / 2 = 29,3230
  FIC: 0,02031 × 29,3230 = 0,59555 → 0,5956
  material: 1 × 147,7176 + 0,00627 × 328,6848 (2,06085 → 2,0609) = 149,7785
  subtotal 179,6971; tempo fixo: 0,0032 × 37,44 (0,1198) + 0,00007 × 37,44 (0,0026) = 0,1224
  total 179,8195 → R$ 179,82

0308308 (aparelho de apoio metálico, produção 2 un/h, FIC 0,02133), com equipamento:
  equipamento: 0,48193 × (1 × 422,0174 + 0 × 217,3048) = 203,3828
  mão de obra: 4 × 23,5469 + 1 × 35,1473 = 129,3349 → execução (203,3828 + 129,3349) / 2 = 166,35885 → 166,3589
  FIC incide sobre mão de obra + equipamento parado: (129,3349 + 0,48193 × 217,3048 [104,7257]) / 2 = 117,0303
       × 0,02133 = 2,49626 → 2,4963
  material 4.890,0020; auxiliar 0,02305 × 3.785,91 = 87,2652; subtotal 5.146,1224
  tempo fixo 0,038 × 20,94 = 0,7957; total 5.146,9181 → R$ 5.146,92
"""

from decimal import Decimal as D

from hnobra.nucleo.sicro import ComposicaoSicro, LinhaSicro, coeficientes, custo_sicro

PRECOS = {("INSUMO", 39821): D("29.323"), ("INSUMO", 20798): D("147.7176"), ("INSUMO", 20786): D("328.6848"),
          ("COMPOSICAO", 5914655): D("37.44"),
          ("INSUMO", 19050): D("422.0174"), ("INSUMO", 49050): D("217.3048"), ("INSUMO", 39801): D("23.5469"),
          ("INSUMO", 39830): D("35.1473"), ("INSUMO", 22758): D("4890.002"), ("COMPOSICAO", 1108059): D("3785.91"),
          ("COMPOSICAO", 5915373): D("20.94")}


def preco(tipo, codigo):
    return PRECOS.get((tipo, codigo))


NEOPRENE = ComposicaoSicro(producao=D("2"), fic=D("0.02031"), linhas=(
    LinhaSicro("B", "INSUMO", 39821, D("2")),
    LinhaSicro("C", "INSUMO", 20798, D("1")),
    LinhaSicro("C", "INSUMO", 20786, D("0.00627")),
    LinhaSicro("E", "COMPOSICAO", 5914655, D("0.0032")),
    LinhaSicro("E", "COMPOSICAO", 5914655, D("0.00007"))))

METALICO = ComposicaoSicro(producao=D("2"), fic=D("0.02133"), linhas=(
    LinhaSicro("A", "INSUMO", 19050, D("0.48193"), operativa=D("1"), improdutiva=D("0"), codigo_improdutivo=49050),
    LinhaSicro("B", "INSUMO", 39801, D("4")),
    LinhaSicro("B", "INSUMO", 39830, D("1")),
    LinhaSicro("C", "INSUMO", 22758, D("1")),
    LinhaSicro("D", "COMPOSICAO", 1108059, D("0.02305")),
    LinhaSicro("E", "COMPOSICAO", 5915373, D("0.038"))))


def test_composicao_so_com_mao_de_obra_material_e_tempo_fixo():
    r = custo_sicro(NEOPRENE, preco)
    assert r.execucao == D("29.3230")
    assert r.fic == D("0.5956")
    assert r.material == D("149.7785")
    assert r.subtotal == D("179.6971")
    assert r.tempo_fixo == D("0.1224")
    assert r.custo == D("179.82")


def test_fic_incide_sobre_mao_de_obra_e_equipamento_parado():
    r = custo_sicro(METALICO, preco)
    assert r.equipamento_horario == D("203.3828")
    assert r.mao_obra_horario == D("129.3349")
    assert r.execucao == D("166.3589")
    assert r.fic == D("2.4963")
    assert r.auxiliares == D("87.2652")
    assert r.subtotal == D("5146.1224")
    assert r.custo == D("5146.92")


def test_sem_fic_e_material_sem_preco_conta_zero_e_e_avisado():
    # o SICRO publica o custo sem o material que não tem preço na tabela (ex.: materiais betuminosos, pagos à parte)
    comp = ComposicaoSicro(producao=D("1"), fic=None, linhas=(
        LinhaSicro("B", "INSUMO", 39821, D("1")), LinhaSicro("C", "INSUMO", 21955, D("0.05"))))
    r = custo_sicro(comp, preco)
    assert r.fic == D("0")
    assert r.custo == D("29.32")
    assert r.sem_preco == [("INSUMO", 21955)]


def test_partes_por_classe_somam_o_custo_antes_do_arredondamento():
    r = custo_sicro(METALICO, preco, partes_de=lambda cod: {"material": D("3000"), "mao_obra": D("785.91")}
                    if cod == 1108059 else {"equipamento": D("20.94")})
    # equipamento: 203,3828/2 + parte do FIC do equipamento parado + tempo fixo
    assert sum(r.partes.values()).quantize(D("0.01")) == D("5146.92")
    assert r.partes["material"] > D("4890")
    assert set(r.partes) == {"material", "mao_obra", "equipamento"}


def test_adicional_percentual_sobre_a_secao():
    # 0919210 (rampa de lavagem): "Instalações hidráulicas... (10,00%)" sobre as atividades auxiliares.
    # 2 × 100,00 + 0,5 × 30,15 (15,075 → 15,0750) = 215,0750; adicional 10% = 21,5075; total 236,5825 → 236,58
    precos = {("COMPOSICAO", 1): D("100.00"), ("COMPOSICAO", 2): D("30.15")}
    comp = ComposicaoSicro(producao=D("1"), fic=None, linhas=(
        LinhaSicro("D", "COMPOSICAO", 1, D("2")), LinhaSicro("D", "COMPOSICAO", 2, D("0.5")),
        LinhaSicro("D", "ADICIONAL", 0, D("0.10"))))
    r = custo_sicro(comp, lambda t, c: precos.get((t, c)))
    assert r.linhas == [D("200.0000"), D("15.0750"), D("21.5075")]
    assert r.auxiliares == D("236.5825")
    assert r.custo == D("236.58")
    assert sum(r.partes.values()) == D("236.5825")
    assert coeficientes(comp) == [("COMPOSICAO", 1, D("2.20")), ("COMPOSICAO", 2, D("0.550"))]


def test_coeficientes_lineares_reproduzem_o_custo():
    # horas produtivas e paradas (com o FIC) de equipamento, horas de mão de obra (com o FIC), materiais e auxiliares
    linhas = dict(((t, c), q) for t, c, q in coeficientes(METALICO))
    assert linhas[("INSUMO", 19050)] == D("0.48193") / 2
    assert linhas[("INSUMO", 49050)] == D("0.48193") * D("0.02133") / 2
    assert linhas[("INSUMO", 39801)] == 4 * D("1.02133") / 2
    total = sum(q * PRECOS[chave] for chave, q in linhas.items())
    assert abs(total - D("5146.92")) < D("0.01")
