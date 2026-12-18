"""Importador do SICRO com a amostra real reduzida do SICRO-PI 07/2026 (tests/amostras)."""

import io
import os
import sqlite3
import zipfile
from decimal import Decimal as D
from pathlib import Path

import openpyxl
import pytest

from hnobra.dados import bases
from hnobra.importadores import sicro
from hnobra.importadores.sinapi import LayoutDesconhecido

AMOSTRA = Path(__file__).parent / "amostras" / "sicro_pi_2026_07_amostra.zip"
ANALITICO = "PI 07-2026 Relatório Analítico de Composições de Custos.xlsx"
MATERIAIS = "PI 07-2026 Relatório Sintético de Materiais.xlsx"


@pytest.fixture(scope="module")
def pacote():
    p = sicro.ler_pacote(AMOSTRA)
    p.conferencias = sicro.conferir(p)
    return p


def _alterada(tmp_path, arquivo, mudar, excluir=()):
    """Cópia da amostra com uma planilha alterada por `mudar(ws)`."""
    destino = tmp_path / "alterada.zip"
    with zipfile.ZipFile(AMOSTRA) as origem, zipfile.ZipFile(destino, "w") as novo:
        for nome in origem.namelist():
            if nome in excluir:
                continue
            conteudo = origem.read(nome)
            if nome == arquivo:
                wb = openpyxl.load_workbook(io.BytesIO(conteudo))
                mudar(wb.worksheets[0])
                saida = io.BytesIO()
                wb.save(saida)
                conteudo = saida.getvalue()
            novo.writestr(nome, conteudo)
    return destino


def test_le_referencia_cadastros_e_precos(pacote):
    assert (pacote.uf, pacote.mes, pacote.emissao) == ("PI", "2026-07", "Julho/2026")
    assert len(pacote.estrutura) == 33
    assert pacote.insumos[20798] == ("Material", "Apoio de neoprene fretado", "dm³")
    assert pacote.insumos[39821] == ("Mão de obra", "Pedreiro", "h")
    assert pacote.precos["SD"][39821] == D("29.323")
    assert pacote.precos["CD"][39821] < pacote.precos["SD"][39821]  # desoneração só muda mão de obra e equipamento
    assert pacote.precos["SD"][20798] == pacote.precos["CD"][20798] == D("147.7176")
    # equipamento tem dois preços: hora produtiva (E9050 → 19050) e improdutiva (49050)
    assert (pacote.precos["SD"][19050], pacote.precos["SD"][49050]) == (D("422.0174"), D("217.3048"))
    assert pacote.insumos[49050][1].endswith("(hora improdutiva)")
    assert pacote.precos["SD"][20104] is None  # asfalto diluído CM-30: sem preço na tabela (pago à parte)


def test_estrutura_da_composicao(pacote):
    cbuq = pacote.estrutura[4011463]
    assert (cbuq.producao, cbuq.fic) == (D("99.6"), D("0.07518"))
    assert [l.secao for l in cbuq.linhas] == ["A", "A", "A", "B", "D", "E"]
    vibro = cbuq.linhas[2]
    assert (vibro.codigo, vibro.quantidade, vibro.operativa, vibro.improdutiva, vibro.codigo_improdutivo) == (
        19545, D("1"), D("1"), D("0"), 49545)
    assert pacote.composicoes[4011463] == ("", "Concreto asfáltico - faixa C-12,5 - areia e brita comerciais", "t")
    # momento de transporte não entra no custo, mas fica guardado: 1 t de massa por t, composições LN / RP / P
    assert pacote.transporte[4011463] == [("COMPOSICAO", 6416078, D("1"), 5914359, 5914374, 5914389, None)]
    # adicional percentual sobre a seção (administração do estaleiro: + 5% sobre a mão de obra)
    assert pacote.estrutura[7119788].linhas[-1] == sicro.LinhaSicro("B", "ADICIONAL", 0, D("0.05"))


def test_conferencia_recalcula_tudo_e_bate_com_o_publicado(pacote):
    sd, cd = pacote.conferencias
    assert (sd.regime, sd.conferidas, sd.sem_dados, sd.divergentes) == ("SD", 32, 1, [])
    assert sd.aprovada
    assert pacote.custos["SD"][4011463] == D("233.07")
    assert pacote.custos["SD"][307731] == D("179.82")
    assert pacote.custos["SD"][7119788] == D("218778.63")
    assert pacote.custos["SD"][307730] is None  # junta sem preço de material: custo zero no relatório
    # com desoneração o DNIT não publica: calculado com a mesma regra e os preços desonerados
    assert (cd.regime, cd.calculado, cd.conferidas, cd.aprovada) == ("CD", True, 0, True)
    assert pacote.custos["CD"][4011463] == D("232.73")
    assert pacote.custos["CD"][5914389] == pacote.custos["SD"][5914389] == D("0.91")


