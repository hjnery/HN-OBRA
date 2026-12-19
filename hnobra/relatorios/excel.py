"""Orçamento em Excel com fórmulas vivas (openpyxl).

Sintético: aba "Orçamento" (quantidade × preço, BDI, somatórios por etapa) + aba "Parâmetros" (BDI pela fórmula
do TCU, data-base). Analítico: cada item com a composição aberta (coeficiente × preço, truncado como no SINAPI).
Células de entrada ficam destacadas em amarelo; todo o resto é fórmula. As fórmulas repetem as regras de
`hnobra.nucleo.orcamento`, e os testes conferem que o total da planilha é igual ao do programa.
"""

import io
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from hnobra.nucleo import codigos
from hnobra.nucleo.bdi import CAMPOS as CAMPOS_BDI

RESPONSAVEL = "Responsável técnico: Henrique Nery · CREA RNP 0711938121"
REGIMES = {"SD": "não desonerado", "CD": "desonerado", "SE": "sem encargos sociais"}
ABA_PARAMETROS = "Parâmetros"
_ROTULOS_BDI = {"adm_central": "Administração central", "seguro_garantia": "Seguro e garantia", "risco": "Risco",
                "despesas_financeiras": "Despesas financeiras", "lucro": "Lucro", "pis": "PIS", "cofins": "COFINS",
                "iss": "ISS", "cprb": "CPRB (desoneração)"}
LINHA_BDI = 4 + len(CAMPOS_BDI)  # linha do BDI calculado na aba de parâmetros
LINHA_DESCONTO = LINHA_BDI + 8   # desconto linear sobre todos os preços (entrada)
_COLUNA_BDI = {"geral": "B", "diferenciado": "C"}

_ENTRADA = PatternFill("solid", fgColor="FFF6D6")
_CABECALHO = PatternFill("solid", fgColor="151B1A")
_NIVEL = {1: PatternFill("solid", fgColor="DCE9E5"), 2: PatternFill("solid", fgColor="EDF3F1"),
          3: PatternFill("solid", fgColor="F6F8F7")}
_BRANCO = Font(color="FFFFFF", bold=True)
_NEGRITO = Font(bold=True)
_FINA = Border(bottom=Side(style="thin", color="D2D7D3"))
_DINHEIRO = "#,##0.00"
_PCT = "0.00%"


def _mes(mes: str) -> str:
    return f"{mes[5:]}/{mes[:4]}"


def _cabecalho(ws, titulo: str, orcamento: dict, obra: dict) -> int:
    """Bloco do topo; devolve a próxima linha livre."""
    local = " · ".join(x for x in (obra.get("municipio"), obra.get("uf")) if x)
    linhas = [
        ("HN Engenharia", Font(bold=True, size=14)),
        (titulo, Font(bold=True, size=12)),
        (f"Obra: {obra['nome']}" + (f" · Cliente: {obra['cliente']}" if obra.get("cliente") else ""), None),
        (f"Local: {local}" if local else "", None),
        (f"Data-base: {orcamento['base']} {_mes(orcamento['mes'])} · {orcamento['uf']} · {REGIMES[orcamento['regime']]}"
         f" · Revisão: {orcamento['revisao'] or 'não emitida'}"
         + (" (com alterações depois da emissão)" if orcamento["revisao"] and orcamento["pendente_revisao"] else ""), None),
        (RESPONSAVEL, None),
    ]
    for i, (texto, fonte) in enumerate(linhas, start=1):
        ws.cell(i, 1, texto)
        if fonte:
            ws.cell(i, 1).font = fonte
    return len(linhas) + 2


def _titulos(ws, linha: int, titulos: list[tuple[str, int]]) -> None:
    for col, (titulo, largura) in enumerate(titulos, start=1):
        c = ws.cell(linha, col, titulo)
        c.fill, c.font = _CABECALHO, _BRANCO
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
        ws.column_dimensions[get_column_letter(col)].width = largura
    ws.row_dimensions[linha].height = 32
    ws.freeze_panes = ws.cell(linha + 1, 1)


def _num(texto: str) -> Decimal:
    return Decimal(texto)


def _cod(orcamento: dict, codigo):
    """Código como a base publica: no SICRO vira texto ("0307731", "M0191"); no SINAPI continua número."""
    return codigos.texto("SICRO", codigo) if orcamento["base"] == "SICRO" else codigo


def _parametros(wb: Workbook, orcamento: dict) -> None:
    ws = wb.create_sheet(ABA_PARAMETROS)
    ws["A1"] = "Parâmetros do orçamento"
    ws["A1"].font = Font(bold=True, size=12)
    ws["A2"] = "Células amarelas são entradas; o BDI segue a fórmula do Acórdão TCU 2622/2013."
    for col, titulo in enumerate(("Componente do BDI", "BDI geral", "BDI diferenciado"), start=1):
        c = ws.cell(3, col, titulo)
        c.fill, c.font = _CABECALHO, _BRANCO
    for i, campo in enumerate(CAMPOS_BDI):
        linha = 4 + i
        ws.cell(linha, 1, _ROTULOS_BDI[campo])
        for tipo, col in _COLUNA_BDI.items():
            c = ws[f"{col}{linha}"]
            c.value = _num(orcamento["bdi"][tipo][campo]) / 100
            c.number_format, c.fill = _PCT, _ENTRADA
    ws.cell(LINHA_BDI, 1, "BDI").font = _NEGRITO
    for col in _COLUNA_BDI.values():
        c = ws[f"{col}{LINHA_BDI}"]
        c.value = (f"=ROUND((1+{col}4+{col}5+{col}6)*(1+{col}7)*(1+{col}8)"
                   f"/(1-({col}9+{col}10+{col}11+{col}12))-1,4)")
        c.number_format, c.font = _PCT, _NEGRITO
    extras = [("Data-base", f"{orcamento['base']} {_mes(orcamento['mes'])} · {orcamento['uf']}"),
              ("Regime de encargos", REGIMES[orcamento["regime"]]),
              ("Encargos sociais — horista (%)", orcamento["encargos_horista"] or "não informado"),
              ("Encargos sociais — mensalista (%)", orcamento["encargos_mensalista"] or "não informado"),
              ("Arredondamento", "truncar em 2 casas" if orcamento["arredondamento"] == "truncar" else "arredondar em 2 casas")]
    for i, (rotulo, valor) in enumerate(extras):
        ws.cell(LINHA_BDI + 2 + i, 1, rotulo)
        ws.cell(LINHA_BDI + 2 + i, 2, valor)
    ws.cell(LINHA_DESCONTO, 1, "Desconto linear sobre os preços")
    c = ws.cell(LINHA_DESCONTO, 2, _num(orcamento.get("desconto") or "0") / 100)
    c.number_format, c.fill = _PCT, _ENTRADA
    ws.column_dimensions["A"].width = 36
    ws.column_dimensions["B"].width = 26
    ws.column_dimensions["C"].width = 18


