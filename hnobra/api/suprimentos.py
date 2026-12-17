"""Rotas do plano de suprimentos. Toda edição devolve o plano já recalculado."""

from contextlib import contextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.responses import Response

from hnobra.dados import bases, obras, suprimentos
from hnobra.dados.banco import abrir
from hnobra.relatorios import excel, pdf

_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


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

    @r.get("/obras/{obra_id}/suprimentos")
    def plano(obra_id: str):
        with bancos() as (con, con_bases):
            return suprimentos.plano(con, con_bases, obra_id)

    @r.post("/obras/{obra_id}/suprimentos/pedidos")
    def registrar_pedido(obra_id: str, dados: dict):
        with bancos() as (con, con_bases):
            suprimentos.registrar_pedido(con, obra_id, dados)
            return suprimentos.plano(con, con_bases, obra_id)

    @r.delete("/pedidos/{pedido_id}")
    def excluir_pedido(pedido_id: str):
        with bancos() as (con, con_bases):
            return suprimentos.plano(con, con_bases, suprimentos.excluir_pedido(con, pedido_id))

    @r.put("/obras/{obra_id}/suprimentos/insumo")
    def ajustar_insumo(obra_id: str, dados: dict):
        with bancos() as (con, con_bases):
            suprimentos.ajustar_insumo(con, obra_id, dados)
            return suprimentos.plano(con, con_bases, obra_id)

    @r.post("/obras/{obra_id}/suprimentos/contratacoes")
    def criar_contratacao(obra_id: str, dados: dict):
        with bancos() as (con, con_bases):
            suprimentos.criar_contratacao(con, obra_id, dados)
            return suprimentos.plano(con, con_bases, obra_id)

    @r.patch("/contratacoes/{id}")
    def atualizar_contratacao(id: str, dados: dict):
        with bancos() as (con, con_bases):
            return suprimentos.plano(con, con_bases, suprimentos.atualizar_contratacao(con, id, dados))

    @r.delete("/contratacoes/{id}")
    def excluir_contratacao(id: str):
        with bancos() as (con, con_bases):
            return suprimentos.plano(con, con_bases, suprimentos.excluir_contratacao(con, id))

    @r.get("/suprimentos/familias")
    def familias():
        with bancos() as (con, _):
            return suprimentos.familias(con)

    @r.put("/suprimentos/familias/{familia}")
    def salvar_familia(familia: str, dados: dict):
        with bancos() as (con, _):
            return suprimentos.salvar_familia(con, familia, dados)

    def _relatorio(con, con_bases, obra_id: str):
        obra = obras.obter_obra(con, obra_id)
        meta = next((o for o in obra["orcamentos"] if o["tipo"] == "meta"), None)
        if meta is None:
            raise obras.Invalido("o plano de suprimentos nasce do orçamento meta: crie o orçamento meta")
        return obras.montar(con, meta["id"]), obra, suprimentos.plano(con, con_bases, obra_id)

    @r.get("/obras/{obra_id}/excel/suprimentos")
    def excel_suprimentos(obra_id: str):
        with bancos() as (con, con_bases):
            conteudo = excel.suprimentos(*_relatorio(con, con_bases, obra_id))
        return Response(conteudo, media_type=_XLSX,
                        headers={"Content-Disposition": 'attachment; filename="HN-OBRA_suprimentos.xlsx"'})

    @r.get("/obras/{obra_id}/pdf/suprimentos")
    def pdf_suprimentos(obra_id: str):
        with bancos() as (con, con_bases):
            conteudo = pdf.suprimentos(*_relatorio(con, con_bases, obra_id))
        return Response(conteudo, media_type="application/pdf",
                        headers={"Content-Disposition": 'attachment; filename="HN-OBRA_suprimentos.pdf"'})

    app.include_router(r)
