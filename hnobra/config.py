"""Pastas do programa no computador do usuário."""

import os
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parent.parent


def pasta_dados() -> Path:
    """%LOCALAPPDATA%\\HN OBRA no Windows; ~/.local/share/hn-obra nos demais sistemas."""
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / "HN OBRA"
    return Path.home() / ".local" / "share" / "hn-obra"


def pasta_interface() -> Path:
    return RAIZ_REPO / "interface" / "dist"
