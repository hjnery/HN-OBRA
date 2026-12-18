"""Ditado do Windows: o botão de microfone da tela abre a digitação por voz (Windows + H) no campo que está em foco.

A janela do programa (WebView2) não reconhece voz sozinha; o ditado do próprio Windows transcreve e pontua em
português. A tela põe o foco no campo e pede à API local para apertar Windows + H.
"""

import sys
import time

VK_LWIN, VK_H, SOLTAR = 0x5B, 0x48, 0x0002


class SemDitado(RuntimeError):
    """Fora do Windows não há ditado do sistema (HTTP 409)."""


def _teclas_windows() -> None:
    import ctypes

    teclado = ctypes.windll.user32.keybd_event
    teclado(VK_LWIN, 0, 0, 0)
    teclado(VK_H, 0, 0, 0)
    teclado(VK_H, 0, SOLTAR, 0)
    teclado(VK_LWIN, 0, SOLTAR, 0)


def abrir(enviar=None, plataforma: str | None = None, espera: float = 0.15) -> dict:
    """Aperta Windows + H. `espera` dá tempo de o campo receber o foco antes do atalho."""
    if (plataforma or sys.platform) != "win32":
        raise SemDitado("o ditado por voz usa o Windows (Windows + H); neste computador, digite o texto")
    time.sleep(espera)
    (enviar or _teclas_windows)()
    return {"aberto": True}
