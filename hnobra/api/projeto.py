"""Rotas do contexto da obra, dos projetos anexados e da leitura com IA."""

from contextlib import contextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from hnobra.api import sistema
from hnobra.dados import bases, contexto, obras, troca
from hnobra.dados.banco import abrir
from hnobra.ia import chave, leitura, pedidos


class PedidoChave(BaseModel):
    chave: str


class Progresso(BaseModel):
    progresso: str = ""


class PedidoPrevia(BaseModel):
    orcamento: str = "venda"
    escolhas: dict = {}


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

    # ---- leitura com IA
    @r.get("/ia/chave")
    def situacao_chave():
        return chave.situacao(pasta_dados) | {"modelo": leitura.MODELO}

    @r.put("/ia/chave")
    def gravar_chave(pedido: PedidoChave):
        try:
            chave.gravar(pasta_dados, pedido.chave)
        except ValueError as erro:
            raise HTTPException(422, str(erro)) from None
        return chave.situacao(pasta_dados)

    @r.delete("/ia/chave")
    def apagar_chave():
        chave.apagar(pasta_dados)
        return chave.situacao(pasta_dados)

    @r.post("/ia/chave/testar")
    def testar_chave():
        """Consulta o modelo na API (não gasta tokens)."""
        try:
            chave.criar_cliente(pasta_dados).models.retrieve(leitura.MODELO)
        except Exception as erro:  # noqa: BLE001 - qualquer falha vira mensagem para o usuário
            return {"ok": False, "mensagem": leitura._mensagem_de_erro(erro)}
        return {"ok": True, "mensagem": f"chave aceita; modelo {leitura.MODELO} disponível"}

    @r.post("/obras/{obra_id}/ia/{etapa}")
    def iniciar_leitura(obra_id: str, etapa: str):
        return leitura.iniciar(pasta_dados, obra_id, etapa)

    @r.get("/obras/{obra_id}/leituras")
    def leituras(obra_id: str):
        with bancos() as (con, _):
            return leitura.listar(con, obra_id)

    @r.get("/leituras/{leitura_id}")
    def obter_leitura(leitura_id: str):
        with bancos() as (con, _):
            return leitura.obter(con, leitura_id)

    @r.post("/leituras/{leitura_id}/cancelar")
    def cancelar_leitura(leitura_id: str):
        with bancos() as (con, _):
            return leitura.cancelar(con, leitura_id)

    # ---- pedir ao Claude do app (sem API)
    @r.post("/obras/{obra_id}/claude/{etapa}")
    def pedir_ao_claude(obra_id: str, etapa: str):
        with bancos() as (con, _):
            return pedidos.pedir(con, obra_id, etapa)

    @r.get("/claude/pedidos")
    def fila_do_claude():
        with bancos() as (con, con_bases):
            return pedidos.fila(con, pasta_dados, con_bases)

    @r.post("/claude/pedidos/{pedido_id}/assumir")
    def assumir_pedido(pedido_id: str, pedido: Progresso):
        with bancos() as (con, _):
            try:
                return pedidos.assumir(con, pedido_id, pedido.progresso)
            except pedidos.Encerrado as erro:
                raise HTTPException(409, str(erro)) from None

    @r.post("/claude/pedidos/{pedido_id}/resultado")
    def resultado_do_claude(pedido_id: str, dados: dict):
        with bancos() as (con, con_bases):
            try:
                return pedidos.receber(con, pedido_id, dados, con_bases)
            except pedidos.Encerrado as erro:
                raise HTTPException(409, str(erro)) from None

    def _proposta(con, leitura_id: str) -> tuple[dict, dict]:
        l = leitura.obter(con, leitura_id)
        if l["etapa"] != "orcar" or l["situacao"] != "concluida" or not l["resultado"]:
            raise HTTPException(409, "esta leitura não tem proposta de itens pronta")
        return l, l["resultado"]["pacote"]

    @r.post("/leituras/{leitura_id}/previa")
    def previa_leitura(leitura_id: str, pedido: PedidoPrevia):
        with bancos() as (con, con_bases):
            l, pacote = _proposta(con, leitura_id)
            return troca.processar(con, con_bases, pacote, l["obra_id"], pedido.orcamento, pedido.escolhas, False)

    @r.post("/leituras/{leitura_id}/aplicar")
    def aplicar_leitura(leitura_id: str, pedido: PedidoPrevia):
        with bancos() as (con, _):
            _proposta(con, leitura_id)
        sistema.copia_de_seguranca(pasta_dados, "antes-da-leitura-ia")
        with bancos() as (con, con_bases):
            l, pacote = _proposta(con, leitura_id)
            return troca.processar(con, con_bases, pacote, l["obra_id"], pedido.orcamento, pedido.escolhas, True)

    app.include_router(r)
