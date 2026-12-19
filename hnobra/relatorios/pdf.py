"""Relatórios em PDF no padrão HN (tokens v3.3 do design system da HN Engenharia), com fpdf2.

Os seis sinais do padrão: faixa escura com grade de prancha e marca no canto inferior esquerdo; logo original em
branco na faixa; canto superior direito recortado com traço de sinal; linha de cota vermelha sob o título; rótulo
de seção em caixa alta aberto por losango; títulos em Archivo, texto em IBM Plex Sans, números em IBM Plex Mono
e estados sempre com cor + forma. Logo e fontes ficam em `recursos/` (o logo é o arquivo oficial, sem redesenho).
"""

import logging
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import MethodReturnValue

logging.getLogger("fpdf.svg").setLevel(logging.ERROR)  # o <title> do logo não é desenhado; o aviso não interessa
RECURSOS = Path(__file__).parent / "recursos"
RESPONSAVEL = "Responsável técnico: Henrique Nery · CREA RNP 0711938121"
REGIMES = {"SD": "não desonerado", "CD": "desonerado", "SE": "sem encargos sociais"}


def _rgb(cor: str) -> tuple[int, int, int]:
    return tuple(int(cor[i:i + 2], 16) for i in (1, 3, 5))


# tokens v3.3 (tema claro; a faixa é sempre escura)
INK, INK2, MUTED, LINE, LINE2, BG = (_rgb(c) for c in ("#0F1417", "#2C363B", "#5A656B", "#D5DBDA", "#B6C1C0", "#F3F5F4"))
DARK, ON_DARK, ON_DARK_M, GRADE = (_rgb(c) for c in ("#0A0F12", "#E8EEEF", "#93A3AA", "#12181B"))
PETROLEO, PETROLEO_SOFT, SINAL, COTA_ESCURO = (_rgb(c) for c in ("#0F6F6A", "#E0F1EE", "#5FD0C3", "#E5735F"))
OK, CAUT, CAUT_INK, CRIT = (_rgb(c) for c in ("#1A7F37", "#F2B705", "#3A2C00", "#D62B3A"))
ZEBRA = (249, 250, 250)
_ESTADOS = {"ok": (OK, "circulo"), "atencao": (CAUT, "triangulo"), "erro": (CRIT, "quadrado")}

MARGEM = 12.0
FAIXA = 40.0  # altura da faixa HN na primeira página


def dinheiro(valor) -> str:
    if valor in (None, ""):
        return "—"
    inteiro, _, cent = f"{Decimal(valor):,.2f}".partition(".")
    return f"{inteiro.replace(',', '.')},{cent}"


def numero(valor, casas: int | None = None) -> str:
    if valor in (None, ""):
        return "—"
    d = Decimal(valor)
    texto = f"{d:,.{casas}f}" if casas is not None else f"{d.normalize():,f}"
    inteiro, _, resto = texto.partition(".")
    return inteiro.replace(",", ".") + (f",{resto}" if resto else "")


def pct(valor) -> str:
    return "—" if valor in (None, "") else f"{numero(valor, 2)}%"


def _mes(mes: str) -> str:
    return f"{mes[5:]}/{mes[:4]}"


def _dia(iso: str | None) -> str:
    return "—" if not iso else f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


def _cod(orcamento: dict, codigo):
    """Código como a base publica (SICRO: "0307731", "M0191")."""
    from hnobra.nucleo import codigos

    return codigos.texto("SICRO", codigo) if orcamento["base"] == "SICRO" else codigo


class Coluna:
    def __init__(self, titulo: str, largura: float, alinhar: str = "L", fonte: str = "texto"):
        self.titulo, self.largura, self.alinhar, self.fonte = titulo, largura, alinhar, fonte


