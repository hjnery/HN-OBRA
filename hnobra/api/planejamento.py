"""Rotas do planejamento. Toda edição devolve o cronograma já recalculado."""

from contextlib import contextmanager
from datetime import date
from pathlib import Path

from fastapi import APIRouter, FastAPI, File, Form, UploadFile
from fastapi.responses import Response

from hnobra.dados import acompanhamento, aprendizado, fotos, bases, curto_prazo, linha_balanco, modelos, msproject, obras, painel, planejamento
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

    @r.get("/calendario/cidade")
    def calendario_cidade(uf: str = "", municipio: str = ""):
        return planejamento.calendario_da_cidade(uf, municipio)

    # ------------------------------------------------------------ modelo de sequência a partir da obra

    @r.post("/obras/{obra_id}/modelo-sequencia")
    def salvar_modelo(obra_id: str, dados: dict):
        with bancos() as (con, _):
            return modelos.salvar(con, obra_id, dados)

    @r.get("/obras/{obra_id}/aprendizado")
    def aprendizado_sugestoes(obra_id: str, hoje: str | None = None):
        with bancos() as (con, _):
            return aprendizado.sugestoes(con, obra_id, date.fromisoformat(hoje) if hoje else None)

    @r.post("/obras/{obra_id}/aprendizado")
    def aprendizado_levar(obra_id: str, dados: dict, hoje: str | None = None):
        with bancos() as (con, con_bases):
            return aprendizado.levar_a_base(con, con_bases, obra_id, dados, date.fromisoformat(hoje) if hoje else None)

    @r.get("/obras/{obra_id}/linha-balanco")
    def linha_de_balanco(obra_id: str):
        with bancos() as (con, _):
            return linha_balanco.linha_balanco(con, obra_id)

    # ------------------------------------------------------------ MS Project (XML)

    @r.get("/obras/{obra_id}/msproject")
    def exportar_msproject(obra_id: str):
        with bancos() as (con, _):
            conteudo = msproject.exportar(con, obra_id)
        return Response(conteudo, media_type="application/xml",
                        headers={"Content-Disposition": 'attachment; filename="HN-OBRA_cronograma.xml"'})

    @r.post("/obras/{obra_id}/msproject")
    def importar_msproject(obra_id: str, arquivo: UploadFile = File(...), substituir: bool = Form(False)):
        conteudo = arquivo.file.read()
        with bancos() as (con, _):
            return msproject.importar(con, obra_id, conteudo, substituir)

    # ------------------------------------------------------------ painel: três sinais por obra

    @r.get("/obras/{obra_id}/painel")
    def painel_da_obra(obra_id: str, hoje: str | None = None):
        with bancos() as (con, con_bases):
            return painel.painel(con, con_bases, obra_id, planejamento._data(hoje, "hoje") if hoje else None)

    @r.get("/painel")
    def painel_geral():
        with bancos() as (con, con_bases):
            return painel.todas(con, con_bases)

    # ------------------------------------------------------------ curto prazo: 6 semanas, plano da semana e PPC

    @r.get("/obras/{obra_id}/curto-prazo")
    def curto(obra_id: str, inicio: str | None = None, semanas: int = curto_prazo.SEMANAS_PADRAO):
        with bancos() as (con, con_bases):
            dia = planejamento._data(inicio, "início") if inicio else None
            return curto_prazo.lookahead(con, con_bases, obra_id, dia, semanas)

    @r.post("/obras/{obra_id}/restricoes")
    def criar_restricao(obra_id: str, dados: dict):
        with bancos() as (con, _):
            return curto_prazo.criar_restricao(con, obra_id, dados)

    @r.patch("/restricoes/{id}")
    def atualizar_restricao(id: str, dados: dict):
        with bancos() as (con, _):
            return curto_prazo.atualizar_restricao(con, id, dados)

    @r.delete("/restricoes/{id}")
    def excluir_restricao(id: str):
        with bancos() as (con, _):
            return {"obra_id": curto_prazo.excluir_restricao(con, id)}

    @r.get("/obras/{obra_id}/semana")
    def ver_semana(obra_id: str, semana: str):
        with bancos() as (con, _):
            return curto_prazo.semana(con, obra_id, semana)

    @r.post("/obras/{obra_id}/semana")
    def planejar_semana(obra_id: str, dados: dict):
        with bancos() as (con, _):
            return curto_prazo.adicionar_compromissos(con, obra_id, dados)

    @r.patch("/compromissos/{id}")
    def fechar_compromisso(id: str, dados: dict):
        with bancos() as (con, _):
            return curto_prazo.fechar_compromisso(con, id, dados)

    @r.delete("/compromissos/{id}")
    def excluir_compromisso(id: str):
        with bancos() as (con, _):
            return curto_prazo.excluir_compromisso(con, id)

    @r.get("/obras/{obra_id}/ppc")
    def ppc(obra_id: str):
        with bancos() as (con, _):
            return curto_prazo.historico(con, obra_id)

    @r.get("/obras/{obra_id}/semana/planilha")
    def planilha_semana(obra_id: str, semana: str):
        with bancos() as (con, _):
            conteudo = curto_prazo.planilha(con, obra_id, semana)
        nome = f"HN-OBRA_semana_{semana}.xlsx"
        return Response(conteudo, headers={"Content-Disposition": f'attachment; filename="{nome}"'},
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    @r.post("/obras/{obra_id}/semana/planilha")
    def importar_semana(obra_id: str, arquivo: UploadFile = File(...)):
        conteudo = arquivo.file.read()
        with bancos() as (con, _):
            return curto_prazo.importar_planilha(con, obra_id, conteudo)

    # ------------------------------------------------------------ acompanhamento da obra

    @r.get("/obras/{obra_id}/acompanhamento")
    def acompanhar(obra_id: str, corte: str | None = None, base: str | None = None):
        with bancos() as (con, _):
            dia = planejamento._data(corte, "data de corte") if corte else None
            return acompanhamento.situacao(con, obra_id, dia, base)

    @r.post("/obras/{obra_id}/avancos")
    def lancar_avanco(obra_id: str, dados: dict):
        with bancos() as (con, _):
            return acompanhamento.lancar_avanco(con, obra_id, dados)

    @r.delete("/avancos/{avanco_id}")
    def excluir_avanco(avanco_id: str):
        with bancos() as (con, _):
            return acompanhamento.excluir_avanco(con, avanco_id)

    @r.post("/obras/{obra_id}/gastos")
    def lancar_gasto(obra_id: str, dados: dict):
        with bancos() as (con, _):
            return acompanhamento.lancar_gasto(con, obra_id, dados)

    @r.delete("/gastos/{gasto_id}")
    def excluir_gasto(gasto_id: str):
        with bancos() as (con, _):
            return acompanhamento.excluir_gasto(con, gasto_id)

    @r.post("/obras/{obra_id}/reprogramar")
    def reprogramar(obra_id: str, dados: dict):
        with bancos() as (con, _):
            return acompanhamento.reprogramar(con, obra_id, dados)

    @r.get("/obras/{obra_id}/planejamento")
    def plano(obra_id: str, base: str | None = None):
        with bancos() as (con, _):
            return planejamento.plano(con, obra_id, base)

    @r.post("/obras/{obra_id}/planejamento/gerar")
    def gerar(obra_id: str, dados: dict):
        with bancos() as (con, con_bases):
            return planejamento.gerar(con, con_bases, obra_id, dados)

    @r.put("/obras/{obra_id}/planejamento/estado")
    def restaurar(obra_id: str, estado: dict):
        with bancos() as (con, _):
            return planejamento.restaurar(con, obra_id, estado)

    @r.put("/obras/{obra_id}/planejamento/calendario")
    def calendario(obra_id: str, dados: dict):
        with bancos() as (con, _):
            return planejamento.salvar_calendario(con, obra_id, dados)

    @r.post("/obras/{obra_id}/planejamento/feriados")
    def criar_feriado(obra_id: str, dados: dict):
        with bancos() as (con, _):
            return planejamento.criar_feriado(con, obra_id, dados)

    @r.delete("/feriados/{feriado_id}")
    def excluir_feriado(feriado_id: str):
        with bancos() as (con, _):
            return planejamento.excluir_feriado(con, feriado_id)

    @r.post("/obras/{obra_id}/planejamento/tarefas")
    def criar_tarefa(obra_id: str, dados: dict):
        with bancos() as (con, _):
            return planejamento.criar_tarefa(con, obra_id, dados)

    @r.patch("/tarefas/{tarefa_id}")
    def atualizar_tarefa(tarefa_id: str, dados: dict):
        with bancos() as (con, _):
            return planejamento.atualizar_tarefa(con, tarefa_id, dados)

    @r.delete("/tarefas/{tarefa_id}")
    def excluir_tarefa(tarefa_id: str):
        with bancos() as (con, _):
            return planejamento.excluir_tarefa(con, tarefa_id)

    @r.post("/obras/{obra_id}/planejamento/dependencias")
    def criar_dependencia(obra_id: str, dados: dict):
        with bancos() as (con, _):
            return planejamento.criar_dependencia(con, obra_id, dados)

    @r.patch("/dependencias/{dep_id}")
    def atualizar_dependencia(dep_id: str, dados: dict):
        with bancos() as (con, _):
            return planejamento.atualizar_dependencia(con, dep_id, dados)

    @r.delete("/dependencias/{dep_id}")
    def excluir_dependencia(dep_id: str):
        with bancos() as (con, _):
            return planejamento.excluir_dependencia(con, dep_id)

    @r.post("/obras/{obra_id}/planejamento/linhas-base")
    def salvar_base(obra_id: str, dados: dict):
        with bancos() as (con, _):
            return planejamento.salvar_base(con, obra_id, dados)

    @r.delete("/linhas-base/{base_id}")
    def excluir_base(base_id: str):
        with bancos() as (con, _):
            return planejamento.excluir_base(con, base_id)

    @r.get("/obras/{obra_id}/fisico-financeiro")
    def fisico_financeiro(obra_id: str, periodo: str = "mensal"):
        with bancos() as (con, _):
            return planejamento.fisico_financeiro(con, obra_id, periodo)

    @r.get("/obras/{obra_id}/planejamento/analise")
    def analise(obra_id: str):
        with bancos() as (con, con_bases):
            return planejamento.analise(con, con_bases, obra_id)

    @r.post("/obras/{obra_id}/planejamento/nivelar")
    def nivelar(obra_id: str, dados: dict):
        with bancos() as (con, con_bases):
            return planejamento.nivelar(con, con_bases, obra_id, dados)

    @r.get("/obras/{obra_id}/equipe")
    def equipe(obra_id: str, periodo: str = "mensal"):
        with bancos() as (con, con_bases):
            return planejamento.equipe(con, con_bases, obra_id, periodo)

    def _relatorio(con, obra_id: str, periodo: str):
        obra = obras.obter_obra(con, obra_id)
        venda = next(o["id"] for o in obra["orcamentos"] if o["tipo"] == "venda")
        return (obras.montar(con, venda), obra, planejamento.plano(con, obra_id),
                planejamento.fisico_financeiro(con, obra_id, periodo))

    @r.get("/obras/{obra_id}/excel/cronograma")
    def excel_cronograma(obra_id: str, periodo: str = "mensal"):
        with bancos() as (con, _):
            conteudo = excel.cronograma(*_relatorio(con, obra_id, periodo))
        return Response(conteudo, media_type=_XLSX,
                        headers={"Content-Disposition": 'attachment; filename="HN-OBRA_cronograma.xlsx"'})

    @r.get("/obras/{obra_id}/pdf/cronograma")
    def pdf_cronograma(obra_id: str, periodo: str = "mensal"):
        with bancos() as (con, _):
            conteudo = pdf.cronograma(*_relatorio(con, obra_id, periodo))
        return Response(conteudo, media_type="application/pdf",
                        headers={"Content-Disposition": 'attachment; filename="HN-OBRA_cronograma.pdf"'})

    @r.get("/obras/{obra_id}/pdf/andamento")
    def pdf_andamento(obra_id: str, corte: str | None = None, observacoes: str = ""):
        with bancos() as (con, _):
            dia = planejamento._data(corte, "data de corte") if corte else None
            sit = acompanhamento.situacao(con, obra_id, dia)
            orcamento, obra, _, _ = _relatorio(con, obra_id, "mensal")
            # próximos 30 dias pelo cronograma refeito a partir da medição, como o término previsto
            plano = planejamento.plano(con, obra_id, corte=dia or date.fromisoformat(sit["corte"]))
            lista = fotos.do_periodo(con, pasta_dados, obra_id, dia or date.fromisoformat(sit["corte"]))
            conteudo = pdf.andamento(orcamento, obra, sit, plano, observacoes, lista)
        return Response(conteudo, media_type="application/pdf",
                        headers={"Content-Disposition": 'attachment; filename="HN-OBRA_andamento.pdf"'})

    app.include_router(r)