def test_preco_alterado_na_tabela_reprova_a_conferencia(tmp_path):
    def mudar(ws):
        linha = next(r for r in ws.iter_rows(min_row=2) if r[0].value == "M0798")
        linha[3].value = 150
    p = sicro.ler_pacote(_alterada(tmp_path, MATERIAIS, mudar))
    sd = sicro.conferir(p)[0]
    assert not sd.aprovada
    assert {c for c, _, _ in sd.divergentes} == {307731}
    con = sqlite3.connect(tmp_path / "b.sqlite")
    with pytest.raises(bases.ImportacaoRecusada, match="0307731"):
        bases.gravar_sicro(con, p, AMOSTRA)
    assert con.execute("SELECT COUNT(*) FROM pacote").fetchone()[0] == 0


def test_layout_diferente_e_erro_claro(tmp_path):
    with pytest.raises(LayoutDesconhecido, match="incompleto.*materiais"):
        sicro.ler_pacote(_alterada(tmp_path, "", lambda ws: None, excluir=(MATERIAIS,)))

    def cabecalho(ws):
        ws["D1"].value = "Preço"
    with pytest.raises(LayoutDesconhecido, match="Sintético de Materiais, cabeçalho"):
        sicro.ler_pacote(_alterada(tmp_path, MATERIAIS, cabecalho))

    def secao(ws):
        celula = next(r[5] for r in ws.iter_rows() if r[0].value == "C - MATERIAL")
        celula.value = "Preço"
    with pytest.raises(LayoutDesconhecido, match="cabeçalho da seção C"):
        sicro.ler_pacote(_alterada(tmp_path, ANALITICO, secao))

    def total(ws):
        celula = next(r[6] for r in ws.iter_rows() if r[6].value == "Subtotal")
        celula.value = "Soma"
    with pytest.raises(LayoutDesconhecido, match="linha de total conhecida"):
        sicro.ler_pacote(_alterada(tmp_path, ANALITICO, total))

    with pytest.raises(LayoutDesconhecido, match="SICRO de PI"):
        sicro.ler_pacote(AMOSTRA, ("CE",))


def test_le_o_7z_como_o_dnit_publica(tmp_path):
    import py7zr

    pasta = tmp_path / "x"
    with zipfile.ZipFile(AMOSTRA) as z:
        z.extractall(pasta)
    destino = tmp_path / "pi-07-2026.7z"
    with py7zr.SevenZipFile(destino, "w") as z:
        for arquivo in pasta.iterdir():
            z.write(arquivo, arquivo.name)
    p = sicro.ler_pacote(destino)
    assert (p.uf, p.mes, len(p.estrutura)) == ("PI", "2026-07", 33)
    assert sicro.ler_pacote(pasta).composicoes == p.composicoes  # pasta com os XLSX também serve


# ---------------------------------------------------------------- gravação em bases.sqlite

@pytest.fixture
def banco(tmp_path, pacote):
    con = sqlite3.connect(tmp_path / "bases.sqlite")
    bases.gravar_sicro(con, pacote, AMOSTRA)
    return con


def test_grava_referencias_e_recusa_repetir(banco, pacote):
    refs = bases.listar_referencias(banco)
    assert [(r["base"], r["mes"], r["uf"], r["regime"], r["conferidas"], r["calculado"]) for r in refs] == [
        ("SICRO", "2026-07", "PI", "CD", 0, True), ("SICRO", "2026-07", "PI", "SD", 32, False)]
    with pytest.raises(bases.ImportacaoRecusada, match="já importado"):
        bases.gravar_sicro(banco, pacote, AMOSTRA)


def test_sicro_e_sinapi_convivem_no_mesmo_banco(banco):
    from hnobra.importadores.sinapi import ler_pacote

    sinapi = Path(__file__).parent / "amostras" / "sinapi_2026_11_amostra.zip"
    bases.gravar_sinapi(banco, ler_pacote(sinapi, ("PI",)), sinapi)
    assert 87878 in {a["codigo"] for a in bases.buscar(banco, "chapisco", "composicao", "PI", "SD")}
    assert bases.buscar(banco, "chapisco", "composicao", "PI", "SD", base="SICRO") == []
    achados = bases.buscar(banco, "concreto asfaltico faixa c", "composicao", "PI", "SD", base="SICRO")
    a = achados[0]
    assert (a["base"], a["codigo"], a["valor"], a["unidade"], a["mes"]) == ("SICRO", 4011463, "233.07", "t", "2026-07")


def test_busca_por_codigo_como_o_dnit_escreve(banco):
    assert bases.buscar(banco, "0307731", "composicao", "PI", "SD", base="SICRO")[0]["codigo"] == 307731
    assert bases.buscar(banco, "m0798", "insumo", "PI", "SD", base="SICRO")[0]["descricao"] == "Apoio de neoprene fretado"
    cd = bases.buscar(banco, "4011463", "composicao", "PI", "CD", base="SICRO")
    assert cd[0]["valor"] == "232.73"


