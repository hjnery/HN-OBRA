"""Pranchas em PDF → imagens e texto para a IA ler.

Cada página vai inteira (lado maior com 1568 px, o tamanho que o modelo lê sem reduzir) e, nas pranchas maiores que
A3, também em recortes ampliados (cerca de 108 dpi), para dar para ler cotas e textos pequenos. O texto que o PDF já
traz (quando foi exportado do CAD) vai junto. Há um limite de imagens e de tamanho por pedido: passando dele, os
recortes saem primeiro e as visões gerais ficam.
"""

import base64
import io
import math
from pathlib import Path

LADO = 1568
ESCALA_RECORTE = 1.5          # pontos → pixels nos recortes (≈108 dpi)
PRANCHA_GRANDE = 1200         # lado maior em pontos acima do A3 (1191 pt)
TEXTO_MAXIMO = 8000
QUALIDADE = 80


def _jpeg(imagem) -> str:
    saida = io.BytesIO()
    imagem.convert("RGB").save(saida, "JPEG", quality=QUALIDADE, optimize=True)
    return base64.b64encode(saida.getvalue()).decode("ascii")


def _imagem(dados: str) -> dict:
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": dados}}


def _recortes(pagina) -> list[tuple[int, int, str]]:
    figura = pagina.render(scale=ESCALA_RECORTE).to_pil()
    largura, altura = figura.size
    colunas, linhas = math.ceil(largura / LADO), math.ceil(altura / LADO)
    passo_x, passo_y = math.ceil(largura / colunas), math.ceil(altura / linhas)
    saida = []
    for lin in range(linhas):
        for col in range(colunas):
            caixa = (col * passo_x, lin * passo_y, min(largura, (col + 1) * passo_x), min(altura, (lin + 1) * passo_y))
            saida.append((lin + 1, col + 1, _jpeg(figura.crop(caixa))))
    return saida


def preparar(arquivos: list[tuple[str, Path]], limite_imagens: int = 90, limite_bytes: int = 22_000_000) -> dict:
    """`arquivos`: (nome, caminho). Devolve os blocos de conteúdo, a lista de páginas e um aviso se algo ficou de fora."""
    import pypdfium2 as pdfium

    paginas, gerais = [], []
    for nome, caminho in arquivos:
        doc = pdfium.PdfDocument(str(caminho))
        try:
            for i in range(len(doc)):
                pagina = doc[i]
                largura, altura = pagina.get_size()
                escala = min(LADO / max(largura, altura), 2.5)
                texto = pagina.get_textpage().get_text_bounded().strip()
                paginas.append({"arquivo": nome, "pagina": i + 1, "largura_mm": round(largura * 25.4 / 72),
                                "altura_mm": round(altura * 25.4 / 72), "recortes": 0,
                                "grande": max(largura, altura) > PRANCHA_GRANDE, "caminho": caminho, "indice": i})
                gerais.append((_jpeg(pagina.render(scale=escala).to_pil()), texto[:TEXTO_MAXIMO]))
        finally:
            doc.close()

    usadas = min(len(paginas), limite_imagens)
    tamanho = sum(len(g[0]) for g in gerais[:usadas])
    detalhes: dict[int, list] = {}
    sobrou_recorte = False
    for n, p in enumerate(paginas[:usadas]):
        if not p["grande"]:
            continue
        doc = pdfium.PdfDocument(str(p["caminho"]))
        try:
            recortes = _recortes(doc[p["indice"]])
        finally:
            doc.close()
        peso = sum(len(r[2]) for r in recortes)
        if usadas + sum(len(v) for v in detalhes.values()) + len(recortes) > limite_imagens or tamanho + peso > limite_bytes:
            sobrou_recorte = True
            continue
        detalhes[n] = recortes
        tamanho += peso
        p["recortes"] = len(recortes)

    blocos: list[dict] = []
    for n, p in enumerate(paginas):
        imagem, texto = gerais[n]
        cabecalho = (f"Arquivo “{p['arquivo']}”, página {p['pagina']} "
                     f"({p['largura_mm']} × {p['altura_mm']} mm).")
        cabecalho += f"\nTexto que o PDF traz nesta página:\n{texto}" if texto else "\n(O PDF não traz texto nesta página.)"
        blocos.append({"type": "text", "text": cabecalho})
        if n < usadas:
            blocos.append(_imagem(imagem))
        for lin, col, dados in detalhes.get(n, []):
            blocos.append({"type": "text", "text": f"Recorte ampliado da página {p['pagina']} de “{p['arquivo']}”: "
                                                   f"linha {lin}, coluna {col} (de cima para baixo, da esquerda para a direita)."})
            blocos.append(_imagem(dados))

    avisos = []
    if len(paginas) > usadas:
        avisos.append(f"{len(paginas) - usadas} página(s) foram só pelo texto, sem imagem (limite de {limite_imagens} imagens)")
    if sobrou_recorte:
        avisos.append("algumas pranchas grandes foram sem os recortes ampliados (limite de imagens por leitura)")
    publicas = [{k: v for k, v in p.items() if k not in ("caminho", "indice", "grande")} for p in paginas]
    return {"blocos": blocos, "paginas": publicas, "aviso": "; ".join(avisos)}


def exportar_png(pdf: Path, pasta: Path) -> list[dict]:
    """Para o Claude do app ler as pranchas: cada página em PNG (p01.png) e, nas maiores que A3, os recortes
    ampliados (p01-r1c2.png = linha 1, coluna 2). Uso: python -m hnobra.ia.paginas <arquivo.pdf> <pasta de saída>."""
    import pypdfium2 as pdfium

    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    saida = []
    doc = pdfium.PdfDocument(str(pdf))
    try:
        for i in range(len(doc)):
            pagina = doc[i]
            largura, altura = pagina.get_size()
            figura = pagina.render(scale=min(LADO / max(largura, altura), 2.5)).to_pil()
            nome = pasta / f"p{i + 1:02d}.png"
            figura.save(nome)
            saida.append({"arquivo": str(nome), "pagina": i + 1, "recorte": None,
                          "largura_mm": round(largura * 25.4 / 72), "altura_mm": round(altura * 25.4 / 72)})
            if max(largura, altura) > PRANCHA_GRANDE:
                grande = pagina.render(scale=ESCALA_RECORTE).to_pil()
                w, h = grande.size
                colunas, linhas = math.ceil(w / LADO), math.ceil(h / LADO)
                px, py = math.ceil(w / colunas), math.ceil(h / linhas)
                for lin in range(linhas):
                    for col in range(colunas):
                        nome = pasta / f"p{i + 1:02d}-r{lin + 1}c{col + 1}.png"
                        grande.crop((col * px, lin * py, min(w, (col + 1) * px), min(h, (lin + 1) * py))).save(nome)
                        saida.append({"arquivo": str(nome), "pagina": i + 1, "recorte": f"linha {lin + 1}, coluna {col + 1}"})
            texto = pagina.get_textpage().get_text_bounded().strip()
            if texto:
                (pasta / f"p{i + 1:02d}.txt").write_text(texto, encoding="utf-8")
    finally:
        doc.close()
    return saida


if __name__ == "__main__":
    import json
    import sys

    if len(sys.argv) != 3:
        sys.exit("uso: python -m hnobra.ia.paginas <arquivo.pdf> <pasta de saída>")
    print(json.dumps(exportar_png(Path(sys.argv[1]), Path(sys.argv[2])), ensure_ascii=False, indent=1))
