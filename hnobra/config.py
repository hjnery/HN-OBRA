"""Pastas do programa no computador do usuário."""

import json
import os
import sys
from pathlib import Path

# no programa instalado (PyInstaller) os arquivos ficam na pasta de extração, não ao lado do código-fonte
RAIZ_REPO = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def pasta_dados() -> Path:
    """%LOCALAPPDATA%\\HN OBRA no Windows; ~/.local/share/hn-obra nos demais sistemas."""
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / "HN OBRA"
    return Path.home() / ".local" / "share" / "hn-obra"


def pasta_interface() -> Path:
    return RAIZ_REPO / "interface" / "dist"


def ler_local(pasta: Path) -> dict:
    """Ajustes deste computador (pasta de backup): ficam fora do banco para não viajarem numa restauração."""
    arquivo = Path(pasta) / "computador.json"
    try:
        return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}
    except (OSError, ValueError):
        return {}


def gravar_local(pasta: Path, **valores) -> dict:
    atual = ler_local(pasta) | valores
    Path(pasta).mkdir(parents=True, exist_ok=True)
    (Path(pasta) / "computador.json").write_text(json.dumps(atual, ensure_ascii=False, indent=2), encoding="utf-8")
    return atual
