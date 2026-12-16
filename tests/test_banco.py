import pytest

from hnobra.dados.banco import COLUNAS_PADRAO, abrir


def test_cria_bancos_em_modo_wal(tmp_path):
    for nome in ("bases", "obras"):
        con = abrir(tmp_path, nome)
        assert con.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert (tmp_path / f"{nome}.sqlite").exists()
        con.close()


def test_tabela_de_versao_tem_colunas_padrao(tmp_path):
    con = abrir(tmp_path, "obras")
    colunas = {linha[1] for linha in con.execute("PRAGMA table_info(versao_esquema)")}
    assert set(COLUNAS_PADRAO) <= colunas
    con.close()


def test_abrir_duas_vezes_nao_duplica_versao(tmp_path):
    abrir(tmp_path, "obras").close()
    con = abrir(tmp_path, "obras")
    assert con.execute("SELECT COUNT(*) FROM versao_esquema").fetchone()[0] == 1
    con.close()


def test_nome_de_banco_invalido(tmp_path):
    with pytest.raises(ValueError):
        abrir(tmp_path, "qualquer")
