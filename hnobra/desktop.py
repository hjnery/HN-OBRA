"""Abre o HN OBRA como programa desktop: servidor local numa porta livre + janela pywebview."""

import socket
import threading
import time
import urllib.request

from pathlib import Path

import uvicorn

from hnobra import config
from hnobra.api.app import criar_app

ENDERECO = "endereco.txt"   # o Claude do app lê este arquivo para achar o programa aberto (pedidos ao Claude)


def gravar_endereco(pasta: Path, url: str) -> None:
    Path(pasta).mkdir(parents=True, exist_ok=True)
    (Path(pasta) / ENDERECO).write_text(url, encoding="utf-8")


def apagar_endereco(pasta: Path) -> None:
    (Path(pasta) / ENDERECO).unlink(missing_ok=True)


def porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _esperar(url: str, segundos: float = 10) -> None:
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        try:
            urllib.request.urlopen(url, timeout=0.5)
            return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("o serviço local não respondeu")


def main() -> None:
    import webview  # dependência opcional: pip install -e ".[desktop]"

    porta = porta_livre()
    servidor = uvicorn.Server(uvicorn.Config(criar_app(), host="127.0.0.1", port=porta, log_level="warning"))
    threading.Thread(target=servidor.run, daemon=True).start()
    url = f"http://127.0.0.1:{porta}"
    _esperar(url + "/api/saude")
    gravar_endereco(config.pasta_dados(), url)
    webview.settings["ALLOW_DOWNLOADS"] = True  # relatórios em Excel são baixados pela janela
    webview.create_window("HN OBRA · HN Engenharia", url, width=1440, height=900, min_size=(1100, 700))
    try:
        webview.start()
    finally:
        apagar_endereco(config.pasta_dados())
        servidor.should_exit = True


if __name__ == "__main__":
    main()