def _salvar(wb: Workbook) -> bytes:
    saida = io.BytesIO()
    wb.save(saida)
    return saida.getvalue()


def sintetico(orcamento: dict, obra: dict) -> bytes:
    """`orcamento`: resultado de `hnobra.dados.obras.montar`; `obra`: de `obter_obra`."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Orçamento"
    _parametros(wb, orcamento)
    topo = _cabecalho(ws, "Orçamento sintético", orcamento, obra)
    _titulos(ws, topo, [("Item", 9), ("Código", 10), ("Fonte", 16), ("Descrição", 60), ("Un.", 7), ("Quantidade", 12),
                        ("Custo unit. material e equip.", 14), ("Custo unit. mão de obra", 14), ("Custo unit. total", 14),
                        ("BDI", 9), ("Preço unit. com BDI", 14), ("Custo total (sem BDI)", 16),
                        ("Preço total (com BDI)", 16), ("Mão de obra (com BDI)", 16), ("Material e equip. (com BDI)", 16),
                        ("pai", 6)])
    ws.column_dimensions["P"].hidden = True
    fn = "TRUNC" if orcamento["arredondamento"] == "truncar" else "ROUND"
    desc = f"'{ABA_PARAMETROS}'!$B${LINHA_DESCONTO}"
    linhas = orcamento["linhas"]
    primeira, ultima = topo + 1, topo + max(len(linhas), 1)
    linha_de = {l["id"]: primeira + i for i, l in enumerate(linhas)}

    def soma(chave: str, col: str, desde: int) -> str:
        # os filhos ficam sempre abaixo do pai; começar depois dele evita referência circular
        return f'SUMIF($P${desde}:$P${ultima + 1},"{chave}",{col}${desde}:{col}${ultima + 1})'

    for l in linhas:
        r = linha_de[l["id"]]
        ws.cell(r, 1, l["numero"])
        ws.cell(r, 4, l["descricao"]).alignment = Alignment(wrap_text=True, indent=l["nivel"] - 1, vertical="top")
        ws.cell(r, 16, f"k{linha_de[l['pai']] if l['pai'] else 0}")
        if l["tipo"] == "grupo":
            vezes = _num(l["multiplicador"])
            if vezes != 1:
                ws.cell(r, 5, "×")
                c = ws.cell(r, 6, vezes)
                c.fill = _ENTRADA
            for col in "LMN":
                interno = soma(f"k{r}", col, r + 1)
                ws[f"{col}{r}"] = f"={interno}" if vezes == 1 else f"={fn}(F{r}*{interno},2)"
            for col in range(1, 16):
                c = ws.cell(r, col)
                c.font = _NEGRITO
                if l["nivel"] in _NIVEL and not (col == 6 and vezes != 1):
                    c.fill = _NIVEL[l["nivel"]]
        else:
            o = l["origem"]
            ws.cell(r, 2, _cod(orcamento, o["codigo"]))
            ws.cell(r, 3, f"{o['base']} {_mes(o['mes'])} {o['uf']}")
            ws.cell(r, 5, l["unidade"])
            ws.cell(r, 6, _num(l["quantidade"])).fill = _ENTRADA
            ws.cell(r, 7, _num(l["custo_material"]) + _num(l["custo_equipamento"])).fill = _ENTRADA
            ws.cell(r, 8, _num(l["custo_mao_obra"])).fill = _ENTRADA
            ws[f"I{r}"] = f"=G{r}+H{r}"
            ws[f"J{r}"] = (f"='{ABA_PARAMETROS}'!${_COLUNA_BDI[l['bdi_tipo']]}${LINHA_BDI}"
                           if l["bdi_tipo"] in _COLUNA_BDI else 0)
            ws[f"K{r}"] = f"={fn}(I{r}*(1+J{r})*(1-{desc}),2)"
            ws[f"L{r}"] = f"={fn}(F{r}*I{r},2)"
            ws[f"M{r}"] = f"={fn}(F{r}*K{r},2)"
            ws[f"N{r}"] = f"={fn}(F{r}*{fn}(H{r}*(1+J{r})*(1-{desc}),2),2)"
            ws[f"F{r}"].number_format = "#,##0.00##"
            ws[f"J{r}"].number_format = _PCT
        ws[f"O{r}"] = f"=M{r}-N{r}"
        for col in "GHIKLMNO":
            ws[f"{col}{r}"].number_format = _DINHEIRO
        for col in range(1, 16):
            ws.cell(r, col).border = _FINA

    total = ultima + 2
    ws.cell(total, 4, "TOTAL DA OBRA")
    for col in "LMN":
        ws[f"{col}{total}"] = f"={soma('k0', col, primeira)}"
    ws[f"O{total}"] = f"=M{total}-N{total}"
    ws.cell(total + 1, 4, "BDI (preço total − custo total)")
    ws[f"M{total + 1}"] = f"=M{total}-L{total}"
    for r in (total, total + 1):
        for col in "DLMNO":
            ws[f"{col}{r}"].font = _NEGRITO
            ws[f"{col}{r}"].number_format = _DINHEIRO
    return _salvar(wb)


def para_cliente(orcamento: dict, obra: dict, opcoes: dict) -> bytes:
    """Orçamento só com o que se quer mostrar ao cliente (ver `apresentacao`): valores prontos, sem fórmulas e sem
    as colunas de custo, BDI e mão de obra da planilha de trabalho."""
    from hnobra.relatorios import apresentacao

    op = apresentacao.opcoes(opcoes)
    wb = Workbook()
    ws = wb.active
    ws.title = "Orçamento"
    meta = orcamento["tipo"] == "meta"
    topo = _cabecalho(ws, "Orçamento meta" if meta else "Orçamento", orcamento, obra)
    cols = apresentacao.colunas(orcamento, op)
    larguras = {"numero": 9, "codigo": 11, "descricao": 70, "unidade": 7, "quantidade": 13, "unitario": 15, "total": 17}
    _titulos(ws, topo, [(c["titulo"], larguras[c["chave"]]) for c in cols])
    for i, l in enumerate(apresentacao.linhas(orcamento, op), start=topo + 1):
        for j, c in enumerate(cols, start=1):
            chave = c["chave"]
            if chave in l["brutos"]:
                cel = ws.cell(i, j, _num(l["brutos"][chave]))
                cel.number_format = "#,##0.00##" if chave == "quantidade" else _DINHEIRO
            else:
                cel = ws.cell(i, j, l[chave] or None)
            if chave == "descricao":
                cel.alignment = Alignment(wrap_text=True, vertical="top", indent=max(l["nivel"] - 1, 0))
            cel.border = _FINA
            if l["tipo"] != "item":
                cel.font = _NEGRITO
                if l["tipo"] == "grupo" and l["nivel"] in _NIVEL:
                    cel.fill = _NIVEL[l["nivel"]]
    return _salvar(wb)


def _analitico_sicro(orcamento: dict, obra: dict, composicoes: dict[str, list[dict]], abertas: dict[str, dict]) -> bytes:
    """Analítico de orçamento na base SICRO: cada composição como o DNIT publica, com as contas em fórmula."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Analítico"
    topo = _cabecalho(ws, "Orçamento analítico — composições abertas (SICRO)", orcamento, obra)
    ws.cell(topo - 1, 1, "Regra do SICRO, parcelas em 4 casas: A equipamento = quantidade × (util. operativa × custo produtivo + "
                         "util. improdutiva × custo improdutivo); B, C, D e E = quantidade × preço; execução = (A + B) ÷ produção "
                         "da equipe; FIC incide sobre a mão de obra e o equipamento parado; custo = execução + FIC + C + D + E, "
                         "em 2 casas. F = momento de transporte: não está no custo, lance o transporte à parte.")
    _titulos(ws, topo, [("Item / seção", 9), ("Código", 11), ("Descrição", 70), ("Un.", 8), ("Quantidade", 13),
                        ("Util. operativa", 11), ("Util. improdutiva", 11), ("Preço / custo produtivo", 14),
                        ("Custo improdutivo", 14), ("Total", 14), ("Obs.", 34)])
    r = topo + 1
    for l in orcamento["linhas"]:
        if l["tipo"] == "grupo":
            ws.cell(r, 1, l["numero"])
            ws.cell(r, 3, l["descricao"])
            for col in range(1, 12):
                ws.cell(r, col).font = _NEGRITO
                ws.cell(r, col).fill = _NIVEL.get(l["nivel"], _NIVEL[3])
            r += 1
            continue
        cab = r
        ws.cell(cab, 1, l["numero"])
        ws.cell(cab, 2, _cod(orcamento, l["origem"]["codigo"]))
        ws.cell(cab, 3, l["descricao"]).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(cab, 4, l["unidade"])
        ws.cell(cab, 9, "Custo unitário")
        for col in range(1, 12):
            ws.cell(cab, col).font = _NEGRITO
            ws.cell(cab, col).border = _FINA
        ws[f"J{cab}"].number_format = _DINHEIRO
        aberta = abertas.get(l["id"])
        if aberta is None:  # insumo lançado direto ou composição HN: coeficiente × preço, truncado
            itens = composicoes.get(l["id"], [])
            for i in itens:
                r += 1
                ws.cell(r, 1, {"COMPOSICAO": "C", "LIVRE": "HN"}.get(i["tipo"], "I"))
                ws.cell(r, 2, _cod(orcamento, i["codigo"]))
                ws.cell(r, 3, i["descricao"]).alignment = Alignment(wrap_text=True, indent=1, vertical="top")
                ws.cell(r, 4, i["unidade"])
                ws.cell(r, 5, _num(i["coeficiente"])).number_format = "0.0000000"
                if i["preco"] is not None:
                    ws.cell(r, 8, _num(i["preco"])).number_format = "#,##0.00##"
                    ws[f"J{r}"] = f"=TRUNC(E{r}*H{r},2)"
                    ws[f"J{r}"].number_format = _DINHEIRO
                if i.get("trocado"):
                    ws.cell(r, 11, "preço trocado")
            ws[f"J{cab}"] = f"=SUM(J{cab + 1}:J{r})" if itens else 0
            r += 2
            continue
        sem_preco = {(x["tipo"], x["codigo"]) for x in aberta["sem_preco"]}
        primeira = r + 1
        for i in aberta["linhas"]:
            r += 1
            ws.cell(r, 1, i["secao"])
            ws.cell(r, 3, i["descricao"]).alignment = Alignment(wrap_text=True, indent=1, vertical="top")
            ws.cell(r, 4, i["unidade"])
            ws.cell(r, 5, _num(i["coeficiente"])).number_format = "0.0000###"
            ws[f"J{r}"].number_format = "#,##0.0000"
            if i["tipo"] == "ADICIONAL":
                ws.cell(r, 10, _num(i["total"]))
                ws.cell(r, 11, "percentual sobre a seção")
                continue
            ws.cell(r, 2, _cod(orcamento, i["codigo"]))
            ws.cell(r, 8, _num(i["preco"] or "0")).number_format = "#,##0.00##"
            if i["secao"] == "A":
                ws.cell(r, 6, _num(i["operativa"]))
                ws.cell(r, 7, _num(i["improdutiva"]))
                ws.cell(r, 9, _num(i["preco_improdutivo"] or "0")).number_format = "#,##0.00##"
                ws[f"J{r}"] = f"=ROUND(E{r}*(F{r}*H{r}+G{r}*I{r}),4)"
            else:
                ws[f"J{r}"] = f"=ROUND(E{r}*H{r},4)"
            if i.get("trocado"):
                ws.cell(r, 11, "preço trocado")
            elif (i["tipo"], i["codigo"]) in sem_preco:
                ws.cell(r, 11, "sem preço na tabela do DNIT: entra como zero")
        ultima = r

        def secao(letra: str, col: str = "J") -> str:
            return f'SUMIF(A{primeira}:A{ultima},"{letra}",{col}{primeira}:{col}{ultima})'

        resumo = [("Produção da equipe" + (f" ({aberta['unidade']}/h)" if aberta["unidade"] else ""), _num(aberta["producao"])),
                  ("Fator de influência de chuvas (FIC)", _num(aberta["fic"] or "0"))]
        prod, fic = r + 1, r + 2
        resumo += [("Custo de execução = (A + B) ÷ produção", f"=ROUND(({secao('A')}+{secao('B')})/J{prod},4)"),
                   ("Custo do FIC = FIC × (mão de obra + equipamento parado) ÷ produção",
                    f'=ROUND(J{fic}*ROUND(({secao("B")}+SUMPRODUCT((A{primeira}:A{ultima}="A")*'
                    f"ROUND(E{primeira}:E{ultima}*I{primeira}:I{ultima},4)))/J{prod},4),4)")]
        for rotulo, valor in resumo:
            r += 1
            ws.cell(r, 3, rotulo).alignment = Alignment(indent=1)
            ws.cell(r, 10, valor).number_format = "#,##0.0000#"
            if not isinstance(valor, str):
                ws.cell(r, 10).fill = _ENTRADA
        ws[f"J{cab}"] = f"=ROUND(J{r - 1}+J{r}+{secao('C')}+{secao('D')}+{secao('E')},2)"
        for x in aberta["nao_incluso"]:
            r += 1
            ws.cell(r, 2, _cod(orcamento, x["codigo"]))
            ws.cell(r, 3, x["descricao"]).alignment = Alignment(wrap_text=True, indent=1, vertical="top")
            ws.cell(r, 4, x["unidade"])
            ws.cell(r, 5, _num(x["quantidade"])).number_format = "0.0000###"
            ws.cell(r, 11, "não incluso: sem preço na tabela do DNIT")
        for t in aberta["transporte"]:
            r += 1
            ws.cell(r, 1, "F")
            ws.cell(r, 2, _cod(orcamento, t["codigo"]))
            ws.cell(r, 3, t["descricao"]).alignment = Alignment(wrap_text=True, indent=1, vertical="top")
            ws.cell(r, 4, "t")
            ws.cell(r, 5, _num(t["quantidade"])).number_format = "0.0000###"
            ws.cell(r, 11, "transporte não incluso (t por unidade)")
        r += 2
    return _salvar(wb)


