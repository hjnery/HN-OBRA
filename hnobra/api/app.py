"""Serviço local do HN OBRA (só 127.0.0.1). Serve a API e a interface construída."""

import json
import shutil
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from hnobra import config
from hnobra.api import obras as rotas_obras
from hnobra.dados import bases
from hnobra.dados.banco import BANCOS, abrir
from hnobra.importadores import download
from hnobra.importadores.sinapi import UFS, LayoutDesconhecido, ler_pacote

_SEM_INTERFACE = """<!doctype html><meta charset="utf-8"><title>HN OBRA</title>
<p>Interface ainda não construída. Rode <code>npm --prefix interface run build</code> e abra de novo.</p>"""


class PedidoUF(BaseModel):
    mes: str
    uf: str


class PedidoBaixar(BaseModel):
    mes: str


def criar_app(pasta_dados: Path | None = None, pasta_interface: Path | None = None) -> FastAPI:
    pasta_dados = Path(pasta_dados or config.pasta_dados())
    pasta_interface = Path(pasta_interface or config.pasta_interface())
    pasta_pacotes = pasta_dados / "pacotes"
    app = FastAPI(title="HN OBRA", docs_url="/api/docs", openapi_url="/api/openapi.json")

    estado = {}
    for nome in BANCOS:
        abrir(pasta_dados, nome).close()
        estado[nome] = True

    def banco_bases():
        con = abrir(pasta_dados, "bases")
        bases.criar_esquema(con)
        return con

    def _importar(caminho: Path, ufs: tuple[str, ...]):
        try:
            pacote = ler_pacote(caminho, ufs)
        except LayoutDesconhecido as erro:
            raise HTTPException(422, f"Layout do arquivo não reconhecido: {erro}") from erro
        con = banco_bases()
        try:
            r = bases.gravar_sinapi(con, pacote, caminho)
        except bases.ImportacaoRecusada as erro:
            raise HTTPException(409, str(erro)) from erro
        finally:
            con.close()
        return {
            "base": r.base, "mes": r.mes, "ufs": r.ufs,
            "conferencias": [{"uf": c.uf, "regime": c.regime, "conferidas": c.conferidas,
                              "sem_dados": c.sem_dados, "divergentes": len(c.divergentes)} for c in r.conferencias],
        }

    @app.get("/api/dicas")
    def dicas(tela: str = "geral"):
        """Dicas do assistente: as do programa + as que o assistente enviar (dicas.json na pasta de dados)."""
        todas = []
        for arquivo in (Path(__file__).resolve().parent.parent / "dicas.json", pasta_dados / "dicas.json"):
            if arquivo.exists():
                todas += json.loads(arquivo.read_text(encoding="utf-8")).get("dicas", [])
        return [d for d in todas if d.get("tela") in (tela, "geral")]

    @app.get("/api/saude")
    def saude():
        return {"programa": "HN OBRA", "versao": "0.1.0", "bancos": estado}

    @app.get("/api/bases/referencias")
    def referencias():
        con = banco_bases()
        try:
            return bases.listar_referencias(con)
        finally:
            con.close()

    @app.post("/api/bases/importar")
    def importar(arquivo: UploadFile = File(...), ufs: str = Form("PI")):
        lista = tuple(u.strip().upper() for u in ufs.split(",") if u.strip())
        if not lista or any(u not in UFS for u in lista):
            raise HTTPException(400, "UF inválida")
        pasta_pacotes.mkdir(parents=True, exist_ok=True)
        destino = pasta_pacotes / Path(arquivo.filename or "pacote.zip").name
        with open(destino, "wb") as f:
            shutil.copyfileobj(arquivo.file, f)
        return _importar(destino, lista)

    @app.post("/api/bases/importar-uf")
    def importar_uf(pedido: PedidoUF):
        """Outro estado sob demanda: reaproveita o pacote do mês já baixado."""
        uf = pedido.uf.upper()
        if uf not in UFS:
            raise HTTPException(400, "UF inválida")
        candidatos = sorted(pasta_pacotes.glob(f"*{pedido.mes}*.zip")) if pasta_pacotes.exists() else []
        if not candidatos:
            raise HTTPException(404, f"pacote de {pedido.mes} não está no computador; importe o ZIP primeiro")
        return _importar(candidatos[-1], (uf,))

    @app.get("/api/bases/verificar")
    def verificar():
        con = banco_bases()
        try:
            refs = bases.listar_referencias(con)
        finally:
            con.close()
        ultimo = refs[0]["mes"] if refs else None
        return [v.__dict__ for v in download.verificar_novos_meses(ultimo)]

    @app.post("/api/bases/baixar")
    def baixar(pedido: PedidoBaixar):
        """Só baixa e importa quando o usuário pede (botão na tela). UF acompanhadas: as do último mês."""
        con = banco_bases()
        try:
            refs = bases.listar_referencias(con)
        finally:
            con.close()
        ufs = tuple(sorted({r["uf"] for r in refs if r["mes"] == refs[0]["mes"]})) if refs else ("PI",)
        url = download.url_do_mes(pedido.mes)
        destino = pasta_pacotes / Path(url).name
        try:
            download.baixar(url, destino)
        except OSError as erro:
            raise HTTPException(502, f"não foi possível baixar ({erro}); baixe o ZIP no site da Caixa e importe") from erro
        return _importar(destino, ufs)

    @app.get("/api/bases/busca")
    def busca(q: str, tipo: str = "composicao", uf: str = "PI", regime: str = "SD", mes: str | None = None):
        con = banco_bases()
        try:
            return bases.buscar(con, q, tipo, uf.upper(), regime.upper(), mes)
        finally:
            con.close()

    @app.get("/api/bases/composicao/{codigo}")
    def composicao(codigo: int, uf: str, regime: str, mes: str):
        con = banco_bases()
        try:
            return bases.itens_composicao(con, codigo, uf.upper(), regime.upper(), mes)
        finally:
            con.close()

    rotas_obras.registrar(app, pasta_dados)

    if (pasta_interface / "index.html").exists():
        app.mount("/", StaticFiles(directory=pasta_interface, html=True), name="interface")
    else:

        @app.get("/", response_class=HTMLResponse)
        def sem_interface():
            return _SEM_INTERFACE

    return app
