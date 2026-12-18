"""Rotas do contexto da obra, dos projetos anexados e da leitura com IA."""

from contextlib import contextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, File, UploadFile
from fastapi.responses import FileResponse

from hnobra.dados import bases, contexto, obras
from hnobra.dados.banco import abrir


def registrar(app: FastAPI, pasta_dados: Path) -> None:
    @contextmanager
    def bancos():
        con, con_bases = abrir(pasta_dados, "obras"), abrir(pasta_dados, "bases")
        try:
            obras.criar_esquema(con)
            bases.criar_esquema(con_bases)
            yield con, con_bases
        finally:
            con.close()
            con_bases.close()

    r = APIRouter(prefix="/api")

    # ---- contexto
    @r.get("/obras/{obra_id}/contexto")
    def obter_contexto(obra_id: str):
        with bancos() as (con, _):
            return contexto.obter(con, obra_id)

    @r.put("/obras/{obra_id}/contexto")
    def salvar_contexto(obra_id: str, dados: dict):
        with bancos() as (con, _):
            return contexto.salvar(con, obra_id, dados)

    # ---- projetos anexados
    @r.get("/obras/{obra_id}/anexos")
    def anexos(obra_id: str):
        with bancos() as (con, _):
            return contexto.listar_anexos(con, obra_id)

    @r.post("/obras/{obra_id}/anexos")
    def anexar(obra_id: str, arquivo: UploadFile = File(...)):
        conteudo = arquivo.file.read()
        with bancos() as (con, _):
            return contexto.anexar(con, pasta_dados, obra_id, arquivo.filename or "projeto.pdf", conteudo)

    @r.get("/anexos/{anexo_id}/arquivo")
    def baixar_anexo(anexo_id: str):
        with bancos() as (con, _):
            a, caminho = contexto.caminho(con, pasta_dados, anexo_id)
        return FileResponse(caminho, media_type="application/pdf", filename=a["nome"],
                            content_disposition_type="inline")

    @r.delete("/anexos/{anexo_id}")
    def excluir_anexo(anexo_id: str):
        with bancos() as (con, _):
            contexto.excluir_anexo(con, anexo_id)
            return {"excluido": anexo_id}

    app.include_router(r)
