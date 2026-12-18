# Gera o HN OBRA para Windows:  pyinstaller instalador/hnobra.spec --noconfirm
# (rode antes: npm --prefix interface run build)
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

# pypdfium2 traz a biblioteca do PDFium (DLL) e os dados de versão; anthropic carrega módulos por nome
extras = [collect_all(p) for p in ("pypdfium2", "pypdfium2_raw", "anthropic")]

raiz = Path(SPECPATH).parent
entrada = str(raiz / "instalador" / "iniciar.py")

a = Analysis(
    [entrada],
    pathex=[str(raiz)],
    datas=[
        (str(raiz / "interface" / "dist"), "interface/dist"),
        (str(raiz / "hnobra" / "dicas.json"), "hnobra"),
        (str(raiz / "hnobra" / "relatorios" / "recursos"), "hnobra/relatorios/recursos"),
        *[d for e in extras for d in e[0]],
    ],
    binaries=[b for e in extras for b in e[1]],
    hiddenimports=["uvicorn.logging", "uvicorn.loops.auto", "uvicorn.protocols.http.auto",
                   "uvicorn.protocols.websockets.auto", "uvicorn.lifespan.on",
                   *[h for e in extras for h in e[2]]],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="HN OBRA", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="HN OBRA")
