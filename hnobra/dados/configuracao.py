"""Configurações gravadas no banco das obras (viajam com o backup): pares chave → valor em JSON."""

import json
import sqlite3

from hnobra.dados.banco import agora, novo_id


def ler(con: sqlite3.Connection, chave: str, padrao=None):
    linha = con.execute("SELECT valor FROM configuracao WHERE chave=? AND excluido_em IS NULL", (chave,)).fetchone()
    return json.loads(linha[0]) if linha else padrao


def gravar(con: sqlite3.Connection, chave: str, valor) -> None:
    momento, texto = agora(), json.dumps(valor, ensure_ascii=False)
    with con:
        if con.execute("UPDATE configuracao SET valor=?, alterado_em=?, excluido_em=NULL WHERE chave=?",
                       (texto, momento, chave)).rowcount == 0:
            con.execute("INSERT INTO configuracao (id, criado_em, alterado_em, chave, valor) VALUES (?,?,?,?,?)",
                        (novo_id(), momento, momento, chave, texto))
