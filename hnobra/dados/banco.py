"""Abertura dos bancos SQLite do HN OBRA.

`bases.sqlite` guarda os preços oficiais; `obras.sqlite` guarda tudo que a HN cria.
Toda tabela tem as COLUNAS_PADRAO, para permitir a sincronização futura com a versão web.
"""

import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

BANCOS = ("bases", "obras")
VERSAO_ESQUEMA = 1
COLUNAS_PADRAO = ("id", "criado_em", "alterado_em", "excluido_em")

_SQL_PADRAO = (
    "id TEXT PRIMARY KEY, criado_em TEXT NOT NULL, alterado_em TEXT NOT NULL, excluido_em TEXT"
)


def agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def novo_id() -> str:
    return str(uuid.uuid4())


def abrir(pasta: Path, nome: str) -> sqlite3.Connection:
    if nome not in BANCOS:
        raise ValueError(f"banco desconhecido: {nome}")
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(pasta / f"{nome}.sqlite")
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    _migrar(con)
    return con


def _migrar(con: sqlite3.Connection) -> None:
    con.execute(f"CREATE TABLE IF NOT EXISTS versao_esquema ({_SQL_PADRAO}, versao INTEGER NOT NULL)")
    if con.execute("SELECT COUNT(*) FROM versao_esquema").fetchone()[0] == 0:
        momento = agora()
        con.execute(
            "INSERT INTO versao_esquema (id, criado_em, alterado_em, versao) VALUES (?, ?, ?, ?)",
            (novo_id(), momento, momento, VERSAO_ESQUEMA),
        )
    con.commit()
