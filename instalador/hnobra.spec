# Gera o HN OBRA para Windows:  pyinstaller instalador/hnobra.spec --noconfirm
# (rode antes: npm --prefix interface run build)
from pathlib import Path

raiz = Path(SPECPATH).parent
entrada = str(raiz / "instalador" / "iniciar.py")

a = Analysis(
    [entrada],
    pathex=[str(raiz)],
    datas=[
        (str(raiz / "interface" / "dist"), "interface/dist"),
        (str(raiz / "hnobra" / "dicas.json"), "hnobra"),
        (str(raiz / "hnobra" / "relatorios" / "recursos"), "hnobra/relatorios/recursos"),
    ],
    hiddenimports=["uvicorn.logging", "uvicorn.loops.auto", "uvicorn.protocols.http.auto",
                   "uvicorn.protocols.websockets.auto", "uvicorn.lifespan.on"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="HN OBRA", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="HN OBRA")
