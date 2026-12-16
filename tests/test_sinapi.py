import io
import os
import zipfile
from decimal import Decimal as D
from pathlib import Path

import openpyxl
import pytest

from hnobra.dados.banco import abrir
from hnobra.dados.bases import ImportacaoRecusada, buscar, gravar_sinapi, itens_composicao, listar_referencias
from hnobra.importadores.conferencia import conferir
from hnobra.importadores.sinapi import LayoutDesconhecido, _codigo, ler_pacote

AMOSTRA = Path(__file__).parent / "amostras" / "sinapi_2026_11_amostra.zip"


@pytest.fixture(scope="module")
def pacote():
    return ler_pacote(AMOSTRA, ("PI",))


def test_le_mes_e_cadastros(pacote):
    assert pacote.mes == "2026-11"
    assert pacote.emissao == "11/12/2026"
    assert len(pacote.composicoes) == 25
    assert len(pacote.insumos) == 33
    assert 104658 in pacote.composicoes


def test_custo_publicado_do_piso_podotatil_pi(pacote):
    # SINAPI 11/2026, PI, sem desoneração: 104658 = R$ 154,98 (valor do relatório da Caixa)
    assert pacote.custos[("PI", "SD")][104658][0] == D("154.98")


def test_conferencia_aprova_os_tres_regimes(pacote):
    for regime in ("SD", "CD", "SE"):
        c = conferir(pacote, "PI", regime)
        assert c.aprovada, c.divergentes
        assert c.conferidas == 25


def test_conferencia_detecta_preco_adulterado(pacote):
    import copy

    adulterado = copy.deepcopy(pacote)
    cod = next(iter(adulterado.precos[("PI", "SD")]))
    preco, origem, sp = adulterado.precos[("PI", "SD")][cod]
    adulterado.precos[("PI", "SD")][cod] = (preco + D("1.00"), origem, sp)
    c = conferir(adulterado, "PI", "SD")
    assert not c.aprovada and c.divergentes


def test_insumo_sem_preco_no_pi_usa_preco_de_sao_paulo(pacote):
    # 37395 (pino de aço) não tem coleta no PI em 11/2026; a Caixa usa o preço de SP (R$ 46,23)
    preco, _, atribuido = pacote.precos[("PI", "SD")][37395]
    assert preco == D("46.23") and atribuido
    # e a alvenaria 103328, que usa esse pino, bate com o custo publicado (R$ 108,34)
    assert pacote.custos[("PI", "SD")][103328][0] == D("108.34")


def test_codigo_em_formula_hyperlink():
    assert _codigo('=HYPERLINK("#"&CELL("address",OFFSET(Analítico!$B$1,MATCH(104658,Analítico!$B:$B,0)-1,3)),104658)') == 104658
    assert _codigo(87878) == 87878


def test_layout_diferente_gera_erro_claro(tmp_path):
    # troca o título de uma coluna da aba ISD e confirma que o importador recusa
    destino = tmp_path / "alterado.zip"
    with zipfile.ZipFile(AMOSTRA) as zin, zipfile.ZipFile(destino, "w") as zout:
        for nome in zin.namelist():
            dados = zin.read(nome)
            if nome.startswith("SINAPI_Refer"):
                wb = openpyxl.load_workbook(io.BytesIO(dados))
                wb["ISD"]["C10"] = "Descrição alterada"
                b = io.BytesIO()
                wb.save(b)
                dados = b.getvalue()
            zout.writestr(nome, dados)
    with pytest.raises(LayoutDesconhecido, match="ISD"):
        ler_pacote(destino)


def test_pacote_incompleto(tmp_path):
    destino = tmp_path / "incompleto.zip"
    with zipfile.ZipFile(AMOSTRA) as zin, zipfile.ZipFile(destino, "w") as zout:
        for nome in zin.namelist():
            if "mao_de_obra" not in nome:
                zout.writestr(nome, zin.read(nome))
    with pytest.raises(LayoutDesconhecido, match="mao_de_obra"):
        ler_pacote(destino)


def test_grava_busca_e_abre_composicao(tmp_path, pacote):
    con = abrir(tmp_path, "bases")
    resultado = gravar_sinapi(con, pacote, AMOSTRA)
    assert all(c.aprovada for c in resultado.conferencias)
    refs = listar_referencias(con)
    assert {(r["uf"], r["regime"]) for r in refs} == {("PI", "SD"), ("PI", "CD"), ("PI", "SE")}

    achados = buscar(con, "podotátil ALERTA", "composicao", "PI", "SD")
    assert [a["codigo"] for a in achados] == [104658]
    assert achados[0]["valor"] == "154.98"
    assert buscar(con, "104658", "composicao", "PI", "SD")[0]["codigo"] == 104658

    itens = itens_composicao(con, 104658, "PI", "SD", "2026-11")
    assert itens and all(i["preco"] is not None for i in itens)
    con.close()


def test_reimportar_mesma_uf_e_recusado_sem_gravar_nada(tmp_path, pacote):
    con = abrir(tmp_path, "bases")
    gravar_sinapi(con, pacote, AMOSTRA)
    antes = con.execute("SELECT COUNT(*) FROM insumo_preco").fetchone()[0]
    with pytest.raises(ImportacaoRecusada, match="já importado"):
        gravar_sinapi(con, pacote, AMOSTRA)
    assert con.execute("SELECT COUNT(*) FROM insumo_preco").fetchone()[0] == antes
    con.close()


def test_outra_uf_sob_demanda_reaproveita_o_pacote(tmp_path):
    con = abrir(tmp_path, "bases")
    gravar_sinapi(con, ler_pacote(AMOSTRA, ("PI",)), AMOSTRA)
    gravar_sinapi(con, ler_pacote(AMOSTRA, ("CE",)), AMOSTRA)
    assert con.execute("SELECT COUNT(*) FROM pacote").fetchone()[0] == 1
    assert {r["uf"] for r in listar_referencias(con)} == {"PI", "CE"}
    con.close()


@pytest.mark.skipif(not os.environ.get("HNOBRA_SINAPI_ZIP"), reason="pacote completo não informado")
def test_pacote_completo_real():
    """Roda com o ZIP real: HNOBRA_SINAPI_ZIP=caminho/SINAPI-2026-11-formato-xlsx.zip pytest"""
    p = ler_pacote(Path(os.environ["HNOBRA_SINAPI_ZIP"]), ("PI",))
    for regime in ("SD", "CD", "SE"):
        c = conferir(p, "PI", regime)
        assert c.aprovada and c.conferidas > 8500, (regime, c.conferidas, c.divergentes[:5])
