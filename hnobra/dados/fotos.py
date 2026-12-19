"""Fotos da obra: guardadas como anexo tipo "foto", com a data em que foram tiradas e a legenda, reduzidas para no
máximo 1600 px (o relatório não precisa de mais e o backup fica leve). O relatório de andamento leva as do período.
"""
import io
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from hnobra.dados import contexto, obras
from hnobra.dados.obras import Invalido, _atualizar, _inserir, _linhas

LADO_MAXIMO = 1600
TAMANHO_MAXIMO = 40 * 1024 * 1024


def _publica(a: dict) -> dict:
    return {k: a[k] for k in ("id", "obra_id", "nome", "tamanho", "criado_em")} | {
        "data": a["data_foto"], "legenda": a["legenda"] or ""}


def _reduzir(conteudo: bytes) -> bytes:
    try:
        img = Image.open(io.BytesIO(conteudo))
        img = ImageOps.exif_transpose(img)  # foto de celular em pé continua em pé
        img = img.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError):
        raise Invalido("o arquivo não é uma foto (use JPG ou PNG)") from None
    img.thumbnail((LADO_MAXIMO, LADO_MAXIMO))
    saida = io.BytesIO()
    img.save(saida, "JPEG", quality=82, optimize=True)
    return saida.getvalue()


def anexar(con: sqlite3.Connection, pasta_dados: Path, obra_id: str, nome: str, conteudo: bytes,
           dia: str | None = None, legenda: str = "") -> dict:
    obras.obter_obra(con, obra_id)
    if not conteudo or len(conteudo) > TAMANHO_MAXIMO:
        raise Invalido("foto vazia ou maior que 40 MB")
    jpeg = _reduzir(conteudo)
    data_foto = (date.fromisoformat(dia) if dia else date.today()).isoformat()
    pasta = Path(pasta_dados) / contexto.PASTA_PROJETOS / obra_id
    pasta.mkdir(parents=True, exist_ok=True)
    with con:
        anexo_id = _inserir(con, "anexo", obra_id=obra_id, nome=Path(nome or "foto.jpg").name, arquivo="",
                            tamanho=len(jpeg), paginas=0, tipo="foto", data_foto=data_foto,
                            legenda=str(legenda or "").strip() or None)
        relativo = f"{contexto.PASTA_PROJETOS}/{obra_id}/{anexo_id}.jpg"
        (Path(pasta_dados) / relativo).write_bytes(jpeg)
        _atualizar(con, "anexo", anexo_id, arquivo=relativo)
    return _publica(contexto._anexo(con, anexo_id))


def listar(con: sqlite3.Connection, obra_id: str, de: date | None = None, ate: date | None = None) -> list[dict]:
    obras.obter_obra(con, obra_id)
    linhas = _linhas(con, "SELECT * FROM anexo WHERE obra_id=? AND tipo='foto' AND excluido_em IS NULL "
                          "ORDER BY data_foto, criado_em", obra_id)
    return [_publica(a) for a in linhas
            if (not de or a["data_foto"] >= de.isoformat()) and (not ate or a["data_foto"] <= ate.isoformat())]


def atualizar(con: sqlite3.Connection, foto_id: str, dados: dict) -> dict:
    a = contexto._anexo(con, foto_id)
    if a["tipo"] != "foto":
        raise Invalido("esse anexo não é uma foto")
    campos = {}
    if "legenda" in dados:
        campos["legenda"] = str(dados["legenda"] or "").strip() or None
    if "data" in dados:
        try:
            campos["data_foto"] = date.fromisoformat(str(dados["data"])).isoformat()
        except ValueError:
            raise Invalido("data da foto inválida") from None
    with con:
        _atualizar(con, "anexo", foto_id, **campos)
    return _publica(contexto._anexo(con, foto_id))


def do_periodo(con: sqlite3.Connection, pasta_dados: Path, obra_id: str, corte: date, dias: int = 31) -> list[tuple[dict, Path]]:
    """Fotos tiradas nos `dias` até o corte, com o caminho do arquivo, para o relatório."""
    saida = []
    for f in listar(con, obra_id, corte - timedelta(days=dias - 1), corte):
        _, caminho = contexto.caminho(con, pasta_dados, f["id"])
        saida.append((f, caminho))
    return saida
