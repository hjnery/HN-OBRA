"""Planilha orçamentária de terceiros (licitação, orçamento anterior) lida linha a linha.

Regra pura, sem banco: recebe as células já lidas do Excel ou do CSV e o mapa das colunas (qual coluna é a
descrição, a unidade, a quantidade...). Linha com unidade é item; sem unidade e com descrição é etapa (ou subetapa,
pela numeração do item); linha de total é ignorada e listada. Item com número ilegível vira erro: nada some calado.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from hnobra.nucleo import codigos
from hnobra.nucleo.dinheiro import Modo, arredondar, para_decimal

CAMPOS = ("item", "codigo", "base", "descricao", "unidade", "quantidade", "preco_unitario")
ROTULOS = {"item": "Item", "codigo": "Código", "base": "Base (banco)", "descricao": "Descrição", "unidade": "Unidade",
           "quantidade": "Quantidade", "preco_unitario": "Preço unitário"}
# palavras do cabeçalho que indicam cada coluna (sem acento, maiúsculas); a primeira coluna que casar fica
_PISTAS = {
    "item": ("ITEM",),
    "codigo": ("CODIGO", "COD.", "COD"),
    "base": ("BANCO", "BASE", "FONTE", "REFERENCIA"),
    "descricao": ("DESCRICAO", "DISCRIMINACAO", "ESPECIFICACAO", "SERVICO"),
    "unidade": ("UNIDADE", "UND", "UNID", "UN."),
    "quantidade": ("QUANTIDADE", "QUANT", "QTDE", "QTD"),
    "preco_unitario": ("PRECO UNIT", "VALOR UNIT", "CUSTO UNIT", "P. UNIT", "UNITARIO", "UNIT"),
}
_TOTAL = re.compile(r"^(SUB)?TOTA(L|IS)\b|^VALOR TOTAL|^BDI\b|^TOTAL\b")


@dataclass
class ItemPlanilha:
    linha: int          # linha na planilha, contando do 1 (como o Excel mostra)
    item: str
    codigo: str
    base: str
    descricao: str
    unidade: str
    quantidade: Decimal
    preco_unitario: Decimal | None
    etapa: str
    subetapa: str

    @property
    def total(self) -> Decimal | None:
        if self.preco_unitario is None:
            return None
        return arredondar(self.quantidade * self.preco_unitario, 2, Modo.ARREDONDAR)


@dataclass
class EtapaPlanilha:
    linha: int
    item: str
    descricao: str


@dataclass
class Leitura:
    itens: list[ItemPlanilha] = field(default_factory=list)
    etapas: list[EtapaPlanilha] = field(default_factory=list)
    ignoradas: list[int] = field(default_factory=list)
    erros: list[str] = field(default_factory=list)

    @property
    def total(self) -> Decimal:
        return sum((i.total for i in self.itens if i.total is not None), Decimal("0.00"))


def _simples(valor) -> str:
    texto = "" if valor is None else str(valor)
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(texto.upper().split())


def texto(valor) -> str:
    """Célula como texto: número inteiro sem “.0”, o resto como veio."""
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return str(valor).strip()


def numero(valor) -> Decimal:
    """Número da célula: aceita 1234.5, “1.234,50”, “R$ 812,30”. ValueError se não for número."""
    if isinstance(valor, bool):
        raise ValueError
    if isinstance(valor, float):
        valor = repr(valor)  # o Excel guarda em binário; repr dá o número mais curto que o representa
    if isinstance(valor, str):
        valor = valor.replace("R$", "").replace("\u00a0", "").replace(" ", "").strip()
        if not valor:
            raise ValueError
    try:
        d = para_decimal(valor)
    except (InvalidOperation, ValueError, TypeError) as erro:
        raise ValueError from erro
    if not d.is_finite():
        raise ValueError
    return d


def sugerir_mapa(linhas: list[list], procurar: int = 40) -> tuple[dict[str, int], int]:
    """Acha a linha do cabeçalho (a primeira com 3 ou mais pistas) e sugere o mapa. Sem cabeçalho: ({}, 0)."""
    for n, linha in enumerate(linhas[:procurar]):
        mapa: dict[str, int] = {}
        for campo, pistas in _PISTAS.items():
            for col, celula in enumerate(linha):
                c = _simples(celula)
                if c and col not in mapa.values() and any(c == p or c.startswith(p) or f" {p}" in f" {c}" for p in pistas):
                    mapa[campo] = col
                    break
        if len(mapa) >= 3 and "descricao" in mapa:
            return mapa, n + 1
    return {}, 0


def interpretar(linhas: list[list], mapa: dict[str, int], inicio: int) -> Leitura:
    if "descricao" not in mapa or "unidade" not in mapa or "quantidade" not in mapa:
        raise ValueError("indique ao menos as colunas de descrição, unidade e quantidade")

    def celula(linha: list, campo: str):
        col = mapa.get(campo)
        return linha[col] if col is not None and col < len(linha) else None

    r = Leitura()
    etapa = subetapa = ""
    for n, linha in enumerate(linhas[inicio:], start=inicio + 1):
        descricao = texto(celula(linha, "descricao"))
        unidade = texto(celula(linha, "unidade"))
        item = texto(celula(linha, "item"))
        if not descricao and not unidade:
            if any(texto(c) for c in linha):
                r.ignoradas.append(n)
            continue
        if _TOTAL.match(_simples(descricao)) and not unidade:
            r.ignoradas.append(n)
            continue
        if not unidade:
            nivel = item.rstrip(".").count(".") if item else 0
            if nivel == 0:
                etapa, subetapa = descricao, ""
            else:
                subetapa = descricao
            r.etapas.append(EtapaPlanilha(n, item, descricao))
            continue
        bruto = celula(linha, "quantidade")
        try:
            quantidade = numero(bruto)
        except ValueError:
            r.erros.append(f"linha {n}: quantidade “{texto(bruto)}” não é número")
            continue
        preco = None
        if "preco_unitario" in mapa:
            bruto = celula(linha, "preco_unitario")
            if texto(bruto):
                try:
                    preco = numero(bruto)
                except ValueError:
                    r.erros.append(f"linha {n}: preço unitário “{texto(bruto)}” não é número")
                    continue
        r.itens.append(ItemPlanilha(n, item, texto(celula(linha, "codigo")), texto(celula(linha, "base")), descricao,
                                    unidade, quantidade, preco, etapa or "SEM ETAPA", subetapa))
    return r


def codigo_da_base(codigo: str, base_da_linha: str, base_da_obra: str) -> int | None:
    """Código da linha como a base da obra guarda; None quando é de outra base ou composição própria."""
    base_linha = _simples(base_da_linha)
    cod = _simples(codigo)
    if base_linha and base_da_obra.upper() not in base_linha:
        return None
    m = re.match(rf"^(?:{base_da_obra.upper()}\s*[-:]?\s*)?(.+)$", cod)
    cod = m.group(1).strip() if m else cod
    if re.fullmatch(r"\d+\.0+", cod):
        cod = cod.split(".")[0]
    return codigos.numero(base_da_obra.upper(), cod) if cod else None