def analitico(orcamento: dict, obra: dict, composicoes: dict[str, list[dict]], abertas: dict[str, dict] | None = None) -> bytes:
    """`composicoes`: id do item -> itens da composição (de `hnobra.dados.obras.analiticos`). Em orçamento na base
    SICRO, `abertas` traz cada composição como o DNIT publica (de `hnobra.dados.obras.sicro_abertas`)."""
    if orcamento["base"] == "SICRO":
        return _analitico_sicro(orcamento, obra, composicoes, abertas or {})
    wb = Workbook()
    ws = wb.active
    ws.title = "Analítico"
    topo = _cabecalho(ws, "Orçamento analítico — composições abertas", orcamento, obra)
    ws.cell(topo - 1, 1, "Total de cada linha = coeficiente × preço, truncado em 2 casas (regra do SINAPI). "
                         "I = insumo; C = composição auxiliar; “SP” = sem coleta no estado, preço de São Paulo; "
                         "“troca” = preço trocado neste orçamento (ver histórico).")
    _titulos(ws, topo, [("Item", 9), ("Código", 10), ("Descrição", 80), ("Un.", 8), ("Coeficiente", 14),
                        ("Preço unit.", 14), ("Total", 14), ("Obs.", 8)])
    r = topo + 1
    for l in orcamento["linhas"]:
        if l["tipo"] == "grupo":
            ws.cell(r, 1, l["numero"])
            ws.cell(r, 3, l["descricao"])
            for col in range(1, 9):
                ws.cell(r, col).font = _NEGRITO
                ws.cell(r, col).fill = _NIVEL.get(l["nivel"], _NIVEL[3])
            r += 1
            continue
        itens = composicoes.get(l["id"], [])
        cab = r
        ws.cell(cab, 1, l["numero"])
        ws.cell(cab, 2, l["origem"]["codigo"])
        ws.cell(cab, 3, l["descricao"]).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(cab, 4, l["unidade"])
        ws.cell(cab, 6, "Custo unitário")
        for col in range(1, 9):
            ws.cell(cab, col).font = _NEGRITO
            ws.cell(cab, col).border = _FINA
        for i in itens:
            r += 1
            ws.cell(r, 1, {"COMPOSICAO": "C", "LIVRE": "HN"}.get(i["tipo"], "I"))
            ws.cell(r, 2, i["codigo"])
            ws.cell(r, 3, i["descricao"]).alignment = Alignment(wrap_text=True, indent=1, vertical="top")
            ws.cell(r, 4, i["unidade"])
            ws.cell(r, 5, _num(i["coeficiente"])).number_format = "0.0000000"
            if i["preco"] is not None:
                ws.cell(r, 6, _num(i["preco"])).number_format = _DINHEIRO
                ws[f"G{r}"] = f"=TRUNC(E{r}*F{r},2)"
                ws[f"G{r}"].number_format = _DINHEIRO
            if i.get("trocado"):
                ws.cell(r, 8, "troca")
            elif i.get("atribuido_sp"):
                ws.cell(r, 8, "SP")
        ws[f"G{cab}"] = f"=SUM(G{cab + 1}:G{r})" if itens else 0
        ws[f"G{cab}"].number_format = _DINHEIRO
        r += 2
    return _salvar(wb)


