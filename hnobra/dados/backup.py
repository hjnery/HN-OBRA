"""Backup dos bancos na pasta escolhida pelo usuário (Google Drive) e restauração pelo próprio programa.

Cada cópia é um ZIP com `obras.sqlite`, `bases.sqlite` e a pasta `projetos/` (PDFs anexados), tirados pela API de backup do SQLite (seguro com o
programa aberto). Guardam-se as últimas 30 cópias. Antes de restaurar, o estado atual é copiado.
"""

import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from hnobra.dados.banco import BANCOS

MANTER = 30
PREFIXO = "hnobra-backup-"
MOTIVOS = {"diario": "cópia diária", "manual": "cópia manual", "antes-de-importar-base": "antes de importar base",
           "antes-de-emitir-revisao": "antes de emitir revisão", "antes-de-restaurar": "antes de restaurar",
           "antes-da-leitura-ia": "antes de aplicar a leitura com IA"}


PROJETOS = "projetos"   # PDFs de projeto anexados às obras


def _anexo_seguro(nome: str) -> bool:
    """Só arquivos dentro de projetos/, sem caminho absoluto nem “..”."""
    partes = nome.split("/")
    return (len(partes) > 1 and partes[0] == PROJETOS and not nome.endswith("/")
            and all(p not in ("", ".", "..") and ":" not in p and "\\" not in p for p in partes))


class ErroBackup(ValueError):
    pass


def conferir_pasta(destino) -> Path:
    """A pasta precisa existir e aceitar gravação (o programa não cria a pasta do Drive por conta própria)."""
    if not destino or not str(destino).strip():
        raise ErroBackup("escolha a pasta de backup em Configurações")
    pasta = Path(str(destino).strip()).expanduser()
    if not pasta.is_dir():
        raise ErroBackup(f"a pasta “{pasta}” não existe neste computador")
    try:
        teste = pasta / ".hnobra-teste"
        teste.write_text("ok", encoding="utf-8")
        teste.unlink()
    except OSError as erro:
        raise ErroBackup(f"não foi possível gravar na pasta “{pasta}” ({erro})") from erro
    return pasta


def _copiar(origem: Path, destino: Path) -> None:
    de, para = sqlite3.connect(origem), sqlite3.connect(destino)
    try:
        de.backup(para)
    finally:
        de.close()
        para.close()


def fazer(pasta_dados: Path, destino, motivo: str = "manual", momento: datetime | None = None) -> dict:
    """Tira uma cópia agora e apaga as mais antigas que passarem de 30."""
    if motivo not in MOTIVOS:
        raise ErroBackup(f"motivo de backup desconhecido: {motivo}")
    pasta = conferir_pasta(destino)
    momento = momento or datetime.now()
    arquivo = pasta / f"{PREFIXO}{momento:%Y%m%d-%H%M%S}-{motivo}.zip"
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(arquivo.with_suffix(".parcial"), "w", zipfile.ZIP_DEFLATED) as z:
            for nome in BANCOS:
                origem = Path(pasta_dados) / f"{nome}.sqlite"
                if origem.exists():
                    _copiar(origem, Path(tmp) / f"{nome}.sqlite")
                    z.write(Path(tmp) / f"{nome}.sqlite", f"{nome}.sqlite")
            projetos = Path(pasta_dados) / PROJETOS
            if projetos.is_dir():
                for anexo in sorted(projetos.rglob("*")):
                    if anexo.is_file():
                        z.write(anexo, anexo.relative_to(pasta_dados).as_posix())
    arquivo.with_suffix(".parcial").replace(arquivo)   # só aparece na lista quando está inteiro
    for velho in listar(pasta)[MANTER:]:
        (pasta / velho["arquivo"]).unlink(missing_ok=True)
    return _descrever(arquivo)


def _descrever(arquivo: Path) -> dict | None:
    resto = arquivo.stem[len(PREFIXO):]
    try:
        momento = datetime.strptime(resto[:15], "%Y%m%d-%H%M%S")
    except ValueError:
        return None
    motivo = resto[16:] or "manual"
    return {"arquivo": arquivo.name, "data": momento.isoformat(timespec="seconds"), "motivo": motivo,
            "motivo_nome": MOTIVOS.get(motivo, motivo), "tamanho": arquivo.stat().st_size}


def listar(destino) -> list[dict]:
    """Cópias da pasta, da mais nova para a mais antiga."""
    pasta = Path(str(destino or "")).expanduser()
    if not destino or not pasta.is_dir():
        return []
    copias = [d for d in (_descrever(a) for a in pasta.glob(f"{PREFIXO}*.zip")) if d]
    return sorted(copias, key=lambda d: d["arquivo"], reverse=True)


def diario(pasta_dados: Path, destino, momento: datetime | None = None) -> dict | None:
    """Faz a cópia do dia se ainda não houver uma de hoje; devolve a cópia feita ou None."""
    momento = momento or datetime.now()
    hoje = momento.date().isoformat()
    if any(c["data"][:10] == hoje for c in listar(destino)):
        return None
    return fazer(pasta_dados, destino, "diario", momento)


def restaurar(pasta_dados: Path, destino, arquivo: str, momento: datetime | None = None) -> dict:
    """Troca os bancos do programa pelos da cópia. Antes, confere a cópia e guarda o estado atual."""
    pasta = conferir_pasta(destino)
    origem = pasta / Path(arquivo).name
    if not origem.name.startswith(PREFIXO) or not origem.is_file():
        raise ErroBackup(f"cópia “{arquivo}” não encontrada na pasta de backup")
    with tempfile.TemporaryDirectory() as tmp:
        try:
            with zipfile.ZipFile(origem) as z:
                if z.testzip() is not None or "obras.sqlite" not in z.namelist():
                    raise ErroBackup("a cópia está incompleta ou danificada; escolha outra")
                nomes = [n for n in BANCOS if f"{n}.sqlite" in z.namelist()]
                for nome in nomes:
                    z.extract(f"{nome}.sqlite", tmp)
                anexos = [n for n in z.namelist() if _anexo_seguro(n)]
                for nome in anexos:
                    z.extract(nome, tmp)
        except zipfile.BadZipFile:
            raise ErroBackup("a cópia está danificada (não é um ZIP válido); escolha outra") from None
        for nome in nomes:
            con = sqlite3.connect(Path(tmp) / f"{nome}.sqlite")
            try:
                if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ErroBackup(f"o banco “{nome}” da cópia está corrompido; escolha outra")
            except sqlite3.DatabaseError:
                raise ErroBackup(f"o banco “{nome}” da cópia está corrompido; escolha outra") from None
            finally:
                con.close()
        antes = fazer(pasta_dados, pasta, "antes-de-restaurar", momento)
        Path(pasta_dados).mkdir(parents=True, exist_ok=True)
        for nome in nomes:
            _copiar(Path(tmp) / f"{nome}.sqlite", Path(pasta_dados) / f"{nome}.sqlite")
        for nome in anexos:
            alvo = Path(pasta_dados) / nome
            alvo.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(Path(tmp) / nome, alvo)
    return {"restaurado": _descrever(origem), "bancos": nomes, "copia_anterior": antes}
