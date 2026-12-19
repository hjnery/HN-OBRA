"""Rotas de obras e orçamentos. Toda edição devolve o orçamento já recalculado."""

from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from hnobra.api import sistema
from hnobra.dados import avisos, base_hn, bases, mercado, obras, precos, resumo
from hnobra.dados.banco import abrir
from hnobra.nucleo.eap import ErroEAP
from hnobra.relatorios import apresentacao, excel, pdf

_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class Trocas(BaseModel):
    trocas: list[dict]
    aplicar: bool = False
    motivo: str = ""


class Personalizacao(BaseModel):
    motivo: str = ""
    justificativa: str = ""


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

    # ---- orçamento meta e margem
    @r.post("/obras/{obra_id}/meta")
    def criar_meta(obra_id: str):
        with bancos() as (con, _):
            return obras.criar_meta(con, obra_id)

    @r.post("/obras/{obra_id}/parear")
    def parear(obra_id: str):
        with bancos() as (con, _):
            return {"ligados": obras.parear(con, obra_id)}

    @r.get("/obras/{obra_id}/margem")
    def margem(obra_id: str):
        with bancos() as (con, _):
            return obras.margem(con, obra_id)

    @r.post("/obras/{obra_id}/venda-pelo-meta")
    def venda_pelo_meta(obra_id: str, dados: dict):
        with bancos() as (con, _):
            return obras.venda_pelo_meta(con, obra_id, bool(dados.get("aplicar")), str(dados.get("motivo") or ""))

    # ---- resumo da obra e lucro desejado
    @r.get("/obras/{obra_id}/resumo")
    def resumo_da_obra(obra_id: str):
        with bancos() as (con, _):
            return resumo.resumo(con, obra_id)

    @r.post("/obras/{obra_id}/resumo/lucro")
    def lucro_desejado(obra_id: str, dados: dict):
        with bancos() as (con, _):
            return resumo.lucro_desejado(con, obra_id, dados)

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

    @r.get("/busca")
    def busca_geral(q: str = "", obra_id: str | None = None):
        with bancos() as (con, con_bases):
            return obras.busca_geral(con, con_bases, q, obra_id)

    @r.post("/orcamentos/{orc_id}/colar")
    def colar(orc_id: str, dados: dict):
        with bancos() as (con, con_bases):
            return obras.colar(con, con_bases, orc_id, dados.get("texto", ""), dados.get("pai_id"), bool(dados.get("aplicar")))

    @r.get("/obras/{obra_id}/quantidades")
    def quantidades(obra_id: str):
        with bancos() as (con, _):
            return obras.quantidades(con, obra_id)

    @r.post("/obras/{obra_id}/quantidades/igualar")
    def igualar_quantidades(obra_id: str):
        with bancos() as (con, _):
            return obras.igualar_quantidades(con, obra_id)

    @r.patch("/nos/{no_id}")
    def atualizar_no(no_id: str, dados: dict):
        with bancos() as (con, con_bases):
            if dados.get("origem"):  # trocar o serviço do item (outra composição, insumo ou composição HN)
                precos.trocar_servico(con, con_bases, no_id, dados["origem"])
            return obras.atualizar_no(con, no_id, {k: v for k, v in dados.items() if k != "origem"})

    @r.post("/nos/{no_id}/preco-hn")
    def preco_hn(no_id: str, dados: dict):
        with bancos() as (con, con_bases):
            return precos.definir_preco_hn(con, con_bases, no_id, dados)

    @r.post("/nos/{no_id}/personalizar")
    def personalizar(no_id: str, p: Personalizacao):
        with bancos() as (con, con_bases):
            return precos.personalizar(con, con_bases, no_id, p.motivo, p.justificativa)

    @r.post("/nos/{no_id}/empreitada")
    def empreitada(no_id: str, dados: dict):
        with bancos() as (con, con_bases):
            return precos.empreitada(con, con_bases, no_id, dados)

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
    @r.get("/nos/{no_id}/sicro")
    def sicro_do_item(no_id: str):
        with bancos() as (con, con_bases):
            return obras.sicro_do_item(con, con_bases, no_id)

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
        sistema.copia_de_seguranca(pasta_dados, "antes-de-emitir-revisao")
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
    def curva_abc(orc_id: str, tipo: str = "servicos", limite_a: str | None = None, limite_b: str | None = None):
        with bancos() as (con, con_bases):
            return obras.curva_abc(con, con_bases, orc_id, tipo,
                                   None if limite_a is None else obras._decimal(limite_a, "limite A"),
                                   None if limite_b is None else obras._decimal(limite_b, "limite B"))

    # ---- troca de preço em lote, mercado e conferência
    @r.get("/orcamentos/{orc_id}/trocas")
    def trocas(orc_id: str):
        with bancos() as (con, con_bases):
            return precos.listar_trocas(con, con_bases, orc_id)

    @r.post("/orcamentos/{orc_id}/trocas")
    def trocar(orc_id: str, t: Trocas):
        with bancos() as (con, con_bases):
            return precos.trocar(con, con_bases, orc_id, t.trocas, t.aplicar, t.motivo.strip())

    @r.get("/orcamentos/{orc_id}/mercado")
    def comparativo_mercado(orc_id: str, limite_ok: str | None = None, limite_atencao: str | None = None):
        with bancos() as (con, con_bases):
            return mercado.comparativo(con, con_bases, orc_id, None,
                                       None if limite_ok is None else obras._decimal(limite_ok, "limite verde"),
                                       None if limite_atencao is None else obras._decimal(limite_atencao, "limite amarelo"))

    @r.get("/orcamentos/{orc_id}/nao-incluso")
    def nao_incluso(orc_id: str):
        with bancos() as (con, con_bases):
            return precos.nao_incluso(con, con_bases, orc_id)

    @r.post("/orcamentos/{orc_id}/ligantes")
    def lancar_aquisicao(orc_id: str, dados: dict):
        with bancos() as (con, con_bases):
            return precos.lancar_aquisicao(con, con_bases, orc_id, dados)

    @r.get("/orcamentos/{orc_id}/conferencia")
    def conferencia(orc_id: str):
        with bancos() as (con, con_bases):
            resultado = precos.conferencia(con, con_bases, orc_id)
            avisos.marcar_conferencia(con, orc_id)
            return resultado

    # ---- composições próprias HN
    @r.get("/composicoes-hn")
    def composicoes_hn(termo: str = ""):
        with bancos() as (con, _):
            return precos.listar_composicoes_hn(con, termo)

    @r.post("/composicoes-hn")
    def criar_composicao_hn(dados: dict, orcamento: str | None = None):
        with bancos() as (con, con_bases):
            return precos.criar_composicao_hn(con, con_bases, dados, orcamento)

    @r.get("/composicoes-hn/{hn_id}")
    def composicao_hn(hn_id: str, orcamento: str | None = None):
        with bancos() as (con, con_bases):
            return precos.obter_composicao_hn(con, con_bases, hn_id, orcamento)

    @r.put("/composicoes-hn/{hn_id}")
    def atualizar_composicao_hn(hn_id: str, dados: dict, orcamento: str | None = None):
        with bancos() as (con, con_bases):
            return precos.atualizar_composicao_hn(con, con_bases, hn_id, dados, orcamento)

    @r.delete("/composicoes-hn/{hn_id}")
    def excluir_composicao_hn(hn_id: str):
        with bancos() as (con, _):
            precos.excluir_composicao_hn(con, hn_id)
            return {"excluida": hn_id}

    # ---- Base HN: preços que a HN paga, para todas as obras
    @r.get("/base-hn/precos")
    def base_hn_precos(termo: str = "", base: str | None = None, uf: str | None = None):
        with bancos() as (con, _):
            return base_hn.listar(con, termo, base.upper() if base else None, uf.upper() if uf else None)

    @r.post("/base-hn/precos")
    def base_hn_salvar(dados: dict):
        with bancos() as (con, con_bases):
            return base_hn.salvar(con, con_bases, dados)

    @r.post("/base-hn/precos/{id}/aprovar")
    def base_hn_aprovar(id: str):
        with bancos() as (con, _):
            return base_hn.aprovar(con, id)

    @r.delete("/base-hn/precos/{id}")
    def base_hn_excluir(id: str):
        with bancos() as (con, _):
            base_hn.excluir(con, id)
            return {"excluido": id}

    @r.post("/base-hn/mao-obra")
    def base_hn_mao_obra(dados: dict):
        with bancos() as (con, con_bases):
            return base_hn.mao_obra(con, con_bases, dados)

    @r.get("/base-hn/funcoes")
    def base_hn_funcoes(uf: str, termo: str = "", base: str = "SINAPI"):
        with bancos() as (con, con_bases):
            return base_hn.funcoes(con, con_bases, uf, termo, base.upper())

    @r.put("/base-hn/padroes")
    def base_hn_padroes(dados: dict):
        with bancos() as (con, _):
            return base_hn.salvar_padroes(con, dados)

    @r.post("/base-hn/de-mercado")
    def base_hn_de_mercado(dados: dict):
        with bancos() as (con, con_bases):
            return base_hn.de_mercado(con, con_bases, dados)

    @r.get("/base-hn/produtividades")
    def base_hn_produtividades(termo: str = "", base: str | None = None):
        with bancos() as (con, con_bases):
            return {"produtividades": base_hn.produtividades(con, con_bases, termo, base.upper() if base else None)}

    @r.post("/base-hn/produtividades")
    def base_hn_salvar_produtividade(dados: dict):
        with bancos() as (con, con_bases):
            return base_hn.salvar_produtividade(con, con_bases, dados)

    @r.post("/base-hn/produtividades/{id}/aprovar")
    def base_hn_aprovar_produtividade(id: str):
        with bancos() as (con, con_bases):
            return base_hn.aprovar_produtividade(con, con_bases, id)

    @r.delete("/base-hn/produtividades/{id}")
    def base_hn_excluir_produtividade(id: str):
        with bancos() as (con, _):
            base_hn.excluir_produtividade(con, id)
            return {"ok": True}

    @r.post("/orcamentos/{orc_id}/produtividade")
    def aplicar_produtividade(orc_id: str, dados: dict):
        with bancos() as (con, con_bases):
            return precos.aplicar_produtividade(con, con_bases, orc_id, bool(dados.get("aplicar")), dados.get("nos"))

    # ---- base própria de mercado
    @r.get("/mercado/precos")
    def precos_mercado(insumo: int | None = None, termo: str = "", base: str = "SINAPI"):
        with bancos() as (con, _):
            return mercado.listar_precos(con, insumo, termo, base=base.upper())

    @r.post("/mercado/precos")
    def registrar_preco(dados: dict):
        with bancos() as (con, _):
            return mercado.registrar_preco(con, dados)

    @r.delete("/mercado/precos/{id}")
    def excluir_preco(id: str):
        with bancos() as (con, _):
            mercado.excluir_preco(con, id)
            return {"excluido": id}

    @r.get("/mercado/fornecedores")
    def fornecedores():
        with bancos() as (con, _):
            return mercado.listar_fornecedores(con)

    @r.post("/mercado/fornecedores")
    def criar_fornecedor(dados: dict):
        with bancos() as (con, _):
            return mercado.salvar_fornecedor(con, dados)

    @r.put("/mercado/fornecedores/{id}")
    def atualizar_fornecedor(id: str, dados: dict):
        with bancos() as (con, _):
            return mercado.salvar_fornecedor(con, dados, id)

    @r.delete("/mercado/fornecedores/{id}")
    def excluir_fornecedor(id: str):
        with bancos() as (con, _):
            mercado.excluir_fornecedor(con, id)
            return {"excluido": id}

    @r.get("/mercado/cub")
    def cub():
        with bancos() as (con, _):
            return mercado.listar_cub(con)

    @r.post("/mercado/cub")
    def salvar_cub(dados: dict):
        with bancos() as (con, _):
            return mercado.salvar_cub(con, dados)

    @r.delete("/mercado/cub/{id}")
    def excluir_cub(id: str):
        with bancos() as (con, _):
            mercado.excluir_cub(con, id)
            return {"excluido": id}

    # ---- relatórios
    def _dados_relatorio(con, con_bases, orc_id: str, qual: str):
        """Orçamento, obra e o conteúdo do relatório pedido (o mesmo para Excel e PDF)."""
        orc = obras.montar(con, orc_id)
        obra = obras.obter_obra(con, orc["obra_id"])
        if qual == "margem":
            return orc, obra, obras.margem(con, orc["obra_id"])
        if qual == "mercado":
            return orc, obra, mercado.comparativo(con, con_bases, orc_id)
        if qual == "conferencia":
            return orc, obra, precos.conferencia(con, con_bases, orc_id)
        raise obras.NaoEncontrado("relatório desconhecido")

    def _nome(orc: dict, qual: str, extensao: str) -> dict:
        nome = f"HN-OBRA_{qual}_{orc['tipo']}_{orc['revisao'] or 'sem-revisao'}.{extensao}"
        return {"Content-Disposition": f'attachment; filename="{nome}"'}

    def _opcoes_exportar(detalhe: str | None, codigo: str | None, bdi: str | None) -> dict:
        dados = {k: v for k, v in (("detalhe", detalhe), ("codigo", codigo), ("bdi", bdi)) if v is not None}
        try:
            return apresentacao.opcoes(dados)
        except ValueError as erro:
            raise obras.Invalido(str(erro)) from erro

    @r.get("/orcamentos/{orc_id}/pdf/{qual}")
    def baixar_pdf(orc_id: str, qual: str, detalhe: str | None = None, codigo: str | None = None, bdi: str | None = None):
        op = _opcoes_exportar(detalhe, codigo, bdi)
        with bancos() as (con, con_bases):
            if qual == "sintetico":
                orc = obras.montar(con, orc_id)
                conteudo = pdf.sintetico(orc, obras.obter_obra(con, orc["obra_id"]), op)
            else:
                orc, obra, dados = _dados_relatorio(con, con_bases, orc_id, qual)
                conteudo = getattr(pdf, qual)(orc, obra, dados)
        return Response(conteudo, media_type="application/pdf", headers=_nome(orc, qual, "pdf"))

    @r.get("/orcamentos/{orc_id}/excel/{qual}")
    def baixar_excel(orc_id: str, qual: str, detalhe: str | None = None, codigo: str | None = None, bdi: str | None = None):
        op = _opcoes_exportar(detalhe, codigo, bdi)
        with bancos() as (con, con_bases):
            if qual in ("margem", "mercado", "conferencia"):
                orc, obra, dados = _dados_relatorio(con, con_bases, orc_id, qual)
                conteudo = getattr(excel, qual)(orc, obra, dados)
                return Response(conteudo, media_type=_XLSX, headers=_nome(orc, qual, "xlsx"))
            orc = obras.montar(con, orc_id)
            obra = obras.obter_obra(con, orc["obra_id"])
            if qual == "sintetico" and not apresentacao.padrao(op):
                conteudo = excel.para_cliente(orc, obra, op)
            elif qual == "sintetico":
                conteudo = excel.sintetico(orc, obra)
            elif qual == "analitico":
                conteudo = excel.analitico(orc, obra, obras.analiticos(con, con_bases, orc),
                                           obras.sicro_abertas(con, con_bases, orc))
            else:
                raise obras.NaoEncontrado("relatório desconhecido")
        nome = f"HN-OBRA_{qual}_{orc['revisao'] or 'sem-revisao'}.xlsx"
        return Response(conteudo, media_type=_XLSX, headers={"Content-Disposition": f'attachment; filename="{nome}"'})

    app.include_router(r)
