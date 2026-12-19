"""Rotas do programa: avisos, rotina diária (backup e resumo semanal), configurações e pacote de troca."""

import json
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from fastapi import APIRouter, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response

from hnobra import config, ditado
from hnobra.dados import avisos, backup, bases, configuracao, obras, planejamento, troca
from hnobra.dados.banco import abrir
from hnobra.relatorios import excel

_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ARQUIVO_RESUMO = "resumo-semanal.md"


def copia_de_seguranca(pasta_dados: Path, motivo: str) -> None:
    """Cópia extra antes de uma operação grande. Sem pasta de backup configurada (ou com ela fora do ar), a
    operação segue: o aviso de backup na tela inicial cobra a pasta."""
    destino = config.ler_local(pasta_dados).get("pasta_backup")
    if destino:
        try:
            backup.fazer(pasta_dados, destino, motivo)
        except (backup.ErroBackup, OSError):
            pass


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

    def pasta_backup() -> str | None:
        return config.ler_local(pasta_dados).get("pasta_backup") or None

    @app.exception_handler(backup.ErroBackup)
    def erro_backup(_: Request, erro: backup.ErroBackup):
        return JSONResponse({"detail": str(erro)}, status_code=422)

    r = APIRouter(prefix="/api")

    # ---- ditado do Windows no campo em foco
    @r.post("/ditado")
    def abrir_ditado():
        try:
            return ditado.abrir()
        except ditado.SemDitado as erro:
            raise HTTPException(409, str(erro)) from None

    # ---- avisos e rotina
    @r.get("/avisos")
    def listar_avisos(vistos: bool = False):
        with bancos() as (con, con_bases):
            return avisos.listar(con, con_bases, pasta_backup(), incluir_vistos=vistos)

    @r.post("/avisos/visto")
    def visto(dados: dict):
        with bancos() as (con, con_bases):
            avisos.marcar_visto(con, str(dados.get("chave") or ""), bool(dados.get("visto", True)))
            return avisos.listar(con, con_bases, pasta_backup())

    def gravar_resumo() -> str | None:
        destino = pasta_backup()
        if not destino:
            return None
        pasta = backup.conferir_pasta(destino)
        with bancos() as (con, con_bases):
            texto = avisos.resumo_semanal(con, con_bases, destino)
        (pasta / ARQUIVO_RESUMO).write_text(texto, encoding="utf-8")
        return str(pasta / ARQUIVO_RESUMO)

    @r.post("/rotina")
    def rotina():
        """Chamada quando o programa abre: cópia do dia (se ainda não houver) e resumo semanal atualizado."""
        destino = pasta_backup()
        if not destino:
            return {"backup": "sem_pasta", "resumo": None}
        try:
            feita = backup.diario(pasta_dados, destino)
            return {"backup": "feito" if feita else "em_dia", "copia": feita, "resumo": gravar_resumo()}
        except (backup.ErroBackup, OSError) as erro:
            return {"backup": "erro", "erro": str(erro), "resumo": None}

    @r.get("/resumo-semanal")
    def resumo():
        with bancos() as (con, con_bases):
            return Response(avisos.resumo_semanal(con, con_bases, pasta_backup()), media_type="text/markdown; charset=utf-8")

    # ---- backup
    @r.get("/backup")
    def situacao_backup():
        destino = pasta_backup()
        return {"pasta": destino, "pasta_ok": bool(destino) and Path(destino).expanduser().is_dir(),
                "copias": backup.listar(destino), "manter": backup.MANTER, "pasta_dados": str(pasta_dados)}

    @r.put("/backup/pasta")
    def definir_pasta(dados: dict):
        pasta = backup.conferir_pasta(dados.get("pasta"))
        config.gravar_local(pasta_dados, pasta_backup=str(pasta))
        return situacao_backup()

    @r.post("/backup")
    def fazer_backup():
        backup.fazer(pasta_dados, pasta_backup(), "manual")
        gravar_resumo()
        return situacao_backup()

    @r.post("/backup/restaurar")
    def restaurar(dados: dict):
        resultado = backup.restaurar(pasta_dados, pasta_backup(), str(dados.get("arquivo") or ""))
        return situacao_backup() | {"restauracao": resultado}

    # ---- configurações
    @r.get("/configuracoes/calendario")
    def calendario():
        with bancos() as (con, _):
            return planejamento.calendario_padrao(con)

    @r.put("/configuracoes/calendario")
    def salvar_calendario(dados: dict):
        with bancos() as (con, _):
            return planejamento.salvar_calendario_padrao(con, dados)

    def configurar(funcao, dados: dict):
        with bancos() as (con, _):
            try:
                return funcao(con, dados)
            except configuracao.ConfiguracaoInvalida as erro:
                raise HTTPException(422, str(erro)) from erro

    @r.get("/configuracoes/limites")
    def limites():
        with bancos() as (con, _):
            return configuracao.limites(con)

    @r.put("/configuracoes/limites")
    def salvar_limites(dados: dict):
        return configurar(configuracao.salvar_limites, dados)

    @r.get("/configuracoes/faixas-bdi")
    def faixas_bdi():
        with bancos() as (con, _):
            return configuracao.faixas_bdi_dict(con)

    @r.put("/configuracoes/faixas-bdi")
    def salvar_faixas_bdi(dados: dict):
        return configurar(configuracao.salvar_faixas_bdi, dados)

    @r.get("/modelos-sequencia")
    def modelos():
        with bancos() as (con, _):
            return troca.listar_modelos(con)

    @r.delete("/modelos-sequencia/{modelo_id}")
    def excluir_modelo(modelo_id: str):
        with bancos() as (con, _):
            troca.excluir_modelo(con, modelo_id)
            return troca.listar_modelos(con)

    # ---- pacote de troca com o assistente
    @r.post("/pacote")
    def pacote(arquivo: UploadFile = File(...), obra_id: str = Form(""), orcamento: str = Form("venda"),
               escolhas: str = Form("{}"), aplicar: bool = Form(False)):
        """Sem `aplicar`, devolve só a prévia. Arquivo inválido é recusado inteiro, com o motivo."""
        try:
            dados = json.loads(arquivo.file.read().decode("utf-8-sig"))
        except (UnicodeDecodeError, ValueError):
            raise HTTPException(422, "Pacote recusado, nada foi importado. O arquivo não é um JSON válido: gere de novo "
                                     "o pacote (.hnobra.json) com o assistente.") from None
        try:
            escolhidas = json.loads(escolhas or "{}")
        except ValueError:
            raise HTTPException(422, "escolhas inválidas") from None
        with bancos() as (con, con_bases):
            return troca.processar(con, con_bases, dados, obra_id or None, orcamento, escolhidas, aplicar)

    @r.get("/obras/{obra_id}/pacote/contexto")
    def contexto(obra_id: str, formato: str = "json"):
        with bancos() as (con, con_bases):
            pacote = troca.contexto(con, con_bases, obra_id)
        nome = f"contexto-{date.today().isoformat()}"
        if formato == "xlsx":
            return Response(excel.contexto(pacote), media_type=_XLSX,
                            headers={"Content-Disposition": f'attachment; filename="{nome}.xlsx"'})
        return Response(json.dumps(pacote, ensure_ascii=False, indent=2), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{nome}.hnobra.json"'})

    app.include_router(r)
