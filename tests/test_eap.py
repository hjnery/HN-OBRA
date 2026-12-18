import pytest

from hnobra.nucleo.eap import ErroEAP, No, excluir, inserir, mover, numerar


def arvore():
    """1 Fundação {1.1 item, 1.2 Sapatas {1.2.1 Armação {1.2.1.1 item, 1.2.1.2 item}}}, 2 Estrutura {2.1 item}."""
    nos = []
    nos = inserir(nos, "fund", None, "grupo")
    nos = inserir(nos, "estr", None, "grupo")
    nos = inserir(nos, "esc", "fund", "item")
    nos = inserir(nos, "sap", "fund", "grupo")
    nos = inserir(nos, "arm", "sap", "grupo")
    nos = inserir(nos, "aco", "arm", "item")
    nos = inserir(nos, "forma", "arm", "item")
    nos = inserir(nos, "pilar", "estr", "item")
    return nos


def test_numeracao_em_quatro_niveis():
    assert numerar(arvore()) == {"fund": "1", "esc": "1.1", "sap": "1.2", "arm": "1.2.1", "aco": "1.2.1.1",
                                 "forma": "1.2.1.2", "estr": "2", "pilar": "2.1"}


def test_inserir_no_meio_renumera_os_seguintes():
    nos = inserir(arvore(), "loc", "fund", "item", posicao=0)
    n = numerar(nos)
    assert (n["loc"], n["esc"], n["sap"], n["arm"], n["aco"]) == ("1.1", "1.2", "1.3", "1.3.1", "1.3.1.1")


def test_inserir_etapa_antes_renumera_tudo():
    n = numerar(inserir(arvore(), "prel", None, "grupo", posicao=0))
    assert (n["prel"], n["fund"], n["aco"], n["estr"], n["pilar"]) == ("1", "2", "2.2.1.1", "3", "3.1")


def test_excluir_remove_a_subarvore_e_renumera():
    nos = excluir(arvore(), "sap")
    assert numerar(nos) == {"fund": "1", "esc": "1.1", "estr": "2", "pilar": "2.1"}
    assert numerar(excluir(arvore(), "fund")) == {"estr": "1", "pilar": "1.1"}


def test_mover_entre_etapas():
    nos = mover(arvore(), "esc", "estr", 0)
    n = numerar(nos)
    assert (n["esc"], n["pilar"], n["sap"], n["aco"]) == ("2.1", "2.2", "1.1", "1.1.1.1")


def test_mover_dentro_do_mesmo_pai():
    n = numerar(mover(arvore(), "forma", "arm", 0))
    assert (n["forma"], n["aco"]) == ("1.2.1.1", "1.2.1.2")
    n = numerar(mover(arvore(), "fund", None, 1))
    assert (n["estr"], n["fund"], n["aco"]) == ("1", "2", "2.2.1.1")


def test_mover_grupo_leva_os_filhos():
    n = numerar(mover(arvore(), "arm", "estr", 1))
    assert (n["arm"], n["aco"], n["forma"]) == ("2.2", "2.2.1", "2.2.2")


def test_limite_de_quatro_niveis():
    with pytest.raises(ErroEAP, match="4 níveis"):
        inserir(arvore(), "g5", "arm", "grupo")  # grupo no nível 4 não teria onde pôr itens
    nos = inserir(arvore(), "sub", "estr", "grupo")
    with pytest.raises(ErroEAP, match="4 níveis"):
        mover(nos, "sap", "sub", 0)  # sap tem 3 níveis abaixo de si; ficaria com 5


def test_regras_de_estrutura():
    with pytest.raises(ErroEAP, match="etapa"):
        inserir([], "x", None, "item")  # item precisa estar dentro de uma etapa
    with pytest.raises(ErroEAP, match="não pode ter filhos"):
        inserir(arvore(), "x", "esc", "item")
    with pytest.raises(ErroEAP, match="dentro dele mesmo"):
        mover(arvore(), "fund", "arm", 0)
    with pytest.raises(ErroEAP, match="etapa"):
        mover(arvore(), "esc", None, 0)


def test_ordens_ficam_contiguas():
    nos = excluir(mover(arvore(), "esc", "estr", 5), "aco")
    for pai in {n.pai for n in nos}:
        ordens = sorted(n.ordem for n in nos if n.pai == pai)
        assert ordens == list(range(len(ordens)))
