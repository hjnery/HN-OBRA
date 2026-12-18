"""Orçamento-teste de casa térrea contra a planilha de referência montada à mão.

Custos unitários do SINAPI-PI 11/2026, sem desoneração. BDI 22,23% (ver tests/test_bdi.py).

  item  código  serviço           qtd      custo un.  custo total   preço un. (×1,2223)  preço total
  1     Estrutura                                       2.989,62                            3.654,22
  1.1   94971   concreto fck 25     4,35     687,27      2.989,62     840,05                3.654,22
  2     Alvenaria e revestimento                       17.103,44                           20.905,16
  2.1   103328  alvenaria         142,60     108,34     15.449,28     132,42               18.883,09
  2.2   87878   chapisco          285,20       5,80      1.654,16       7,09                2.022,07
  3     Calçada e acessibilidade                        1.437,15                            1.756,61
  3.1   104658  piso podotátil      3,75     154,98        581,18     189,43                  710,36
  3.2   105002  rampa               1,00     855,97        855,97   1.046,25                1.046,25
  TOTAL                                                21.530,21                           26.315,99
"""

from decimal import Decimal as D

from hnobra.nucleo.dinheiro import Modo
from hnobra.nucleo.orcamento import Custos, Linha, calcular, repartir


def _item(id, pai, ordem, qtd, mat, mo="0", eq="0", bdi="geral"):
    return Linha(id=id, pai=pai, ordem=ordem, tipo="item", quantidade=D(qtd),
                 custos=Custos(D(mat), D(mo), D(eq)), bdi_tipo=bdi)


def _grupo(id, pai, ordem, mult="1"):
    return Linha(id=id, pai=pai, ordem=ordem, tipo="grupo", multiplicador=D(mult))


def casa_terrea():
    return [
        _grupo("e1", None, 0), _item("i11", "e1", 0, "4.35", "450.00", "200.00", "37.27"),
        _grupo("e2", None, 1), _item("i21", "e2", 0, "142.60", "60.34", "48.00"),
        _item("i22", "e2", 1, "285.20", "2.10", "3.70"),
        _grupo("e3", None, 2), _item("i31", "e3", 0, "3.75", "154.98"), _item("i32", "e3", 1, "1", "855.97"),
    ]


BDI = {"geral": D("22.23"), "diferenciado": D("14.02")}


def test_casa_terrea_bate_com_a_planilha_de_referencia():
    r = calcular(casa_terrea(), BDI, Modo.ARREDONDAR)
    por_id = {l.id: l for l in r.linhas}
    assert [l.numero for l in r.linhas] == ["1", "1.1", "2", "2.1", "2.2", "3", "3.1", "3.2"]
    esperado = {  # id: (custo unitário, custo total, preço unitário, preço total)
        "i11": ("687.27", "2989.62", "840.05", "3654.22"),
        "i21": ("108.34", "15449.28", "132.42", "18883.09"),
        "i22": ("5.80", "1654.16", "7.09", "2022.07"),
        "i31": ("154.98", "581.18", "189.43", "710.36"),
        "i32": ("855.97", "855.97", "1046.25", "1046.25"),
    }
    for id, (cu, ct, pu, pt) in esperado.items():
        l = por_id[id]
        assert (l.custo_unitario, l.custo_total, l.preco_unitario, l.preco_total) == (D(cu), D(ct), D(pu), D(pt)), id
    assert (por_id["e1"].custo_total, por_id["e1"].preco_total) == (D("2989.62"), D("3654.22"))
    assert (por_id["e2"].custo_total, por_id["e2"].preco_total) == (D("17103.44"), D("20905.16"))
    assert (por_id["e3"].custo_total, por_id["e3"].preco_total) == (D("1437.15"), D("1756.61"))
    assert r.custo_total == D("21530.21")
    assert r.preco_total == D("26315.99")
    assert r.valor_bdi == D("4785.78")


