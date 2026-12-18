"""Backup: cópia pela API do SQLite, últimas 30, restauração em outro computador."""

import sqlite3
import zipfile
from datetime import datetime, timedelta

import pytest

from hnobra.dados import backup
from hnobra.dados.banco import abrir


def _obra(pasta, nome):
    con = abrir(pasta, "obras")
    con.execute("CREATE TABLE IF NOT EXISTS t (nome TEXT)")
    con.execute("INSERT INTO t VALUES (?)", (nome,))
    con.commit()
    return con


def _nomes(pasta):
    con = sqlite3.connect(pasta / "obras.sqlite")
    try:
        return [l[0] for l in con.execute("SELECT nome FROM t")]
    finally:
        con.close()


def test_copia_com_o_banco_aberto_e_restauracao_em_outro_computador(tmp_path):
    pc1, pc2, drive = tmp_path / "pc1", tmp_path / "pc2", tmp_path / "drive"
    drive.mkdir()
    aberta = _obra(pc1, "Casa térrea")           # conexão continua aberta, como no programa em uso
    abrir(pc1, "bases").close()
    copia = backup.fazer(pc1, drive, "manual", datetime(2026, 12, 17, 9, 0, 0))
    assert copia["arquivo"] == "hnobra-backup-20261217-090000-manual.zip" and copia["motivo_nome"] == "cópia manual"
    with zipfile.ZipFile(drive / copia["arquivo"]) as z:
        assert sorted(z.namelist()) == ["bases.sqlite", "obras.sqlite"]
    aberta.close()

    # outro computador, sem nada: restaura a cópia do Drive
    r = backup.restaurar(pc2, drive, copia["arquivo"], datetime(2026, 12, 18, 8, 0, 0))
    assert r["bancos"] == ["bases", "obras"] and _nomes(pc2) == ["Casa térrea"]


def test_restaurar_guarda_o_estado_atual_antes(tmp_path):
    pc, drive = tmp_path / "pc", tmp_path / "drive"
    drive.mkdir()
    _obra(pc, "antiga").close()
    velha = backup.fazer(pc, drive, "manual", datetime(2026, 12, 1, 9, 0, 0))
    _obra(pc, "nova").close()
    r = backup.restaurar(pc, drive, velha["arquivo"], datetime(2026, 12, 2, 9, 0, 0))
    assert _nomes(pc) == ["antiga"]
    assert r["copia_anterior"]["motivo"] == "antes-de-restaurar"
    backup.restaurar(pc, drive, r["copia_anterior"]["arquivo"], datetime(2026, 12, 2, 9, 5, 0))
    assert _nomes(pc) == ["antiga", "nova"]


def test_guarda_as_ultimas_30_e_uma_copia_diaria_por_dia(tmp_path):
    pc, drive = tmp_path / "pc", tmp_path / "drive"
    drive.mkdir()
    _obra(pc, "x").close()
    inicio = datetime(2026, 11, 1, 8, 0, 0)
    for dia in range(33):
        assert backup.diario(pc, drive, inicio + timedelta(days=dia)) is not None
    assert backup.diario(pc, drive, inicio + timedelta(days=32, hours=3)) is None      # já tem a de hoje
    copias = backup.listar(drive)
    assert len(copias) == 30 and copias[0]["data"].startswith("2026-12-03") and copias[-1]["data"].startswith("2026-11-04")
    assert not list(drive.glob("*.parcial"))


def test_erros_claros(tmp_path):
    pc, drive = tmp_path / "pc", tmp_path / "drive"
    _obra(pc, "x").close()
    with pytest.raises(backup.ErroBackup, match="escolha a pasta"):
        backup.fazer(pc, "", "manual")
    with pytest.raises(backup.ErroBackup, match="não existe"):
        backup.fazer(pc, drive, "manual")
    drive.mkdir()
    with pytest.raises(backup.ErroBackup, match="não encontrada"):
        backup.restaurar(pc, drive, "hnobra-backup-20260101-000000-manual.zip")
    (drive / "hnobra-backup-20260101-000000-manual.zip").write_bytes(b"isto nao e um zip")
    with pytest.raises(backup.ErroBackup, match="danificada"):
        backup.restaurar(pc, drive, "hnobra-backup-20260101-000000-manual.zip")
    with zipfile.ZipFile(drive / "hnobra-backup-20260102-000000-manual.zip", "w") as z:
        z.writestr("obras.sqlite", "lixo")
    with pytest.raises(backup.ErroBackup, match="corrompido"):
        backup.restaurar(pc, drive, "hnobra-backup-20260102-000000-manual.zip")
    assert _nomes(pc) == ["x"]      # nada foi trocado
    assert backup.listar(tmp_path / "nao-existe") == []


def test_copia_leva_os_projetos_anexados_e_restaura_em_outro_computador(tmp_path):
    pc1, pc2, drive = tmp_path / "pc1", tmp_path / "pc2", tmp_path / "drive"
    drive.mkdir()
    _obra(pc1, "Canil").close()
    (pc1 / "projetos" / "obra1").mkdir(parents=True)
    (pc1 / "projetos" / "obra1" / "a1.pdf").write_bytes(b"%PDF-1.4 planta")
    copia = backup.fazer(pc1, drive, "manual", datetime(2026, 12, 18, 9, 0, 0))
    with zipfile.ZipFile(drive / copia["arquivo"]) as z:
        assert "projetos/obra1/a1.pdf" in z.namelist()
    backup.restaurar(pc2, drive, copia["arquivo"], datetime(2026, 12, 18, 10, 0, 0))
    assert (pc2 / "projetos" / "obra1" / "a1.pdf").read_bytes() == b"%PDF-1.4 planta"


def test_restaurar_ignora_caminho_fora_da_pasta_de_dados(tmp_path):
    pc1, pc2, drive = tmp_path / "pc1", tmp_path / "pc2", tmp_path / "drive"
    drive.mkdir()
    _obra(pc1, "Canil").close()
    copia = backup.fazer(pc1, drive, "manual", datetime(2026, 12, 18, 9, 0, 0))
    with zipfile.ZipFile(drive / copia["arquivo"], "a") as z:
        z.writestr("projetos/../../fora.pdf", b"x")
    backup.restaurar(pc2, drive, copia["arquivo"], datetime(2026, 12, 18, 10, 0, 0))
    assert not (tmp_path / "fora.pdf").exists()
