"""Importador do SINAPI — layout dos relatórios mensais a partir de 2025 (formato XLSX).

O pacote da Caixa traz quatro planilhas:
  SINAPI_Referência_AAAA_MM.xlsx            insumos, custos de composições e analítico (27 UF)
  SINAPI_mao_de_obra_AAAA_MM.xlsx           % de mão de obra nas composições
  SINAPI_familias_e_coeficientes_AAAA_MM.xlsx
  SINAPI_Manutenções_AAAA_MM.xlsx

Regra: se o layout não for exatamente o esperado, o importador para com LayoutDesconhecido.
Nunca há importação parcial silenciosa.
"""

from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

import openpyxl

LAYOUT = "sinapi-xlsx-2025"
UFS = ("AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT", "PA", "PB", "PE",
       "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO")

# regime -> (aba de insumos, aba de composições, aba de mão de obra)
REGIMES = {
    "SD": ("ISD", "CSD", "SEM Desoneração"),  # encargos sociais sem desoneração
    "CD": ("ICD", "CCD", "COM Desoneração"),  # encargos sociais com desoneração
    "SE": ("ISE", "CSE", None),  # sem encargos sociais
}
_LINHA_CABECALHO = 10  # linha (1-based) dos títulos de coluna nas abas de insumos, custos e analítico


class LayoutDesconhecido(Exception):
    """O arquivo não tem o layout esperado. Mensagem diz onde e o que diverge."""


@dataclass
class PacoteSinapi:
    mes: str  # "AAAA-MM"
    emissao: str
    ufs: tuple[str, ...]
    insumos: dict[int, tuple[str, str, str]] = field(default_factory=dict)  # cod -> (classificação, descrição, unidade)
    # (UF, regime) -> código -> (preço efetivo, origem C/CR, atribuído de SP?)
    # Regra da Caixa: insumo sem preço coletado na UF usa o preço de São Paulo (%AS nas composições).
    precos: dict[tuple[str, str], dict[int, tuple[Decimal | None, str, bool]]] = field(default_factory=dict)
    composicoes: dict[int, tuple[str, str, str, str]] = field(default_factory=dict)  # cod -> (grupo, descr., un., situação)
    custos: dict[tuple[str, str], dict[int, tuple[Decimal | None, Decimal]]] = field(default_factory=dict)
    itens: list[tuple[int, str, int, Decimal, str]] = field(default_factory=list)  # (comp, tipo, cod item, coef, situação)
    mao_de_obra: dict[tuple[str, str], dict[int, Decimal]] = field(default_factory=dict)
    familias: list[tuple[int, int, str, dict[str, Decimal]]] = field(default_factory=list)  # (família, insumo, categoria, coef/UF)
    manutencoes: list[tuple[str, str, int, str, str]] = field(default_factory=list)  # (ref., tipo, código, descr., manutenção)


# ---------------------------------------------------------------- utilidades

def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)).lower()


def _dec(valor) -> Decimal | None:
    if valor is None:
        return None
    if isinstance(valor, str):
        valor = valor.strip()
        if valor in ("", "-"):
            return None
    try:
        return Decimal(str(valor))
    except InvalidOperation as erro:
        raise LayoutDesconhecido(f"valor numérico inválido: {valor!r}") from erro


_RE_HYPERLINK = re.compile(r",\s*(\d+)\s*\)\s*$")


def _codigo(valor) -> int:
    """Código pode vir como número ou como fórmula HYPERLINK(...; código)."""
    if isinstance(valor, int):
        return valor
    if isinstance(valor, float) and valor.is_integer():
        return int(valor)
    texto = str(valor).strip()
    if texto.isdigit():
        return int(texto)
    achado = _RE_HYPERLINK.search(texto)
    if achado:
        return int(achado.group(1))
    raise LayoutDesconhecido(f"código não reconhecido: {valor!r}")


def _titulo(valor) -> str:
    return _sem_acento(" ".join(str(valor or "").split()))


def _exigir(condicao: bool, onde: str, esperado: str, achado) -> None:
    if not condicao:
        raise LayoutDesconhecido(f"{onde}: esperado {esperado}, encontrado {achado!r}")


# ---------------------------------------------------------------- arquivos do pacote

_PREFIXOS = {
    "referencia": "sinapi_referencia_",
    "mao_de_obra": "sinapi_mao_de_obra_",
    "familias": "sinapi_familias_e_coeficientes_",
    "manutencoes": "sinapi_manutenc",
}