def test_separacao_de_mao_de_obra_fecha_com_o_total():
    r = calcular(casa_terrea(), BDI, Modo.ARREDONDAR)
    l = {x.id: x for x in r.linhas}["i21"]
    # mão de obra: 48,00 × 1,2223 = 58,6704 → 58,67; × 142,60 = 8.366,342 → 8.366,34
    assert l.preco_unitario_mao_obra == D("58.67")
    assert l.preco_total_mao_obra == D("8366.34")
    assert l.preco_total_material == D("18883.09") - D("8366.34")
    assert r.preco_total_mao_obra + r.preco_total_material == r.preco_total


def test_etapa_multiplicada_e_bdi_diferenciado():
    linhas = [
        _grupo("casas", None, 0, mult="10"),  # 10 casas iguais
        _grupo("cob", "casas", 0),
        _item("telha", "cob", 0, "80", "50.00"),
        _item("elev", "casas", 1, "1", "1000.00", bdi="diferenciado"),
        _item("taxa", "casas", 2, "1", "100.00", bdi="nenhum"),
    ]
    r = calcular(linhas, BDI, Modo.ARREDONDAR)
    l = {x.id: x for x in r.linhas}
    assert l["telha"].preco_total == D("4889.60")  # 50 × 1,2223 = 61,12; × 80
    assert l["elev"].preco_unitario == D("1140.20")
    assert l["taxa"].preco_unitario == D("100.00")
    assert l["cob"].preco_total == D("4889.60")
    assert l["casas"].preco_total == D("61298.00")  # 10 × (4.889,60 + 1.140,20 + 100,00)
    assert l["casas"].custo_total == D("51000.00")
    assert r.preco_total == D("61298.00")
    assert [x.nivel for x in r.linhas] == [1, 2, 3, 2, 2]


def test_truncar_em_vez_de_arredondar():
    r = calcular([_grupo("e", None, 0), _item("i", "e", 0, "3.75", "154.98")], BDI, Modo.TRUNCAR)
    l = r.linhas[1]
    assert l.custo_total == D("581.17")  # 581,175 truncado
    assert l.preco_total == D("710.36")  # 189,43 × 3,75 = 710,3625


def test_orcamento_vazio():
    r = calcular([], BDI, Modo.ARREDONDAR)
    assert (r.linhas, r.custo_total, r.preco_total) == ([], D("0.00"), D("0.00"))


def test_repartir_custo_em_material_mao_de_obra_e_equipamento():
    # custo publicado 108,34; brutos (sem truncar) somam 108,40: a diferença fica no material
    c = repartir(D("108.34"), {"material": D("60.40"), "mao_obra": D("45.00"), "equipamento": D("3.00")})
    assert c.mao_obra == D("44.98")  # 108,34 × 45 / 108,40 = 44,9751
    assert c.equipamento == D("3.00")  # 108,34 × 3 / 108,40 = 2,9983
    assert c.material == D("60.36")  # o que sobra, para a soma dar exatamente o custo publicado
    assert c.total == D("108.34")
    assert repartir(D("10.00"), {}) == Custos(D("10.00"), D("0.00"), D("0.00"))


def test_desconto_linear_reduz_todos_os_precos_unitarios_e_mantem_o_custo():
    # licitação: dar 10% de desconto sobre o preço; cada preço unitário = custo × (1 + BDI) × (1 − 10%), em 2 casas
    r = calcular(casa_terrea(), BDI, Modo.ARREDONDAR, desconto=D("10"))
    por_id = {l.id: l for l in r.linhas}
    assert por_id["i11"].preco_unitario == D("756.05")      # 687,27 × 1,2223 × 0,90 = 756,0451
    assert por_id["i32"].preco_unitario == D("941.63")      # 855,97 × 1,2223 × 0,90 = 941,6269
    assert r.custo_total == D("21530.21")                   # o custo (e a origem) não muda
    assert abs(r.preco_total - D("26315.99") * D("0.9")) < D("1.00")
    # mão de obra com o mesmo fator, para as parcelas fecharem
    assert por_id["i11"].preco_unitario_mao_obra == D("220.01")  # 200 × 1,2223 × 0,90 = 220,014


def test_desconto_zero_nao_muda_nada():
    assert calcular(casa_terrea(), BDI, Modo.ARREDONDAR, desconto=D(0)).preco_total == D("26315.99")