def test_servico_reparte_o_custo_em_material_mao_de_obra_e_equipamento(banco):
    s = bases.servico(banco, "SICRO", "PI", "SD", "2026-07", "COMPOSICAO", 4011209)  # regularização do subleito
    c = s["custos"]
    assert (s["unidade"], c.total) == ("m²", D("1.90"))
    assert c.material == 0 and c.equipamento > c.mao_obra > 0
    assert bases.servico(banco, "SICRO", "PI", "SD", "2026-07", "COMPOSICAO", 307730)["custos"] is None
    assert bases.custo_unitario(banco, "SICRO", "PI", "SD", "2026-07", "INSUMO", 49050) == D("217.3048")


def test_composicao_aberta_com_secoes_totais_e_transporte(banco):
    a = bases.sicro_aberta(banco, 4011463, "PI", "SD", "2026-07")
    assert (a["producao"], a["fic"], a["unidade"]) == ("99.6", "0.07518", "t")
    vibro = a["linhas"][2]
    assert (vibro["secao"], vibro["codigo"], vibro["coeficiente"], vibro["operativa"], vibro["improdutiva"],
            vibro["preco"], vibro["preco_improdutivo"], vibro["total"]) == (
        "A", 19545, "1", "1", "0", "521.2949", "218.8135", "521.2949")
    usinagem = a["linhas"][4]
    assert (usinagem["secao"], usinagem["tipo"], usinagem["codigo"], usinagem["preco"], usinagem["total"]) == (
        "D", "COMPOSICAO", 6416078, "210.71", "210.7100")
    assert a["totais"]["custo"] == "233.07"
    assert D(a["totais"]["execucao"]) + D(a["totais"]["fic"]) + D(a["totais"]["auxiliares"]) + D(
        a["totais"]["tempo_fixo"]) == D("233.0716")  # 12,9453 + 0,5163 + 210,7100 + 8,9000
    t = a["transporte"][0]
    assert (t["codigo"], t["quantidade"], t["ln"], t["rp"], t["pav"]) == (6416078, "1", 5914359, 5914374, 5914389)
    assert "Usinagem de concreto asfáltico" in t["descricao"]
    # material sem preço na tabela é avisado: a imprimação não inclui o asfalto diluído
    imprimacao = bases.sicro_aberta(banco, 4011351, "PI", "SD", "2026-07")
    assert [(s["codigo"], s["descricao"]) for s in imprimacao["sem_preco"]] == [
        (20104, "Asfalto diluído de petróleo - CM-30")]
    assert bases.itens_composicao(banco, 4011463, "PI", "SD", "2026-07", base="SICRO") == a["linhas"]


def test_explosao_em_insumos_inclui_horas_paradas_e_fic(banco):
    insumos = bases.explodir(banco, "SICRO", "PI", "SD", "2026-07", 4011351)  # imprimação: produção 1.125 m²/h
    assert insumos[39824] == 2 * D("1.09308") / 1125  # servente, com o FIC
    assert insumos[19509] == D(1) / 1125  # caminhão distribuidor, hora produtiva
    assert insumos[49509] == D("0.09308") / 1125  # e parado pela chuva
    assert insumos[20104] == D("0.0012")


def test_banco_antigo_ganha_a_uf_do_pacote_sem_perder_dados(tmp_path):
    con = sqlite3.connect(tmp_path / "antigo.sqlite")
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(f"""CREATE TABLE pacote ({bases._P}, base TEXT NOT NULL, mes TEXT NOT NULL, emissao TEXT,
        layout TEXT NOT NULL, arquivo TEXT, hash TEXT NOT NULL, UNIQUE (base, mes));
        CREATE TABLE referencia ({bases._P}, pacote_id TEXT NOT NULL REFERENCES pacote(id), uf TEXT NOT NULL,
        regime TEXT NOT NULL, conferidas INTEGER NOT NULL, UNIQUE (pacote_id, uf, regime));
        INSERT INTO pacote VALUES ('p1','a','a',NULL,'SINAPI','2026-11','e','l','arq','h');
        INSERT INTO referencia VALUES ('r1','a','a',NULL,'p1','PI','SD',10);""")
    con.commit()
    bases.criar_esquema(con)
    assert con.execute("SELECT base, mes, uf, hash FROM pacote").fetchall() == [("SINAPI", "2026-11", "", "h")]
    assert bases.listar_referencias(con)[0]["conferidas"] == 10
    assert con.execute("PRAGMA foreign_key_check").fetchall() == []
    assert con.execute("PRAGMA foreign_keys").fetchone()[0] == 1


@pytest.mark.skipif(not os.environ.get("HNOBRA_SICRO_PACOTE"), reason="pacote completo não informado")
def test_pacote_completo_real():
    """Roda com o pacote real do DNIT: HNOBRA_SICRO_PACOTE=caminho/pi-07-2026.7z pytest -k completo"""
    sd, cd = sicro.conferir(sicro.ler_pacote(Path(os.environ["HNOBRA_SICRO_PACOTE"])))
    assert sd.conferidas > 6000 and sd.divergentes == [] and sd.aprovada
    assert cd.calculado and cd.divergentes == []