# ---------------------------------------------------------------- comparativos e conferência (Fase 3)

def _moeda(ws, linha: int, col: int, valor) -> None:
    if valor not in (None, ""):
        ws.cell(linha, col, _num(valor) if isinstance(valor, str) and not valor.startswith("=") else valor)
    ws.cell(linha, col).number_format = _DINHEIRO


def margem(orcamento: dict, obra: dict, dados: dict) -> bytes:
    """Venda × meta por item e etapa. Margem e percentual são fórmulas; o total soma os itens."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Venda × meta"
    topo = _cabecalho(ws, "Comparativo venda × meta — margem por item e por etapa", orcamento, obra)
    ws.cell(topo - 1, 1, "Margem = venda − meta; % sobre a venda. Valores das etapas já consideram o multiplicador da etapa.")
    _titulos(ws, topo, [("Item", 9), ("Descrição", 70), ("Venda (R$)", 16), ("Meta (R$)", 16), ("Margem (R$)", 16),
                        ("Margem (%)", 12), ("Observação", 16)])
    r = topo
    raizes = []
    for l in dados["linhas"]:
        r += 1
        ws.cell(r, 1, l["numero"])
        ws.cell(r, 2, l["descricao"]).alignment = Alignment(wrap_text=True, vertical="top", indent=max(l["nivel"] - 1, 0))
        _moeda(ws, r, 3, l["venda"])
        _moeda(ws, r, 4, l["meta"])
        _moeda(ws, r, 5, f"=C{r}-D{r}")
        ws[f"F{r}"] = f'=IF(C{r}=0,"",E{r}/C{r})'
        ws[f"F{r}"].number_format = _PCT
        ws.cell(r, 7, {"so_venda": "só na venda", "so_meta": "só no meta"}.get(l["situacao"], ""))
        if l["nivel"] == 1:
            raizes.append(r)
        if l["tipo"] == "grupo":
            for col in range(1, 8):
                ws.cell(r, col).font = _NEGRITO
                ws.cell(r, col).fill = _NIVEL.get(l["nivel"], _NIVEL[3])
    r += 2
    ws.cell(r, 2, "Total")
    for col, letra in ((3, "C"), (4, "D")):
        _moeda(ws, r, col, "=" + "+".join(f"{letra}{x}" for x in raizes) if raizes else 0)
    _moeda(ws, r, 5, f"=C{r}-D{r}")
    ws[f"F{r}"] = f'=IF(C{r}=0,"",E{r}/C{r})'
    ws[f"F{r}"].number_format = _PCT
    for col in range(1, 8):
        ws.cell(r, col).font = _NEGRITO
    return _salvar(wb)


def mercado(orcamento: dict, obra: dict, dados: dict) -> bytes:
    """Oficial × mercado por insumo (a diferença é fórmula) e por serviço."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Insumos"
    topo = _cabecalho(ws, "Comparativo oficial × mercado — insumos", orcamento, obra)
    ws.cell(topo - 1, 1, f"Mediana de notas fiscais e cotações; sem elas, da pesquisa na internet. Verde até ±{dados['limite_ok']}%, "
                         f"amarelo até ±{dados['limite_atencao']}%, vermelho acima. Fonte com mais de 6 meses = desatualizada.")
    _titulos(ws, topo, [("Código", 10), ("Insumo", 70), ("Un.", 8), ("ABC", 6), ("Quantidade", 14), ("Preço oficial", 14),
                        ("Mediana de mercado", 14), ("Fontes", 8), ("Mais recente", 13), ("Diferença (%)", 12),
                        ("Situação", 22), ("Valor oficial", 16), ("Valor a mercado", 16)])
    r = topo
    primeira = r + 1
    for i in dados["insumos"]:
        r += 1
        ws.cell(r, 1, _cod(orcamento, i["codigo"]))
        ws.cell(r, 2, i["descricao"]).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(r, 3, i["unidade"])
        ws.cell(r, 4, i["faixa"])
        ws.cell(r, 5, _num(i["quantidade"])).number_format = "#,##0.0000"
        _moeda(ws, r, 6, i["preco_oficial"])
        _moeda(ws, r, 7, i["mediana"])
        ws.cell(r, 8, i["fontes"])
        ws.cell(r, 9, i["mais_recente"])
        ws[f"J{r}"] = f'=IF(OR(F{r}="",G{r}=""),"",G{r}/F{r}-1)'
        ws[f"J{r}"].number_format = _PCT
        situacao = {"ok": "dentro", "atencao": "atenção", "erro": "fora"}.get(i["estado"], "sem preço de mercado")
        ws.cell(r, 11, situacao + (" · internet" if i["indicativa"] else "") + (" · desatualizado" if i["desatualizado"] else ""))
        _moeda(ws, r, 12, f"=E{r}*F{r}")
        _moeda(ws, r, 13, f'=E{r}*IF(G{r}="",F{r},G{r})')
    r += 2
    ws.cell(r, 2, "Total (quantidade × preço, sem o truncamento das composições)").font = _NEGRITO
    if dados["insumos"]:
        _moeda(ws, r, 12, f"=SUM(L{primeira}:L{r - 2})")
        _moeda(ws, r, 13, f"=SUM(M{primeira}:M{r - 2})")

    ws = wb.create_sheet("Serviços")
    topo = _cabecalho(ws, "Comparativo oficial × mercado — serviços", orcamento, obra)
    ws.cell(topo - 1, 1, "Custo unitário recalculado pela composição com os preços de mercado (item a item truncado, como no SINAPI).")
    _titulos(ws, topo, [("Item", 9), ("Código", 10), ("Serviço", 70), ("Un.", 8), ("Quantidade", 14), ("Custo oficial", 14),
                        ("Custo a mercado", 14), ("Diferença (%)", 12), ("Total oficial", 16), ("Total a mercado", 16)])
    r = topo
    for i in dados["itens"]:
        r += 1
        ws.cell(r, 1, i["numero"])
        ws.cell(r, 2, _cod(orcamento, i["codigo"]))
        ws.cell(r, 3, i["descricao"]).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(r, 4, i["unidade"])
        ws.cell(r, 5, _num(i["quantidade"])).number_format = "#,##0.00##"
        _moeda(ws, r, 6, i["custo_oficial"])
        _moeda(ws, r, 7, i["custo_mercado"])
        ws[f"H{r}"] = f'=IF(F{r}=0,"",G{r}/F{r}-1)'
        ws[f"H{r}"].number_format = _PCT
        _moeda(ws, r, 9, i["total_oficial"])
        _moeda(ws, r, 10, i["total_mercado"])
    r += 2
    ws.cell(r, 3, "Total da obra (custo, com multiplicadores de etapa)").font = _NEGRITO
    _moeda(ws, r, 9, dados["totais"]["oficial"])
    _moeda(ws, r, 10, dados["totais"]["mercado"])
    return _salvar(wb)