def _nome_normalizado(nome: str) -> str:
    # o ZIP da Caixa grava acentos como "#U00e7"; converte antes de comparar
    nome = re.sub(r"#U([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), Path(nome).name)
    return _sem_acento(nome)


def localizar_arquivos(origem: Path) -> dict[str, bytes]:
    """Lê o pacote (ZIP ou pasta) e devolve o conteúdo das quatro planilhas, por papel."""
    origem = Path(origem)
    arquivos: dict[str, bytes] = {}
    if origem.is_dir():
        candidatos = [(p.name, p.read_bytes) for p in origem.iterdir() if p.suffix.lower() == ".xlsx"]
    elif zipfile.is_zipfile(origem):
        zf = zipfile.ZipFile(origem)
        candidatos = [(n, (lambda n=n: zf.read(n))) for n in zf.namelist() if n.lower().endswith(".xlsx")]
    else:
        raise LayoutDesconhecido(f"{origem.name}: não é ZIP nem pasta")
    for nome, ler in candidatos:
        normal = _nome_normalizado(nome)
        for papel, prefixo in _PREFIXOS.items():
            if normal.startswith(prefixo):
                arquivos[papel] = ler()
    faltando = [p for p in _PREFIXOS if p not in arquivos]
    if faltando:
        raise LayoutDesconhecido(f"pacote incompleto, faltam: {', '.join(faltando)}")
    return arquivos


# ---------------------------------------------------------------- leitura

def _abrir(conteudo: bytes):
    return openpyxl.load_workbook(io.BytesIO(conteudo), read_only=True, data_only=False)


def _mes_referencia(ws) -> tuple[str, str]:
    linhas = list(ws.iter_rows(min_row=3, max_row=4, max_col=2, values_only=True))
    _exigir(_titulo(linhas[0][0]).startswith("mes de referencia"), f"{ws.title}!A3", "'Mês de Referência:'", linhas[0][0])
    mes = str(linhas[0][1]).strip()
    _exigir(re.fullmatch(r"\d{2}/\d{4}", mes) is not None, f"{ws.title}!B3", "MM/AAAA", mes)
    return f"{mes[3:]}-{mes[:2]}", str(linhas[1][1]).strip()


def _colunas_uf_insumos(ws) -> dict[str, int]:
    cab = next(ws.iter_rows(min_row=_LINHA_CABECALHO, max_row=_LINHA_CABECALHO, values_only=True))
    esperado = ["classificacao", "codigo do insumo", "descricao do insumo", "unidade", "origem de preco"]
    _exigir([_titulo(c) for c in cab[:5]] == esperado, f"{ws.title}!linha {_LINHA_CABECALHO}", esperado, cab[:5])
    cols = {str(c).strip(): i for i, c in enumerate(cab) if str(c).strip() in UFS}
    _exigir(len(cols) == 27, f"{ws.title}!linha {_LINHA_CABECALHO}", "27 colunas de UF", len(cols))
    return cols


def _colunas_uf_custos(ws) -> dict[str, int]:
    linha_uf, cab = list(ws.iter_rows(min_row=_LINHA_CABECALHO - 1, max_row=_LINHA_CABECALHO, values_only=True))
    esperado = ["grupo", "codigo da composicao", "descricao", "unidade"]
    _exigir([_titulo(c) for c in cab[:4]] == esperado, f"{ws.title}!linha {_LINHA_CABECALHO}", esperado, cab[:4])
    cols = {str(c).strip(): i for i, c in enumerate(linha_uf) if str(c).strip() in UFS}
    _exigir(len(cols) == 27, f"{ws.title}!linha {_LINHA_CABECALHO - 1}", "27 colunas de UF", len(cols))
    for uf, i in cols.items():
        _exigir(_titulo(cab[i]) == "custo (r$)" and _titulo(cab[i + 1]) == "%as", f"{ws.title} {uf}",
                "'Custo (R$)' e '%AS'", (cab[i], cab[i + 1]))
    return cols


def ler_pacote(origem: Path, ufs: tuple[str, ...] = ("PI",)) -> PacoteSinapi:
    for uf in ufs:
        if uf not in UFS:
            raise ValueError(f"UF inválida: {uf}")
    arquivos = localizar_arquivos(origem)
    wb = _abrir(arquivos["referencia"])
    for aba in ("ISD", "ICD", "ISE", "CSD", "CCD", "CSE", "Analítico"):
        _exigir(aba in wb.sheetnames, "SINAPI_Referência", f"aba {aba}", wb.sheetnames)

    mes, emissao = _mes_referencia(wb["ISD"])
    pacote = PacoteSinapi(mes=mes, emissao=emissao, ufs=tuple(ufs))

    for regime, (aba_ins, aba_cus, _) in REGIMES.items():
        ws = wb[aba_ins]
        _exigir(_mes_referencia(ws)[0] == mes, aba_ins, f"mês {mes}", _mes_referencia(ws)[0])
        cols = _colunas_uf_insumos(ws)
        precos = {uf: {} for uf in ufs}
        for r in ws.iter_rows(min_row=_LINHA_CABECALHO + 1, values_only=True):
            if r[1] is None:
                continue
            cod = _codigo(r[1])
            pacote.insumos.setdefault(cod, (str(r[0] or "").strip(), str(r[2]).strip(), str(r[3]).strip()))
            preco_sp = _dec(r[cols["SP"]])
            for uf in ufs:
                preco = _dec(r[cols[uf]])
                if preco is None and preco_sp is not None:
                    precos[uf][cod] = (preco_sp, str(r[4] or "").strip(), True)
                else:
                    precos[uf][cod] = (preco, str(r[4] or "").strip(), False)
        for uf in ufs:
            pacote.precos[(uf, regime)] = precos[uf]

        ws = wb[aba_cus]
        _exigir(_mes_referencia(ws)[0] == mes, aba_cus, f"mês {mes}", _mes_referencia(ws)[0])
        cols = _colunas_uf_custos(ws)
        custos = {uf: {} for uf in ufs}
        for r in ws.iter_rows(min_row=_LINHA_CABECALHO + 1, values_only=True):
            if r[1] is None:
                continue
            cod = _codigo(r[1])
            for uf in ufs:
                i = cols[uf]
                custos[uf][cod] = (_dec(r[i]), _dec(r[i + 1]) or Decimal("0"))
        for uf in ufs:
            pacote.custos[(uf, regime)] = custos[uf]

    ws = wb["Analítico"]
    cab = next(ws.iter_rows(min_row=_LINHA_CABECALHO, max_row=_LINHA_CABECALHO, values_only=True))
    esperado = ["grupo", "codigo da composicao", "tipo item", "codigo do item", "descricao", "unidade",
                "coeficiente", "situacao"]
    _exigir([_titulo(c) for c in cab[:8]] == esperado, f"Analítico!linha {_LINHA_CABECALHO}", esperado, cab[:8])
    for r in ws.iter_rows(min_row=_LINHA_CABECALHO + 1, values_only=True):
        if r[1] is None:
            continue
        comp = _codigo(r[1])
        if r[2] is None:  # linha da própria composição
            pacote.composicoes[comp] = (str(r[0]).strip(), str(r[4]).strip(), str(r[5]).strip(), str(r[7]).strip())
            continue
        tipo = str(r[2]).strip().upper()
        _exigir(tipo in ("INSUMO", "COMPOSICAO"), "Analítico, Tipo Item", "INSUMO ou COMPOSICAO", tipo)
        coef = _dec(r[6])
        _exigir(coef is not None, f"Analítico, composição {comp}", "coeficiente", r[6])
        pacote.itens.append((comp, tipo, _codigo(r[3]), coef, str(r[7]).strip()))
    wb.close()

    wb = _abrir(arquivos["mao_de_obra"])
    for regime, (_, _, aba) in REGIMES.items():
        if aba is None:
            continue
        _exigir(aba in wb.sheetnames, "SINAPI_mao_de_obra", f"aba {aba}", wb.sheetnames)
        ws = wb[aba]
        cab = next(ws.iter_rows(min_row=6, max_row=6, values_only=True))
        _exigir(_titulo(cab[1]) == "codigo da composicao", f"{aba}!B6", "'Código da Composição'", cab[1])
        cols = {str(c).strip(): i for i, c in enumerate(cab) if str(c).strip() in UFS}
        _exigir(len(cols) == 27, f"{aba}!linha 6", "27 colunas de UF", len(cols))
        por_uf = {uf: {} for uf in ufs}
        for r in ws.iter_rows(min_row=7, values_only=True):
            if r[1] is None:
                continue
            cod = _codigo(r[1])
            for uf in ufs:
                valor = _dec(r[cols[uf]])
                if valor is not None:
                    por_uf[uf][cod] = valor
        for uf in ufs:
            pacote.mao_de_obra[(uf, regime)] = por_uf[uf]
    wb.close()

    wb = _abrir(arquivos["familias"])
    ws = wb.worksheets[0]
    cab = next(ws.iter_rows(min_row=6, max_row=6, values_only=True))
    esperado = ["codigo da familia", "codigo do insumo", "descricao do insumo", "unidade", "categoria"]
    _exigir([_titulo(c) for c in cab[:5]] == esperado, "Famílias!linha 6", esperado, cab[:5])
    cols = {str(c).strip(): i for i, c in enumerate(cab) if str(c).strip() in UFS}
    for r in ws.iter_rows(min_row=7, values_only=True):
        if r[0] is None or r[1] is None:
            continue
        coefs = {uf: _dec(r[cols[uf]]) for uf in ufs if _dec(r[cols[uf]]) is not None}
        pacote.familias.append((_codigo(r[0]), _codigo(r[1]), str(r[4]).strip(), coefs))
    wb.close()

    wb = _abrir(arquivos["manutencoes"])
    ws = wb.worksheets[0]
    cab = next(ws.iter_rows(min_row=6, max_row=6, values_only=True))
    esperado = ["referencia", "tipo", "codigo", "descricao", "manutencao"]
    _exigir([_titulo(c) for c in cab[:5]] == esperado, "Manutenções!linha 6", esperado, cab[:5])
    for r in ws.iter_rows(min_row=7, values_only=True):
        if r[2] is None:
            continue
        ref = r[0].strftime("%Y-%m") if hasattr(r[0], "strftime") else str(r[0])
        pacote.manutencoes.append((ref, str(r[1]).strip(), _codigo(r[2]), str(r[3]).strip(), str(r[4]).strip()))
    wb.close()
    return pacote
