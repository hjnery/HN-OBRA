"""Rotas de obras e orçamentos. Toda edição devolve o orçamento já recalculado."""

from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from hnobra.dados import bases, obras
from hnobra.dados.banco import abrir
from hnobra.nucleo.eap import ErroEAP
from hnobra.relatorios import excel

_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class Motivo(BaseModel):
    motivo: str = ""


class Movimento(BaseModel):
    pai_id: str | None = None
    posicao: int | None = None


class Reajuste(BaseModel):
    mes: str
    regime: str
    motivo: str = ""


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

    @app.exception_handler(obras.NaoEncontrado)
    def nao_encontrado(_: Request, erro: obras.NaoEncontrado):
        return JSONResponse({"detail": str(erro)}, status_code=404)

    @app.exception_handler(obras.Invalido)
    @app.exception_handler(ErroEAP)
    def invalido(_: Request, erro: ValueError):
        return JSONResponse({"detail": str(erro)}, status_code=422)

    r = APIRouter(prefix="/api")

    # ---- obras
    @r.get("/obras")
    def listar():
        with bancos() as (con, _):
            return obras.listar_obras(con)

    @r.post("/obras")
    def criar(dados: dict):
        with bancos() as (con, con_bases):
            return obras.obter_obra(con, obras.criar_obra(con, con_bases, dados))

    @r.get("/obras/{obra_id}")
    def obter(obra_id: str):
        with bancos() as (con, _):
            return obras.obter_obra(con, obra_id)

    @r.patch("/obras/{obra_id}")
    def atualizar(obra_id: str, dados: dict):
        with bancos() as (con, _):
            return obras.atualizar_obra(con, obra_id, dados)

    @r.delete("/obras/{obra_id}")
    def excluir(obra_id: str):
        with bancos() as (con, _):
            obras.excluir_obra(con, obra_id)
            return {"excluida": obra_id}

    @r.put("/obras/{obra_id}/locais")
    def locais(obra_id: str, lista: list[dict]):
        with bancos() as (con, _):
            return obras.salvar_locais(con, obra_id, lista)

    # ---- orçamento
    @r.get("/orcamentos/{orc_id}")
    def orcamento(orc_id: str):
        with bancos() as (con, _):
            return obras.montar(con, orc_id)

    @r.patch("/orcamentos/{orc_id}")
    def atualizar_orcamento(orc_id: str, dados: dict):
        with bancos() as (con, _):
            return obras.atualizar_orcamento(con, orc_id, dados)

    @r.post("/orcamentos/{orc_id}/nos")
    def inserir_no(orc_id: str, dados: dict):
        with bancos() as (con, con_bases):
            return obras.inserir_no(con, con_bases, orc_id, dados)

    @r.patch("/nos/{no_id}")
    def atualizar_no(no_id: str, dados: dict):
        with bancos() as (con, _):
            return obras.atualizar_no(con, no_id, dados)

    @r.post("/nos/{no_id}/mover")
    def mover_no(no_id: str, m: Movimento):
        with bancos() as (con, _):
            return obras.mover_no(con, no_id, m.pai_id, m.posicao)

    @r.post("/nos/{no_id}/duplicar")
    def duplicar_no(no_id: str):
        with bancos() as (con, _):
            return obras.duplicar_no(con, no_id)

    @r.post("/nos/{no_id}/restaurar")
    def restaurar_no(no_id: str):
        with bancos() as (con, _):
            return obras.restaurar_no(con, no_id)

    @r.delete("/nos/{no_id}")
    def excluir_no(no_id: str):
        with bancos() as (con, _):
            return obras.excluir_no(con, no_id)

    @r.get("/nos/{no_id}/analitico")
    def analitico_do_item(no_id: str):
        with bancos() as (con, con_bases):
            return obras.analitico_do_item(con, con_bases, no_id)

    # ---- BDI e regimes
    @r.get("/orcamentos/{orc_id}/bdi")
    def bdi(orc_id: str):
        with bancos() as (con, _):
            return obras.obter_bdi(con, orc_id)

    @r.put("/orcamentos/{orc_id}/bdi")
    def salvar_bdi(orc_id: str, dados: dict):
        with bancos() as (con, _):
            return obras.salvar_bdi(con, orc_id, dados)

    @r.get("/orcamentos/{orc_id}/regimes")
    def regimes(orc_id: str):
        with bancos() as (con, con_bases):
            return obras.comparar_regimes(con, con_bases, orc_id)

    # ---- revisões
    @r.get("/orcamentos/{orc_id}/revisoes")
    def revisoes(orc_id: str):
        with bancos() as (con, _):
            return obras.listar_revisoes(con, orc_id)

    @r.post("/orcamentos/{orc_id}/revisoes")
    def emitir(orc_id: str, m: Motivo):
        with bancos() as (con, _):
            return obras.emitir_revisao(con, orc_id, m.motivo)

    @r.get("/orcamentos/{orc_id}/revisoes/{numero}")
    def copia(orc_id: str, numero: int):
        with bancos() as (con, _):
            return obras.copia_da_revisao(con, orc_id, numero)

    @r.get("/orcamentos/{orc_id}/comparativo")
    def comparativo(orc_id: str, de: str, para: str = "atual"):
        with bancos() as (con, _):
            return obras.comparativo(con, orc_id, de, para)

    @r.get("/orcamentos/{orc_id}/historico")
    def historico(orc_id: str):
        with bancos() as (con, _):
            return obras.historico(con, orc_id)

    @r.post("/orcamentos/{orc_id}/reajustar")
    def reajustar(orc_id: str, p: Reajuste):
        with bancos() as (con, con_bases):
            return obras.reajustar(con, con_bases, orc_id, p.mes, p.regime.upper(), p.motivo)

    # ---- curva ABC e relatórios
    @r.get("/orcamentos/{orc_id}/abc")
    def curva_abc(orc_id: str, tipo: str = "servicos", limite_a: str = "80", limite_b: str = "95"):
        with bancos() as (con, con_bases):
            return obras.curva_abc(con, con_bases, orc_id, tipo, obras._decimal(limite_a, "limite A"),
                                   obras._decimal(limite_b, "limite B"))

    @r.get("/orcamentos/{orc_id}/excel/{qual}")
    def baixar_excel(orc_id: str, qual: str):
        with bancos() as (con, con_bases):
            orc = obras.montar(con, orc_id)
            obra = obras.obter_obra(con, orc["obra_id"])
            if qual == "sintetico":
                conteudo = excel.sintetico(orc, obra)
            elif qual == "analitico":
                conteudo = excel.analitico(orc, obra, obras.analiticos(con_bases, orc))
            else:
                raise obras.NaoEncontrado("relatório desconhecido")
        nome = f"HN-OBRA_{qual}_{orc['revisao'] or 'sem-revisao'}.xlsx"
        return Response(conteudo, media_type=_XLSX, headers={"Content-Disposition": f'attachment; filename="{nome}"'})

    app.include_router(r)