def conferencia(orcamento: dict, obra: dict, dados: dict) -> bytes:
    """Custo de cada item × custo publicado pela base, com a situação e o motivo."""
    rotulos = {"confere": "confere", "arredondamento": "arredondamento", "preco_trocado": "preço trocado",
               "propria": "composição própria", "sem_referencia": "sem referência", "diverge": "diverge"}
    wb = Workbook()
    ws = wb.active
    ws.title = "Conferência"
    topo = _cabecalho(ws, "Conferência contra a base oficial", orcamento, obra)
    ws.cell(topo - 1, 1, "Resumo: " + "; ".join(f"{rotulos[s]} {n}" for s, n in dados["resumo"].items()) + (
        ". Sem divergência sem explicação." if dados["aprovado"] else ". HÁ ITENS QUE DIVERGEM SEM EXPLICAÇÃO."))
    _titulos(ws, topo, [("Item", 9), ("Código", 10), ("Descrição", 70), ("Un.", 8), ("Custo no orçamento", 16),
                        ("Custo publicado", 16), ("Diferença", 14), ("Situação", 20), ("Por quê", 80)])
    r = topo
    for l in dados["linhas"]:
        r += 1
        ws.cell(r, 1, l["numero"])
        ws.cell(r, 2, _cod(orcamento, l["codigo"]))
        ws.cell(r, 3, l["descricao"]).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(r, 4, l["unidade"])
        _moeda(ws, r, 5, l["custo"])
        _moeda(ws, r, 6, l["custo_oficial"])
        ws[f"G{r}"] = f'=IF(F{r}="","",E{r}-F{r})'
        ws[f"G{r}"].number_format = _DINHEIRO
        ws.cell(r, 8, rotulos[l["situacao"]])
        ws.cell(r, 9, l["motivo"]).alignment = Alignment(wrap_text=True, vertical="top")
    return _salvar(wb)


