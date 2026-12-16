"""Serviço local do HN OBRA (só 127.0.0.1). Serve a API e a interface construída."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from hnobra import config
from hnobra.dados.banco import BANCOS, abrir

_SEM_INTERFACE = """<!doctype html><meta charset="utf-8"><title>HN OBRA</title>
<p>Interface ainda não construída. Rode <code>npm --prefix interface run build</code> e abra de novo.</p>"""


def criar_app(pasta_dados: Path | None = None, pasta_interface: Path | None = None) -> FastAPI:
    pasta_dados = Path(pasta_dados or config.pasta_dados())
    pasta_interface = Path(pasta_interface or config.pasta_interface())
    app = FastAPI(title="HN OBRA", docs_url="/api/docs", openapi_url="/api/openapi.json")

    estado = {}
    for nome in BANCOS:
        con = abrir(pasta_dados, nome)
        con.close()
        estado[nome] = True

    @app.get("/api/saude")
    def saude():
        return {"programa": "HN OBRA", "versao": "0.0.1", "bancos": estado}

    if (pasta_interface / "index.html").exists():
        app.mount("/", StaticFiles(directory=pasta_interface, html=True), name="interface")
    else:

        @app.get("/", response_class=HTMLResponse)
        def sem_interface():
            return _SEM_INTERFACE

    return app