class Relatorio(FPDF):
    """Página no padrão HN: faixa de abertura, cabeçalho corrido, rodapé com responsável técnico e paginação."""

    def __init__(self, titulo: str, subtitulo: str, orcamento: dict, obra: dict, paisagem: bool = False):
        super().__init__(orientation="L" if paisagem else "P", unit="mm", format="A4")
        self.titulo, self.subtitulo, self.orcamento, self.obra = titulo, subtitulo, orcamento, obra
        for familia, estilo, arquivo in (("archivo", "", "Archivo-SemiBold"), ("archivo", "B", "Archivo-Bold"),
                                         ("texto", "", "IBMPlexSans-Regular"), ("texto", "B", "IBMPlexSans-SemiBold"),
                                         ("num", "", "IBMPlexMono-Regular"), ("num", "B", "IBMPlexMono-Medium")):
            self.add_font(familia, estilo, str(RECURSOS / f"{arquivo}.ttf"))
        self.set_margins(MARGEM, MARGEM, MARGEM)
        self.set_auto_page_break(False)
        self.set_title(f"{titulo} — {obra['nome']}")
        self.set_author("HN Engenharia")
        self.alias_nb_pages()
        self._colunas: list[Coluna] | None = None
        self.add_page()

    # ---- moldura da página
    @property
    def util(self) -> float:
        return self.w - 2 * MARGEM

    @property
    def fundo(self) -> float:
        return self.h - 16

    def header(self) -> None:
        if self.page_no() == 1:
            self._faixa()
            return
        self.set_xy(MARGEM, 8)
        self.set_font("num", "", 6.5)
        self.set_text_color(*MUTED)
        self.cell(self.util / 2, 4, f"HN ENGENHARIA · {self.titulo.upper()}")
        self.cell(self.util / 2, 4, self.obra["nome"], align="R")
        self.set_draw_color(*LINE2)
        self.set_line_width(0.2)
        self.line(MARGEM, 13, self.w - MARGEM, 13)
        self.set_y(16)

    def _faixa(self) -> None:
        w = self.w
        self.set_fill_color(*DARK)
        self.rect(0, 0, w, FAIXA, style="F")
        self.set_draw_color(*GRADE)  # grade de prancha
        self.set_line_width(0.1)
        x = 0.0
        while x < w:
            self.line(x, 0, x, FAIXA)
            x += 10
        for y in (10, 20, 30):
            self.line(0, y, w, y)
        self.set_draw_color(*SINAL)  # traço de sinal no topo e canto superior direito recortado
        self.set_line_width(0.7)
        self.line(0, 0.35, w - 5, 0.35)
        self.set_fill_color(255, 255, 255)
        self.polygon([(w - 5, 0), (w, 0), (w, 5)], style="F")
        self.set_fill_color(*SINAL)  # marca no canto inferior esquerdo
        self.rect(0, FAIXA - 0.8, 30, 0.8, style="F")
        self.image(str(RECURSOS / "logo-hn-completo-branco.svg"), x=MARGEM, y=6.5, w=32)  # logo oficial, negativo

        x = MARGEM + 42
        self.set_xy(x, 9)
        self.set_text_color(*ON_DARK)
        self.set_font("archivo", "B", 17)
        self.cell(w - x - MARGEM, 8, self.titulo)
        y = 19.5  # linha de cota sob o título
        self.set_draw_color(*COTA_ESCURO)
        self.set_line_width(0.25)
        self.line(x, y, x + 45, y)
        self.line(x, y - 1.2, x, y + 1.2)
        self.line(x + 45, y - 1.2, x + 45, y + 1.2)
        self.set_xy(x, 23)
        self.set_font("texto", "", 9.5)
        self.cell(w - x - MARGEM, 5, self.obra["nome"] + (f" · {self.obra['cliente']}" if self.obra.get("cliente") else ""))
        self.set_xy(x, 29)
        self.set_font("num", "", 7)
        self.set_text_color(*ON_DARK_M)
        self.cell(w - x - MARGEM, 4, self.subtitulo.upper())
        self.set_y(FAIXA + 6)

    def footer(self) -> None:
        o = self.orcamento
        self.set_draw_color(*LINE)
        self.set_line_width(0.2)
        self.line(MARGEM, self.h - 12, self.w - MARGEM, self.h - 12)
        self.set_xy(MARGEM, self.h - 10.5)
        self.set_font("texto", "", 6.5)
        self.set_text_color(*MUTED)
        revisao = o["revisao"] or "revisão não emitida"
        if o["revisao"] and o["pendente_revisao"]:
            revisao += " com alterações depois da emissão"
        self.cell(self.util - 20, 3.5, f"HN Engenharia · {RESPONSAVEL}")
        self.set_font("num", "", 6.5)
        self.cell(20, 3.5, f"{self.page_no()}/{{nb}}", align="R")
        self.set_xy(MARGEM, self.h - 7)
        self.set_font("texto", "", 6.5)
        self.cell(self.util, 3.5, f"Data-base {o['base']} {_mes(o['mes'])} · {o['uf']} · {REGIMES[o['regime']]} · {revisao} · "
                                  f"emitido em {date.today().strftime('%d/%m/%Y')}")

    def _garantir(self, altura: float) -> None:
        if self.get_y() + altura > self.fundo:
            self.add_page()
            if self._colunas:
                self._titulos()

    # ---- blocos
    def ficha(self) -> None:
        """Dados da obra e do orçamento, em duas colunas."""
        o, obra = self.orcamento, self.obra
        local = " · ".join(x for x in (obra.get("municipio"), obra.get("uf")) if x)
        campos = [("Obra", obra["nome"]), ("Cliente", obra.get("cliente") or "—"), ("Local", local or "—"),
                  ("Data-base", f"{o['base']} {_mes(o['mes'])} · {o['uf']} · {REGIMES[o['regime']]}"),
                  ("Orçamento", "meta (custo HN, sem BDI)" if o["tipo"] == "meta" else "de venda"),
                  ("Revisão", o["revisao"] or "não emitida")]
        meia = self.util / 2
        y0 = self.get_y()
        for n, (rotulo, valor) in enumerate(campos):
            self.set_xy(MARGEM + (n % 2) * meia, y0 + (n // 2) * 8.5)
            self.set_font("num", "", 6)
            self.set_text_color(*MUTED)
            self.cell(meia, 3, rotulo.upper(), new_x="LEFT", new_y="NEXT")
            self.set_font("texto", "", 8.5)
            self.set_text_color(*INK)
            self.cell(meia - 4, 4.5, self._cabe(valor, meia - 4))
        self.set_y(y0 + 3 * 8.5 + 2)

    def _cabe(self, texto: str, largura: float) -> str:
        if self.get_string_width(texto) <= largura:
            return texto
        while texto and self.get_string_width(texto + "…") > largura:
            texto = texto[:-1]
        return texto + "…"

    def secao(self, rotulo: str) -> None:
        self._colunas = None
        self._garantir(22)
        y = self.get_y() + 2
        self.set_fill_color(*PETROLEO)  # losango
        self.polygon([(MARGEM + 1.1, y + 0.6), (MARGEM + 2.2, y + 1.7), (MARGEM + 1.1, y + 2.8), (MARGEM, y + 1.7)], style="F")
        self.set_xy(MARGEM + 4, y)
        self.set_font("num", "B", 7)
        self.set_text_color(*PETROLEO)
        self.cell(self.util, 3.5, rotulo.upper())
        self.set_y(y + 6.5)

    def nota(self, texto: str) -> None:
        self.set_font("texto", "", 7.5)
        self.set_text_color(*MUTED)
        self.set_x(MARGEM)
        linhas = self.multi_cell(self.util, 3.8, texto, dry_run=True, output=MethodReturnValue.LINES)
        self._garantir(len(linhas) * 3.8 + 2)
        self.set_x(MARGEM)
        self.multi_cell(self.util, 3.8, texto)
        self.ln(2)

    def indicadores(self, itens: list[tuple[str, str, str | None]]) -> None:
        """Números de destaque: (rótulo, valor, estado ou None)."""
        self._garantir(20)
        largura = self.util / len(itens)
        y = self.get_y()
        for n, (rotulo, valor, estado) in enumerate(itens):
            x = MARGEM + n * largura
            self.set_draw_color(*LINE)
            self.set_line_width(0.2)
            self.rect(x, y, largura - 2, 15)
            self.set_draw_color(*PETROLEO)
            self.set_line_width(0.5)
            self.line(x, y, x + largura - 2, y)
            self.set_xy(x + 2.5, y + 2.5)
            self.set_font("num", "", 6)
            self.set_text_color(*MUTED)
            self.cell(largura - 7, 3, rotulo.upper())
            self.set_xy(x + 2.5, y + 7)
            self.set_font("num", "B", 11)
            self.set_text_color(*INK)
            if estado:
                self._forma(estado, x + 3.6, y + 10, 1.1)
                self.set_x(x + 6.5)
            self.cell(largura - 7, 6, valor)
        self.set_y(y + 19)

    def _forma(self, estado: str, cx: float, cy: float, r: float) -> None:
        cor, forma = _ESTADOS[estado]
        self.set_fill_color(*cor)
        if forma == "circulo":
            self.ellipse(cx - r, cy - r, 2 * r, 2 * r, style="F")
        elif forma == "triangulo":
            self.polygon([(cx, cy - r), (cx + r, cy + r), (cx - r, cy + r)], style="F")
        else:
            self.rect(cx - r, cy - r, 2 * r, 2 * r, style="F")

    # ---- tabela
    def tabela(self, colunas: list[Coluna], linhas: list[dict]) -> None:
        """`linhas`: {"celulas": [texto…], "estilo": None | "etapa" | "grupo" | "total", "estados": {coluna: estado}}."""
        soma = sum(c.largura for c in colunas)
        for c in colunas:
            c.mm = c.largura * self.util / soma
        self._colunas = colunas
        self._garantir(16)
        self._titulos()
        for n, l in enumerate(linhas):
            self._linha(l, n)
        self._colunas = None
        self.ln(4)

    def _titulos(self) -> None:
        self.set_font("num", "", 6)
        self.set_text_color(*MUTED)
        self.set_x(MARGEM)
        for c in self._colunas:
            self.cell(c.mm, 5, c.titulo.upper(), align=c.alinhar)
        y = self.get_y() + 5
        self.set_draw_color(*LINE2)
        self.set_line_width(0.25)
        self.line(MARGEM, y, self.w - MARGEM, y)
        self.set_y(y + 0.6)

    def _linha(self, l: dict, n: int) -> None:
        estilo, estados = l.get("estilo"), l.get("estados") or {}
        negrito = "B" if estilo else ""
        partes = []
        for c, texto in zip(self._colunas, l["celulas"]):
            self.set_font(c.fonte, negrito, 7 if c.fonte == "num" else 7.5)
            texto = "" if texto is None else str(texto)
            folga = 4.2 if self._colunas.index(c) in estados else 0
            partes.append(self.multi_cell(c.mm - 1.6 - folga, 3.6, texto, dry_run=True, output=MethodReturnValue.LINES) or [""])
        altura = max(len(p) for p in partes) * 3.6 + 1.8
        self._garantir(altura)
        y = self.get_y()
        if estilo == "etapa":
            self.set_fill_color(*PETROLEO_SOFT)
        elif estilo in ("grupo", "total"):
            self.set_fill_color(*BG)
        elif n % 2:
            self.set_fill_color(*ZEBRA)
        if estilo or n % 2:
            self.rect(MARGEM, y, self.util, altura, style="F")
        x = MARGEM
        for indice, (c, linhas) in enumerate(zip(self._colunas, partes)):
            self.set_font(c.fonte, negrito, 7 if c.fonte == "num" else 7.5)
            self.set_text_color(*(INK if estilo else INK2))
            dx = 0.0
            if indice in estados and estados[indice]:
                self._forma(estados[indice], x + 2.2, y + 0.9 + 1.8, 1.0)
                dx = 4.2
            for k, texto in enumerate(linhas):
                self.set_xy(x + 0.8 + dx, y + 0.9 + k * 3.6)
                self.cell(c.mm - 1.6 - dx, 3.6, texto, align=c.alinhar)
            x += c.mm
        self.set_draw_color(*(LINE2 if estilo == "total" else LINE))
        self.set_line_width(0.1)
        self.line(MARGEM, y + altura, self.w - MARGEM, y + altura)
        self.set_y(y + altura)

    def bytes(self) -> bytes:
        return bytes(self.output())


def _estilo(l: dict) -> str | None:
    return None if l["tipo"] == "item" else "etapa" if l.get("nivel", 1) == 1 else "grupo"


# ---------------------------------------------------------------- relatórios

def sintetico(orcamento: dict, obra: dict, opcoes: dict | None = None) -> bytes:
    """`opcoes`: o que mostrar (ver `apresentacao`): detalhe dos itens, código e custo direto/BDI."""
    from hnobra.relatorios import apresentacao

    op = apresentacao.opcoes(opcoes)
    meta = orcamento["tipo"] == "meta"
    t = orcamento["totais"]
    r = Relatorio("Orçamento meta" if meta else "Orçamento sintético" if op["detalhe"] == "completo" else "Orçamento",
                  "custo previsto pela HN · sem BDI" if meta else "preços com BDI" if op["bdi"] else "preços finais",
                  orcamento, obra)
    r.ficha()
    if meta:
        r.indicadores([("Custo meta", f"R$ {dinheiro(t['custo_total'])}", None),
                       ("Mão de obra", f"R$ {dinheiro(t['preco_total_mao_obra'])}", None),
                       ("Material e equipamento", f"R$ {dinheiro(t['preco_total_material'])}", None)])
    elif op["bdi"]:
        r.indicadores([("Custo direto", f"R$ {dinheiro(t['custo_total'])}", None), ("BDI", f"R$ {dinheiro(t['valor_bdi'])}", None),
                       ("Preço de venda", f"R$ {dinheiro(t['preco_total'])}", None)])
        bdi = orcamento["bdi"]
        r.nota(f"BDI geral {pct(bdi['geral']['bdi'])} e BDI diferenciado {pct(bdi['diferenciado']['bdi'])}, pela fórmula do "
               "Acórdão TCU 2622/2013. Preço unitário = custo unitário × (1 + BDI), em 2 casas; total = quantidade × preço unitário."
               + (f" Desconto linear de {pct(orcamento['desconto'])} aplicado a todos os preços unitários."
                  if Decimal(orcamento.get("desconto") or "0") else ""))
    else:
        r.indicadores([("Preço total", f"R$ {dinheiro(t['preco_total'])}", None)])
    r.secao("Planilha orçamentária")
    numericas = {"numero", "codigo", "quantidade", "unitario", "total"}
    direita = {"quantidade", "unitario", "total"}
    cols = apresentacao.colunas(orcamento, op)
    colunas = [Coluna(c["titulo"], c["largura"], "R" if c["chave"] in direita else "L",
                      "num" if c["chave"] in numericas else "texto") for c in cols]
    linhas = []
    for l in apresentacao.linhas(orcamento, op):
        estilo = "total" if l["tipo"] == "total" else None if l["tipo"] == "item" else "etapa" if l["nivel"] == 1 else "grupo"
        linhas.append({"celulas": [l[c["chave"]] for c in cols], "estilo": estilo})
    r.tabela(colunas, linhas)
    return r.bytes()


_SITUACAO_MARGEM = {"so_venda": " (só na venda)", "so_meta": " (só no meta)"}


def _estado_margem(valor: str | None) -> str | None:
    return None if valor is None else "erro" if Decimal(valor) < 0 else "ok"


def margem(orcamento: dict, obra: dict, dados: dict) -> bytes:
    r = Relatorio("Comparativo venda × meta", "margem por item e por etapa", orcamento, obra)
    r.ficha()
    r.indicadores([("Preço de venda", f"R$ {dinheiro(dados['venda'])}", None), ("Custo meta", f"R$ {dinheiro(dados['meta'])}", None),
                   ("Margem", f"R$ {dinheiro(dados['margem'])}", _estado_margem(dados["margem"])),
                   ("Margem sobre a venda", pct(dados["margem_pct"]), None)])
    r.nota("Margem = preço de venda − custo meta; o percentual é sobre o preço de venda. O orçamento de venda é o preço "
           "ao cliente (com BDI); o meta é o custo que a HN pretende gastar de fato.")
    r.secao("Margem por etapa e por item")
    colunas = [Coluna("Item", 9, fonte="num"), Coluna("Descrição", 70), Coluna("Venda", 20, "R", "num"),
               Coluna("Meta", 20, "R", "num"), Coluna("Margem", 22, "R", "num"), Coluna("%", 12, "R", "num")]
    linhas = [{"celulas": [l["numero"], l["descricao"] + _SITUACAO_MARGEM.get(l["situacao"], ""), dinheiro(l["venda"]),
                           dinheiro(l["meta"]), dinheiro(l["margem"]), pct(l["margem_pct"])],
               "estilo": _estilo(l), "estados": {4: "erro"} if Decimal(l["margem"]) < 0 else None} for l in dados["linhas"]]
    linhas.append({"celulas": ["", "Total", dinheiro(dados["venda"]), dinheiro(dados["meta"]), dinheiro(dados["margem"]),
                               pct(dados["margem_pct"])], "estilo": "total"})
    r.tabela(colunas, linhas)
    return r.bytes()


_ROTULO_ESTADO = {"ok": "dentro", "atencao": "atenção", "erro": "fora"}


def mercado(orcamento: dict, obra: dict, dados: dict) -> bytes:
    r = Relatorio("Comparativo oficial × mercado", "preço da base oficial e preço praticado", orcamento, obra, paisagem=True)
    r.ficha()
    t, cub = dados["totais"], dados["cub"]
    indicadores = [("Custo a preço oficial", f"R$ {dinheiro(t['oficial'])}", None),
                   ("Custo a preço de mercado", f"R$ {dinheiro(t['mercado'])}", None),
                   ("Diferença", f"R$ {dinheiro(t['diferenca'])} ({pct(t['dif_pct'])})", None)]
    if cub:
        indicadores.append(("Custo por m²" + (f" · CUB {cub['projeto']} R$ {dinheiro(cub['valor'])}" if cub["valor"] else ""),
                            f"R$ {dinheiro(cub['custo_m2'])}", None))
    r.indicadores(indicadores)
    r.nota(f"Mediana das notas fiscais e cotações registradas; sem elas, da pesquisa na internet. "
           f"Verde até ±{numero(dados['limite_ok'])}%, amarelo até ±{numero(dados['limite_atencao'])}%, vermelho acima. "
           f"Fonte com mais de 6 meses aparece como desatualizada. {t['insumos_com_mercado']} de {t['insumos']} insumos têm "
           f"preço de mercado ({pct(t['cobertura_pct'])} do custo)."
           + (" Modo licitação: o preço de referência é o da base oficial (art. 23, § 2º, da Lei 14.133/2021); "
              "o mercado é informativo." if dados["modo"] == "licitacao" else ""))
    r.secao("Insumos com preço de mercado")
    colunas = [Coluna("Código", 11, fonte="num"), Coluna("Insumo", 78), Coluna("Un.", 8), Coluna("ABC", 6, "C", "num"),
               Coluna("Oficial", 15, "R", "num"), Coluna("Mercado", 15, "R", "num"), Coluna("Fontes", 9, "R", "num"),
               Coluna("Mais recente", 16, "R", "num"), Coluna("Dif.", 15, "R", "num"), Coluna("Situação", 26)]
    linhas = []
    for i in dados["insumos"]:
        if i["mediana"] is None:
            continue
        situacao = _ROTULO_ESTADO.get(i["estado"], "—") + (" · internet" if i["indicativa"] else "") + (
            " · desatualizado" if i["desatualizado"] else "")
        linhas.append({"celulas": [_cod(orcamento, i["codigo"]), i["descricao"], i["unidade"], i["faixa"], dinheiro(i["preco_oficial"]),
                                   dinheiro(i["mediana"]), i["fontes"], _dia(i["mais_recente"]), pct(i["dif_pct"]), situacao],
                       "estados": {9: i["estado"]}})
    if linhas:
        r.tabela(colunas, linhas)
    else:
        r.nota("Nenhum insumo deste orçamento tem preço de mercado registrado.")
    r.secao("Serviços: custo unitário oficial × a preço de mercado")
    colunas = [Coluna("Item", 9, fonte="num"), Coluna("Código", 11, fonte="num"), Coluna("Serviço", 86), Coluna("Un.", 8),
               Coluna("Oficial", 16, "R", "num"), Coluna("Mercado", 16, "R", "num"), Coluna("Dif.", 18, "R", "num"),
               Coluna("Total oficial", 20, "R", "num"), Coluna("Total mercado", 20, "R", "num")]
    r.tabela(colunas, [{"celulas": [i["numero"], _cod(orcamento, i["codigo"]), i["descricao"], i["unidade"], dinheiro(i["custo_oficial"]),
                                    dinheiro(i["custo_mercado"]), pct(i["dif_pct"]) if i["estado"] else "—",
                                    dinheiro(i["total_oficial"]), dinheiro(i["total_mercado"])],
                        "estados": {6: i["estado"]} if i["estado"] else None} for i in dados["itens"]])
    return r.bytes()


ROTULO_CONFERENCIA = {"confere": "confere", "arredondamento": "arredondamento", "preco_trocado": "preço trocado",
                      "propria": "composição própria", "sem_referencia": "sem referência", "diverge": "diverge"}
ESTADO_CONFERENCIA = {"confere": "ok", "arredondamento": "ok", "preco_trocado": "atencao", "propria": "atencao",
                      "sem_referencia": "erro", "diverge": "erro"}


def conferencia(orcamento: dict, obra: dict, dados: dict) -> bytes:
    r = Relatorio("Conferência contra a base oficial", "custo unitário de cada item × custo publicado", orcamento, obra,
                  paisagem=True)
    r.ficha()
    resumo = dados["resumo"]
    r.indicadores([("Itens conferidos", str(len(dados["linhas"])), None)] +
                  [(ROTULO_CONFERENCIA[s], str(resumo[s]), ESTADO_CONFERENCIA[s]) for s in ROTULO_CONFERENCIA if s in resumo])
    r.nota("Cada item é comparado com o custo publicado pela base na data-base do item. Divergência só é aceita com motivo: "
           "composição própria HN (com origem e motivo), preço de insumo trocado (com a fonte) ou arredondamento de até 1 centavo. "
           + ("Resultado: sem divergência sem explicação." if dados["aprovado"]
              else "Resultado: há itens que divergem sem explicação; corrija antes de emitir."))
    r.secao("Itens")
    colunas = [Coluna("Item", 9, fonte="num"), Coluna("Código", 12, fonte="num"), Coluna("Descrição", 62), Coluna("Un.", 7),
               Coluna("Custo no orçamento", 18, "R", "num"), Coluna("Publicado", 16, "R", "num"),
               Coluna("Diferença", 14, "R", "num"), Coluna("Situação", 25), Coluna("Por quê", 60)]
    r.tabela(colunas, [{"celulas": [l["numero"], _cod(orcamento, l["codigo"]), l["descricao"], l["unidade"], dinheiro(l["custo"]),
                                    dinheiro(l["custo_oficial"]), dinheiro(l["diferenca"]), ROTULO_CONFERENCIA[l["situacao"]],
                                    l["motivo"]],
                        "estados": {7: ESTADO_CONFERENCIA[l["situacao"]]}} for l in dados["linhas"]])
    return r.bytes()


def _gantt(r: Relatorio, plano: dict) -> None:
    """Gantt simples: uma linha por tarefa, barra do início ao término; crítico em vermelho com contorno."""
    prazo = plano["prazo"]
    inicio, termino = date.fromisoformat(prazo["inicio"]), date.fromisoformat(prazo["termino"])
    dias = max((termino - inicio).days + 1, 1)
    rotulo, alto = 88.0, 4.6
    x0, largura = MARGEM + rotulo, r.util - rotulo

    def x(dia: date) -> float:
        return x0 + largura * (dia - inicio).days / dias

    def escala() -> None:
        y = r.get_y()
        r.set_font("num", "", 6)
        r.set_text_color(*MUTED)
        r.set_draw_color(*LINE2)
        r.set_line_width(0.15)
        mes = inicio.replace(day=1)
        while mes <= termino:
            xm = max(x(mes), x0)
            r.line(xm, y, xm, y + 4)
            r.set_xy(xm + 0.8, y)
            r.cell(18, 4, f"{mes:%m/%Y}")
            mes = (mes.replace(day=28) + timedelta(days=4)).replace(day=1)
        r.line(MARGEM, y + 4, r.w - MARGEM, y + 4)
        r.set_y(y + 5)

    r._garantir(20)
    escala()
    for n, t in enumerate(plano["tarefas"]):
        if r.get_y() + alto > r.fundo:
            r.add_page()
            escala()
        y = r.get_y()
        if n % 2:
            r.set_fill_color(*ZEBRA)
            r.rect(MARGEM, y, r.util, alto, style="F")
        resumo = t["tipo"] == "resumo"
        r.set_font("texto", "B" if resumo else "", 6.8)
        r.set_text_color(*INK)
        r.set_xy(MARGEM + 1.5 * (t["nivel"] - 1), y)
        r.cell(rotulo - 2, alto, r._cabe(f"{t['numero']}  {t['nome']}", rotulo - 2 - 1.5 * (t["nivel"] - 1)))
        if t["inicio"]:
            a = x(date.fromisoformat(t["inicio"]))
            b = x(date.fromisoformat(t["termino"]) + timedelta(days=1))
            if resumo:
                r.set_fill_color(*INK)
                r.rect(a, y + 1.6, max(b - a, 0.6), 1.2, style="F")
            elif t["tipo"] == "marco":
                r.set_fill_color(*(CRIT if t["critica"] else INK))
                r.polygon([(b, y + 0.7), (b + 1.6, y + alto / 2), (b, y + alto - 0.7), (b - 1.6, y + alto / 2)], style="F")
            else:
                r.set_fill_color(*(CRIT if t["critica"] else OK))
                r.rect(a, y + 1, max(b - a, 0.6), alto - 2, style="F")
                if t["critica"]:  # cor + forma: o crítico leva contorno escuro
                    r.set_draw_color(*INK)
                    r.set_line_width(0.25)
                    r.rect(a, y + 1, max(b - a, 0.6), alto - 2)
        r.set_y(y + alto)
    r.ln(2)
    r.nota("Barra vermelha com contorno: tarefa crítica (sem folga). Barra verde: tarefa com folga. Linha escura: etapa. "
           "Losango: marco.")


def cronograma(orcamento: dict, obra: dict, plano: dict, fisico: dict) -> bytes:
    """Cronograma para o cliente: datas, Gantt e físico-financeiro pelo preço de venda (o custo meta é interno)."""
    r = Relatorio("Cronograma da obra", "cronograma físico-financeiro", orcamento, obra, paisagem=True)
    r.ficha()
    prazo = plano["prazo"]
    if not prazo:
        r.nota("Esta obra ainda não tem cronograma.")
        return r.bytes()
    r.indicadores([("Início", _dia(prazo["inicio"]), None), ("Término", _dia(prazo["termino"]), None),
                   ("Prazo", f"{prazo['dias_corridos']} dias corridos", None),
                   ("Valor programado", f"R$ {dinheiro(fisico['venda']['total'])}", None)])
    r.secao("Cronograma")
    colunas = [Coluna("Item", 9, fonte="num"), Coluna("Tarefa", 78), Coluna("Dias", 8, "R", "num"),
               Coluna("Início", 15, "R", "num"), Coluna("Término", 15, "R", "num"), Coluna("Predecessoras", 20, fonte="num"),
               Coluna("Folga", 9, "R", "num"), Coluna("Crítica", 11)]
    r.tabela(colunas, [{"celulas": [t["numero"], t["nome"], str(t["duracao"]), _dia(t["inicio"]), _dia(t["termino"]),
                                    t["predecessoras"], "" if t["folga_total"] is None else str(t["folga_total"]),
                                    "crítica" if t["critica"] and t["tipo"] != "resumo" else ""],
                        "estilo": "etapa" if t["tipo"] == "resumo" else None,
                        "estados": {7: "erro"} if t["critica"] and t["tipo"] != "resumo" else None} for t in plano["tarefas"]])
    r.nota("Duração em dias de trabalho e folga em dias úteis, pelo calendário da obra (feriados e jornada). "
           "Tarefa crítica: qualquer atraso nela atrasa o término da obra.")
    r.add_page()
    r.secao("Gráfico de Gantt")
    _gantt(r, plano)

    r.add_page()
    r.secao("Físico-financeiro — faturamento previsto")
    periodos, venda = fisico["periodos"], fisico["venda"]
    bloco = 7
    for i in range(0, len(periodos), bloco):
        fatia = slice(i, i + bloco)
        ultimo = i + bloco >= len(periodos)
        colunas = [Coluna("Item", 8, fonte="num"), Coluna("Etapa", 46)] + [
            Coluna(p["rotulo"], 22, "R", "num") for p in periodos[fatia]] + ([Coluna("Total", 24, "R", "num")] if ultimo else [])
        linhas = [{"celulas": [e["numero"], e["nome"]] + [dinheiro(v) if Decimal(v) else "—" for v in e["venda"][fatia]]
                               + ([dinheiro(e["venda_total"])] if ultimo else [])} for e in fisico["etapas"]]
        for rotulo, valores, formato, total in (("Total do período", venda["periodos"], dinheiro, dinheiro(venda["total"])),
                                                ("% do período", venda["pct"], pct, "100,00%"),
                                                ("Acumulado", venda["acumulado"], dinheiro, ""),
                                                ("% acumulado", venda["acumulado_pct"], pct, "")):
            linhas.append({"celulas": ["", rotulo] + [formato(v) for v in valores[fatia]] + ([total] if ultimo else []),
                           "estilo": "total"})
        r.tabela(colunas, linhas)
    sem = fisico["nao_programado"]
    if sem["itens"]:
        r.nota(f"{sem['itens']} item(ns) do orçamento ainda sem tarefa (R$ {dinheiro(sem['venda'])}) não entram neste quadro.")
    return r.bytes()


_SITUACAO_TAREFA = {"ok": ("ok", "em dia"), "atencao": ("atencao", "atenção"), "problema": ("erro", "atrasada")}


def _curva_s(r: Relatorio, sit: dict) -> None:
    """Curva S: previsto (linha de base, semana a semana) e realizado (nas medições), em % do total."""
    prevista, real = sit["curva_prevista"], sit["curva"]
    if not prevista:
        return
    datas = [date.fromisoformat(p["data"]) for p in prevista] + [date.fromisoformat(p["data"]) for p in real]
    inicio, fim = min(datas), max(datas)
    dias = max((fim - inicio).days, 1)
    altura, x0, y0 = 62.0, MARGEM + 10, r.get_y() + 2
    largura = r.util - 12
    r._garantir(altura + 14)
    y0 = r.get_y() + 2

    def ponto(iso: str, v: str) -> tuple[float, float]:
        return (x0 + largura * (date.fromisoformat(iso) - inicio).days / dias,
                y0 + altura - altura * float(Decimal(v)) / 100)

    r.set_draw_color(*LINE)
    r.set_line_width(0.15)
    r.set_font("num", "", 6)
    r.set_text_color(*MUTED)
    for v in (0, 25, 50, 75, 100):
        y = y0 + altura - altura * v / 100
        r.line(x0, y, x0 + largura, y)
        r.set_xy(MARGEM, y - 2)
        r.cell(9, 4, f"{v}%", align="R")
    for serie, cor, espessura in ((prevista, MUTED, 0.5), (real, PETROLEO, 0.9)):
        r.set_draw_color(*cor)
        r.set_line_width(espessura)
        pts = [ponto(p["data"], p["previsto" if serie is prevista else "real"]) for p in serie]
        for a, b in zip(pts, pts[1:]):
            r.line(*a, *b)
        if serie is real:
            r.set_fill_color(*PETROLEO)
            for x, y in pts:
                r.ellipse(x - 0.8, y - 0.8, 1.6, 1.6, style="F")
    r.set_xy(x0, y0 + altura + 1.5)
    r.cell(largura / 2, 4, _dia(inicio.isoformat()))
    r.cell(largura / 2, 4, _dia(fim.isoformat()), align="R")
    r.set_y(y0 + altura + 7)
    r.set_font("texto", "", 7.5)
    r.set_text_color(*INK2)
    r.cell(0, 4, "Linha cinza: previsto (linha de base).  Linha verde: realizado, nas datas de medição.")
    r.ln(6)


def andamento(orcamento: dict, obra: dict, sit: dict, plano: dict, observacoes: str = "",
              fotos: list | None = None) -> bytes:
    """Relatório de andamento para o cliente: avanço previsto × realizado, prazo, curva S, situação de cada serviço
    e o que vem a seguir. Mostra só percentuais e datas — nenhum custo interno."""
    corte = sit["corte"]
    r = Relatorio("Relatório de andamento", f"situação em {_dia(corte)}", orcamento, obra)
    r.ficha()
    ind, proj = sit["indicadores"], sit["projecao"]
    estado_prazo = {"ok": "ok", "atencao": "atencao", "problema": "erro"}[sit["estados"]["prazo"]]
    r.indicadores([("Avanço previsto", pct(ind["fisico_previsto"]), None),
                   ("Avanço realizado", pct(ind["fisico_real"]), estado_prazo),
                   ("Término contratado", _dia(proj["termino_base"]) if proj else "—", None),
                   ("Término previsto", _dia(proj["termino_projetado"]) if proj else "—",
                    None if not proj or proj["atraso_dias"] <= 0 else estado_prazo)])
    if observacoes.strip():
        r.secao("Observações")
        r.nota(observacoes.strip())
    r.secao("Curva S — previsto × realizado")
    _curva_s(r, sit)
    r.secao("Andamento por serviço")
    colunas = [Coluna("Item", 12, fonte="num"), Coluna("Serviço", 92), Coluna("Previsto", 22, "R", "num"),
               Coluna("Realizado", 22, "R", "num"), Coluna("Situação", 34)]
    r.tabela(colunas, [{"celulas": [t["numero"], t["nome"], pct(t["previsto"]), pct(t["real"]),
                                    _SITUACAO_TAREFA[t["estado"]][1]],
                        "estados": {4: _SITUACAO_TAREFA[t["estado"]][0]}} for t in sit["tarefas"]])
    limite = (date.fromisoformat(corte) + timedelta(days=30)).isoformat()
    proximas = [t for t in plano["tarefas"] if t["tipo"] != "resumo" and t["inicio"] and corte < t["inicio"] <= limite]
    r.secao("Próximos 30 dias")
    if proximas:
        r.tabela([Coluna("Item", 12, fonte="num"), Coluna("Serviço", 118), Coluna("Início", 26, "R", "num"),
                  Coluna("Término", 26, "R", "num")],
                 [{"celulas": [t["numero"], t["nome"], _dia(t["inicio"]), _dia(t["termino"])]} for t in proximas])
    else:
        r.nota("Nenhum serviço novo começa nos próximos 30 dias.")
    r.nota("Avanço em % do serviço de cada etapa, ponderado pelo valor da etapa. Previsto: linha de base aprovada. "
           "Término previsto: cronograma refeito a partir do avanço medido.")
    if fotos:
        _fotos(r, fotos)
    return r.bytes()


def _fotos(r: "Relatorio", fotos: list) -> None:
    """Fotos do período, duas por linha, cada uma com a data e a legenda embaixo."""
    from PIL import Image

    r.secao("Fotos da obra")
    gap, legenda = 6.0, 8.0
    largura = (r.util - gap) / 2
    for i in range(0, len(fotos), 2):
        par = fotos[i:i + 2]
        alturas = []
        for _, caminho in par:
            with Image.open(caminho) as img:
                w, h = img.size
            alturas.append(min(largura * h / w, 70.0))
        altura = max(alturas)
        r._garantir(altura + legenda + 4)
        y = r.get_y()
        for n, ((f, caminho), a) in enumerate(zip(par, alturas)):
            x = MARGEM + n * (largura + gap)
            with Image.open(caminho) as img:
                w, h = img.size
            larg = min(largura, a * w / h)
            r.image(str(caminho), x=x + (largura - larg) / 2, y=y + (altura - a), w=larg, h=a)
            r.set_xy(x, y + altura + 1)
            r.set_font("texto", "", 7)
            r.set_text_color(*MUTED)
            texto = _dia(f["data"]) + (f" — {f['legenda']}" if f["legenda"] else "")
            r.multi_cell(largura, 3.4, r._cabe(texto, largura * 2 - 4))
        r.set_y(y + altura + legenda + 4)


_PRAZO = {"atrasado": ("erro", "atrasado"), "7dias": ("atencao", "em 7 dias"), "14dias": ("ok", "em 14 dias"),
          "adiante": (None, "")}


def suprimentos(orcamento: dict, obra: dict, plano: dict) -> bytes:
    """Plano de suprimentos (documento interno, pelo orçamento meta): agenda de pedidos e contratações, saldo a
    comprar por insumo e contratações."""
    r = Relatorio("Plano de suprimentos", "pedidos, contratações e saldo a comprar", orcamento, obra, paisagem=True)
    r.ficha()
    s = plano["resumo"]
    r.indicadores([("Materiais previstos", f"R$ {dinheiro(s['valor_material'])}", None),
                   ("Já pedido", pct(s["pct_pedido"]), None),
                   ("A fazer em 14 dias", str(s["em_14_dias"]), "atencao" if s["em_14_dias"] else None),
                   ("Atrasados", str(s["atrasados"]), "erro" if s["atrasados"] else "ok")])
    for aviso in plano["avisos"]:
        r.nota(aviso["texto"])
    r.secao("Pedidos e contratações a fazer")
    colunas = [Coluna("Fazer até", 15, "R", "num"), Coluna("Situação", 15), Coluna("Tipo", 14), Coluna("Código", 12, fonte="num"),
               Coluna("Descrição", 86), Coluna("Quantidade", 19, "R", "num"), Coluna("Un.", 8),
               Coluna("Na obra em", 15, "R", "num"), Coluna("Valor (R$)", 19, "R", "num")]
    linhas = []
    for a in plano["agenda"]:
        estado, rotulo = _PRAZO[a["prazo"]]
        pedido = a["tipo"] == "pedido"
        linhas.append({"celulas": [_dia(a["data"]), rotulo, "pedido" if pedido else "contratação", a.get("codigo", ""),
                                   a["descricao"] + (f" — {a['tarefa']}" if a.get("tarefa") else ""),
                                   numero(a["quantidade"]) if pedido else "", a["unidade"] if pedido else "",
                                   _dia(a["na_obra"]), dinheiro(a["valor"]) if pedido else ""],
                       "estados": {1: estado} if estado else None})
    if linhas:
        r.tabela(colunas, linhas)
    else:
        r.nota("Nenhum pedido ou contratação a fazer.")
    r.nota("Fazer até = dia em que o material precisa estar na obra − prazo de entrega − margem de segurança (dias corridos). "
           "A quantidade cobre a janela de consumo da família, arredondada para o lote de compra.")

    r.add_page()
    r.secao("Saldo a comprar por insumo")
    colunas = [Coluna("ABC", 7), Coluna("Código", 12, fonte="num"), Coluna("Insumo", 80), Coluna("Un.", 8),
               Coluna("Total previsto", 20, "R", "num"), Coluna("Já pedido", 18, "R", "num"),
               Coluna("Saldo a comprar", 20, "R", "num"), Coluna("Falta", 12, "R", "num"), Coluna("Valor (R$)", 20, "R", "num")]
    r.tabela(colunas, [{"celulas": [i["faixa"], i["codigo"], i["descricao"], i["unidade"], numero(i["total"]), numero(i["pedido"]),
                                    numero(i["saldo"]), pct(i["pct_falta"]), dinheiro(i["valor"])]} for i in plano["insumos"]]
             + [{"celulas": ["", "", "Total de materiais", "", "", "", "", "", dinheiro(s["valor_material"])], "estilo": "total"}])
    r.nota("Curva ABC pelo valor do material no orçamento meta. A: compra programada, cotar com 3 fornecedores. "
           "B: um pedido por etapa. C: compras agrupadas por mês.")
    if plano["contratacoes"]:
        r.secao("Contratações")
        colunas = [Coluna("Serviço ou empreiteiro", 60), Coluna("Tarefa", 60), Coluna("Início", 15, "R", "num"),
                   Coluna("Contratar em", 16, "R", "num"), Coluna("Situação", 18), Coluna("Fornecedor", 30)]
        r.tabela(colunas, [{"celulas": [c["servico"], c["tarefa"] or "tarefa excluída", _dia(c["inicio"]), _dia(c["contratar_em"]),
                                        "contratado" if c["situacao"] == "contratado" else "a contratar", c["fornecedor"] or ""],
                            "estados": {4: "ok"} if c["situacao"] == "contratado" else
                            ({4: _PRAZO[c["prazo_estado"]][0]} if c["prazo_estado"] and _PRAZO[c["prazo_estado"]][0] else None)}
                           for c in plano["contratacoes"]])
    return r.bytes()