def _data(iso: str | None):
    from datetime import date
    return date.fromisoformat(iso) if iso else None


def cronograma(orcamento: dict, obra: dict, plano: dict, fisico: dict) -> bytes:
    """Cronograma (datas, folgas, predecessoras) e físico-financeiro de venda e de meta, com totais em fórmula."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Cronograma"
    topo = _cabecalho(ws, "Cronograma da obra — caminho crítico", orcamento, obra)
    prazo = plano["prazo"]
    if prazo:
        ws.cell(topo - 1, 1, f"Início {prazo['inicio'][8:]}/{prazo['inicio'][5:7]}/{prazo['inicio'][:4]} · término "
                             f"{prazo['termino'][8:]}/{prazo['termino'][5:7]}/{prazo['termino'][:4]} · {prazo['dias_uteis']} dias "
                             f"úteis · {prazo['dias_corridos']} dias corridos. Duração em dias de trabalho; folga em dias úteis.")
    _titulos(ws, topo, [("Item", 9), ("Tarefa", 60), ("Duração (dias)", 11), ("Início", 12), ("Término", 12),
                        ("Predecessoras", 18), ("Folga total", 10), ("Crítica", 9), ("Venda (R$)", 16), ("Meta (R$)", 16)])
    r = topo
    for t in plano["tarefas"]:
        r += 1
        ws.cell(r, 1, t["numero"])
        ws.cell(r, 2, t["nome"]).alignment = Alignment(wrap_text=True, vertical="top", indent=max(t["nivel"] - 1, 0))
        ws.cell(r, 3, t["duracao"])
        for col, campo in ((4, "inicio"), (5, "termino")):
            ws.cell(r, col, _data(t[campo])).number_format = "DD/MM/YYYY"
        ws.cell(r, 6, t["predecessoras"])
        ws.cell(r, 7, t["folga_total"])
        ws.cell(r, 8, "sim" if t["critica"] else "")
        _moeda(ws, r, 9, t["valor_venda"])
        _moeda(ws, r, 10, t["custo_meta"])
        if t["tipo"] == "resumo":
            for col in range(1, 11):
                ws.cell(r, col).font = _NEGRITO
                ws.cell(r, col).fill = _NIVEL.get(t["nivel"], _NIVEL[3])
    ws.freeze_panes = ws.cell(topo + 1, 3)

    periodos = fisico["periodos"]
    n = len(periodos)
    for visao, titulo, descricao in (("venda", "Físico-financeiro venda", "faturamento previsto ao cliente (preço de venda)"),
                                     ("meta", "Físico-financeiro meta", "desembolso previsto da HN (custo meta)")):
        ws = wb.create_sheet(titulo)
        topo = _cabecalho(ws, f"Cronograma físico-financeiro — {descricao}", orcamento, obra)
        sem = fisico["nao_programado"]
        if sem["itens"]:
            ws.cell(topo - 1, 1, f"Atenção: {sem['itens']} item(ns) do orçamento sem tarefa ficam fora desta planilha.")
        _titulos(ws, topo, [("Item", 9), ("Etapa", 44)] + [(p["rotulo"], 16) for p in periodos] + [("Total (R$)", 17)])
        r = primeira = topo + 1
        ultima_col = get_column_letter(2 + n)
        for e in fisico["etapas"]:
            ws.cell(r, 1, e["numero"])
            ws.cell(r, 2, e["nome"])
            for i, valor in enumerate(e[visao]):
                _moeda(ws, r, 3 + i, valor)
            _moeda(ws, r, 3 + n, f"=SUM(C{r}:{ultima_col}{r})" if n else 0)
            r += 1
        ultima = r - 1
        total, pct, acum, acum_pct = r + 1, r + 2, r + 3, r + 4
        col_total = get_column_letter(3 + n)
        for linha, rotulo in ((total, "Total do período"), (pct, "% do período"), (acum, "Acumulado"), (acum_pct, "% acumulado")):
            ws.cell(linha, 2, rotulo).font = _NEGRITO
        for i in range(n + 1):
            letra = get_column_letter(3 + i)
            _moeda(ws, total, 3 + i, f"=SUM({letra}{primeira}:{letra}{ultima})" if ultima >= primeira else 0)
            ws.cell(total, 3 + i).font = _NEGRITO
            if i < n:
                ws[f"{letra}{pct}"] = f'=IF(${col_total}${total}=0,"",{letra}{total}/${col_total}${total})'
                ws[f"{letra}{pct}"].number_format = _PCT
                _moeda(ws, acum, 3 + i, f"=SUM($C{total}:{letra}{total})")
                ws[f"{letra}{acum_pct}"] = f'=IF(${col_total}${total}=0,"",{letra}{acum}/${col_total}${total})'
                ws[f"{letra}{acum_pct}"].number_format = _PCT
        ws.freeze_panes = ws.cell(topo + 1, 3)
    return _salvar(wb)


def suprimentos(orcamento: dict, obra: dict, plano: dict) -> bytes:
    """Plano de suprimentos: insumos (total, pedido, saldo em fórmula), pedidos a fazer, pedidos feitos e contratações."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Insumos"
    topo = _cabecalho(ws, "Plano de suprimentos — saldo a comprar por insumo", orcamento, obra)
    ws.cell(topo - 1, 1, "Do orçamento meta e do cronograma. Já pedido é valor de entrada; saldo, % que falta e valor são fórmulas.")
    _titulos(ws, topo, [("ABC", 6), ("Código", 11), ("Insumo", 58), ("Un.", 7), ("Família", 30), ("Total previsto", 15),
                        ("Já pedido", 13), ("Saldo a comprar", 15), ("% que falta", 11), ("Preço (R$)", 12),
                        ("Valor previsto (R$)", 17), ("Próximo pedido", 14), ("Quantidade", 13)])
    r = primeira = topo + 1
    for i in plano["insumos"]:
        ws.cell(r, 1, i["faixa"])
        ws.cell(r, 2, i["codigo"])
        ws.cell(r, 3, i["descricao"]).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(r, 4, i["unidade"])
        ws.cell(r, 5, i["familia_nome"])
        ws.cell(r, 6, _num(i["total"])).number_format = "#,##0.0000"
        ws.cell(r, 7, _num(i["pedido"])).number_format = "#,##0.0000"
        ws.cell(r, 7).fill = _ENTRADA
        ws[f"H{r}"] = f"=MAX(F{r}-G{r},0)"
        ws[f"H{r}"].number_format = "#,##0.0000"
        ws[f"I{r}"] = f'=IF(F{r}=0,"",H{r}/F{r})'
        ws[f"I{r}"].number_format = _PCT
        _moeda(ws, r, 10, i["preco"])
        _moeda(ws, r, 11, f"=ROUND(F{r}*J{r},2)")
        if i["proximos"]:
            ws.cell(r, 12, _data(i["proximos"][0]["pedir_em"])).number_format = "DD/MM/YYYY"
            ws.cell(r, 13, _num(i["proximos"][0]["quantidade"])).number_format = "#,##0.0000"
        r += 1
    if r > primeira:
        ws.cell(r + 1, 3, "Total de materiais").font = _NEGRITO
        _moeda(ws, r + 1, 11, f"=SUM(K{primeira}:K{r - 1})")
        ws.cell(r + 1, 11).font = _NEGRITO
    ws.freeze_panes = ws.cell(topo + 1, 4)

    ws = wb.create_sheet("Pedidos a fazer")
    topo = _cabecalho(ws, "Plano de suprimentos — pedidos e contratações a fazer, em ordem de data", orcamento, obra)
    _titulos(ws, topo, [("Fazer até", 12), ("Tipo", 13), ("Código", 11), ("Descrição", 58), ("Quantidade", 13), ("Un.", 7),
                        ("Na obra em", 12), ("Valor (R$)", 15), ("ABC", 6)])
    r = primeira = topo + 1
    for a in plano["agenda"]:
        ws.cell(r, 1, _data(a["data"])).number_format = "DD/MM/YYYY"
        ws.cell(r, 2, "pedido" if a["tipo"] == "pedido" else "contratação")
        ws.cell(r, 3, a.get("codigo", ""))
        ws.cell(r, 4, a["descricao"] + (f" — {a['tarefa']}" if a.get("tarefa") else "")).alignment = Alignment(wrap_text=True, vertical="top")
        if a["tipo"] == "pedido":
            ws.cell(r, 5, _num(a["quantidade"])).number_format = "#,##0.0000"
            ws.cell(r, 6, a["unidade"])
            _moeda(ws, r, 8, a["valor"])
            ws.cell(r, 9, a["faixa"])
        ws.cell(r, 7, _data(a["na_obra"])).number_format = "DD/MM/YYYY"
        r += 1
    if r > primeira:
        ws.cell(r + 1, 4, "Total dos pedidos a fazer").font = _NEGRITO
        _moeda(ws, r + 1, 8, f"=SUM(H{primeira}:H{r - 1})")
        ws.cell(r + 1, 8).font = _NEGRITO
    ws.freeze_panes = ws.cell(topo + 1, 1)

    ws = wb.create_sheet("Pedidos feitos")
    topo = _cabecalho(ws, "Plano de suprimentos — pedidos já feitos", orcamento, obra)
    _titulos(ws, topo, [("Data", 12), ("Código", 11), ("Insumo", 58), ("Quantidade", 13), ("Un.", 7), ("Fornecedor", 30),
                        ("Observação", 40)])
    r = topo + 1
    for i in plano["insumos"]:
        for f in i["feitos"]:
            ws.cell(r, 1, _data(f["data"])).number_format = "DD/MM/YYYY"
            ws.cell(r, 2, i["codigo"])
            ws.cell(r, 3, i["descricao"])
            ws.cell(r, 4, _num(f["quantidade"])).number_format = "#,##0.0000"
            ws.cell(r, 5, i["unidade"])
            ws.cell(r, 6, f["fornecedor"])
            ws.cell(r, 7, f["observacao"])
            r += 1

    ws = wb.create_sheet("Contratações")
    topo = _cabecalho(ws, "Plano de suprimentos — contratações", orcamento, obra)
    ws.cell(topo - 1, 1, "Contratar em = início da tarefa − antecedência − prazo de fabricação ou mobilização (dias corridos).")
    _titulos(ws, topo, [("Serviço ou empreiteiro", 44), ("Tarefa", 44), ("Início da tarefa", 14), ("Antecedência (dias)", 12),
                        ("Prazo (dias)", 10), ("Contratar em", 14), ("Situação", 14), ("Fornecedor", 30)])
    r = topo + 1
    for c in plano["contratacoes"]:
        ws.cell(r, 1, c["servico"])
        ws.cell(r, 2, c["tarefa"] or "tarefa excluída")
        ws.cell(r, 3, _data(c["inicio"])).number_format = "DD/MM/YYYY"
        ws.cell(r, 4, c["antecedencia"]).fill = _ENTRADA
        ws.cell(r, 5, c["prazo"]).fill = _ENTRADA
        if c["inicio"]:
            ws[f"F{r}"] = f"=C{r}-D{r}-E{r}"
            ws[f"F{r}"].number_format = "DD/MM/YYYY"
        ws.cell(r, 7, "contratado" if c["situacao"] == "contratado" else "a contratar")
        ws.cell(r, 8, c["fornecedor"])
        r += 1
    return _salvar(wb)


def contexto(pacote: dict) -> bytes:
    """Cópia para leitura humana do pacote `contexto_obra` (o que o assistente recebe em JSON)."""
    c = pacote["conteudo"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Obra"
    ws["A1"] = f"HN OBRA · contexto da obra para o assistente · {pacote['obra']['nome']}"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = f"Gerado em {pacote['gerado_em']} · pacote {pacote['formato']} versão {pacote['versao']}"
    linha = 4
    for campo, valor in c["obra"].items():
        ws.cell(linha, 1, campo).font = _NEGRITO
        ws.cell(linha, 2, valor)
        linha += 1
    for tipo in ("venda", "meta"):
        orc = c.get(f"orcamento_{tipo}")
        if not orc:
            continue
        for campo, valor in orc["totais"].items():
            ws.cell(linha, 1, f"{tipo} · {campo}").font = _NEGRITO
            ws.cell(linha, 2, valor)
            linha += 1
        aba = wb.create_sheet(f"Orçamento {tipo}")
        _titulos(aba, 1, [("Item", 9), ("Descrição", 60), ("Código", 11), ("Un.", 7), ("Quantidade", 13),
                          ("Custo unitário", 14), ("Custo total", 15), ("Preço total", 15), ("Memória", 50)])
        for n, l in enumerate(orc["linhas"], 2):
            aba.cell(n, 1, l["numero"])
            aba.cell(n, 2, l["descricao"])
            if l["tipo"] == "item":
                aba.cell(n, 3, l["codigo"])
                aba.cell(n, 4, l["unidade"])
                aba.cell(n, 5, _num(l["quantidade"]))
                _moeda(aba, n, 6, l["custo_unitario"])
                aba.cell(n, 9, l["memoria"])
            else:
                aba.cell(n, 2).font = _NEGRITO
            _moeda(aba, n, 7, l["custo_total"])
            _moeda(aba, n, 8, l["preco_total"])
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 40
    aba = wb.create_sheet("Cronograma")
    _titulos(aba, 1, [("Item", 9), ("Tarefa", 60), ("Dias", 8), ("Início", 12), ("Término", 12), ("Predecessoras", 18),
                      ("Folga", 8), ("Crítica", 9)])
    for n, t in enumerate(c["cronograma"]["tarefas"], 2):
        for col, valor in enumerate((t["numero"], t["nome"], t["duracao"], _data(t["inicio"]), _data(t["termino"]),
                                     t["predecessoras"], t["folga_total"], "sim" if t["critica"] else ""), 1):
            aba.cell(n, col, valor)
        for col in (4, 5):
            aba.cell(n, col).number_format = "DD/MM/YYYY"
    aba = wb.create_sheet("Suprimentos")
    _titulos(aba, 1, [("ABC", 6), ("Código", 11), ("Insumo", 58), ("Un.", 7), ("Total", 14), ("Já pedido", 13), ("Saldo", 14),
                      ("% falta", 9), ("Próximo pedido", 14)])
    for n, i in enumerate(c["suprimentos"]["insumos"], 2):
        for col, valor in enumerate((i["faixa"], i["codigo"], i["descricao"], i["unidade"], _num(i["total"]), _num(i["pedido"]),
                                     _num(i["saldo"]), _num(i["pct_falta"]),
                                     _data(i["proximos"][0]["pedir_em"]) if i["proximos"] else None), 1):
            aba.cell(n, col, valor)
        aba.cell(n, 9).number_format = "DD/MM/YYYY"
    return _salvar(wb)
