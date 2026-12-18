"""Outras bases de preços (ORSE, SEINFRA, SETOP, SBC, TCPO, base de outra construtora…) pela planilha no modelo HN.

Cada base publica num formato próprio; em vez de um importador por layout, o programa lê uma planilha única, que o
usuário monta a partir da base (copiar e colar as colunas). O modelo (`modelo()`) tem quatro abas:

  Base          Base | Mês | UF | Regime (uma linha por campo: nome na coluna A, valor na B)
  Insumos       Código | Descrição | Unidade | Classe (Material, Mão de obra ou Equipamento) | Preço
  Composições   Código | Descrição | Unidade | Grupo | Custo (o custo publicado, opcional: se vier, é conferido)
  Itens         Composição | Tipo (Insumo ou Composição) | Item | Coeficiente

O custo de cada composição é coeficiente × preço, descendo pelas auxiliares, item a item truncado em 2 casas (a regra
do SINAPI). Se a planilha traz o custo publicado e ele difere do calculado em mais de 1%, a importação é recusada
(coeficiente ou preço errado na cópia); diferença menor (arredondamento da base) fica com o custo publicado.

Código com letra (SEINFRA "C0054", SETOP "ED-50263") é guardado pelo número; dois códigos que dão o mesmo número na
mesma aba são erro. Regra: se o layout não for exatamente o esperado, LayoutDesconhecido — nunca importação parcial.
"""

from __future__ import annotations

import io
import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

import openpyxl

from hnobra.nucleo.composicao import REGRA_SINAPI, ItemArvore, custo_em_arvore

LAYOUT = "planilha-hn-1"
CABECALHOS = {
    "Insumos": ("Código", "Descrição", "Unidade", "Classe", "Preço"),
    "Composições": ("Código", "Descrição", "Unidade", "Grupo", "Custo"),
    "Itens": ("Composição", "Tipo", "Item", "Coeficiente"),
}
CLASSES = {"material": "MATERIAL", "mao de obra": "MAO DE OBRA", "equipamento": "EQUIPAMENTO"}
_CLASSE_CUSTO = {"MATERIAL": "material", "MAO DE OBRA": "mao_obra", "EQUIPAMENTO": "equipamento"}
TIPOS = {"insumo": "INSUMO", "composicao": "COMPOSICAO"}
REGIMES = ("SD", "CD")
RESERVADAS = ("SINAPI", "SICRO")  # têm importador próprio, com a conferência da base inteira
UFS = ("AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT", "PA", "PB", "PE",
       "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO")
TOLERANCIA = Decimal("0.01")  # 1%: acima disso o custo publicado não bate com a planilha copiada


class LayoutDesconhecido(Exception):
    """A planilha não segue o modelo HN. A mensagem diz a aba, a linha e o que diverge."""


@dataclass
class PacotePlanilha:
    base: str
    mes: str
    uf: str
    regime: str
    insumos: dict[int, tuple[str, str, str]] = field(default_factory=dict)  # código -> (classificação, descrição, unidade)
    composicoes: dict[int, tuple[str | None, str, str]] = field(default_factory=dict)  # código -> (grupo, descrição, unidade)
    itens: list[tuple[int, str, int, Decimal]] = field(default_factory=list)  # (composição, tipo, item, coeficiente)
    precos: dict[int, Decimal | None] = field(default_factory=dict)
    custos: dict[int, Decimal | None] = field(default_factory=dict)  # custo que vale (publicado ou calculado)
    calculados: dict[int, Decimal | None] = field(default_factory=dict)
    conferidas: int = 0  # composições com custo publicado que bateu com o calculado
    texto: dict[tuple[str, int], str] = field(default_factory=dict)  # código como veio na planilha, para as mensagens


def _norm(valor) -> str:
    texto = unicodedata.normalize("NFKD", str(valor or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", texto).strip().lower()


def _dec(valor, onde: str, campo: str, vazio_ok: bool = False) -> Decimal | None:
    if valor is None or str(valor).strip() == "":
        if vazio_ok:
            return None
        raise LayoutDesconhecido(f"{onde}: {campo} vazio")
    if isinstance(valor, (int, float)):
        return Decimal(str(valor))
    texto = str(valor).strip().replace("R$", "").strip()
    if "," in texto:  # 1.234,56 (formato brasileiro)
        texto = texto.replace(".", "").replace(",", ".")
    try:
        return Decimal(texto)
    except InvalidOperation:
        raise LayoutDesconhecido(f"{onde}: {campo} “{valor}” não é número") from None


def _codigo(valor, onde: str) -> int:
    texto = str(valor if valor is not None else "").strip()
    if isinstance(valor, float) and valor.is_integer():
        texto = str(int(valor))
    m = re.fullmatch(r"[A-Za-z]{0,4}[-. ]?(\d+)", texto)
    if not m:
        raise LayoutDesconhecido(f"{onde}: código “{texto}” — use números, com ou sem letras na frente (ex.: 1234, C0054)")
    return int(m.group(1))


def _aba(wb, nome: str):
    por_nome = {_norm(n): n for n in wb.sheetnames}
    if _norm(nome) not in por_nome:
        raise LayoutDesconhecido(f"falta a aba “{nome}” (abas do modelo: Base, Insumos, Composições, Itens)")
    return wb[por_nome[_norm(nome)]]


def _linhas(wb, nome: str):
    ws = _aba(wb, nome)
    linhas = ws.iter_rows(values_only=True)
    cabecalho = next(linhas, None) or ()
    esperado = CABECALHOS[nome]
    achado = tuple(_norm(c) for c in cabecalho[:len(esperado)])
    if achado != tuple(_norm(c) for c in esperado):
        raise LayoutDesconhecido(f"aba {nome}: os títulos da linha 1 devem ser {' | '.join(esperado)}; "
                                 f"vieram {' | '.join(str(c or '') for c in cabecalho[:len(esperado)])}")
    for numero, linha in enumerate(linhas, start=2):
        valores = tuple(linha[:len(esperado)]) + (None,) * (len(esperado) - len(linha[:len(esperado)]))
        if all(v is None or str(v).strip() == "" for v in valores):
            continue
        yield f"aba {nome}, linha {numero}", valores


def _cabecalho_base(wb) -> tuple[str, str, str, str]:
    campos = {}
    for linha in _aba(wb, "Base").iter_rows(values_only=True):
        if linha and linha[0] is not None:
            campos[_norm(linha[0])] = str(linha[1] if len(linha) > 1 and linha[1] is not None else "").strip()
    for campo in ("Base", "Mês", "UF", "Regime"):
        if not campos.get(_norm(campo)):
            raise LayoutDesconhecido(f"aba Base: falta a linha “{campo}” (nome na coluna A, valor na coluna B)")
    base = campos["base"].upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9-]{1,15}", base):
        raise LayoutDesconhecido(f"aba Base: nome da base “{campos['base']}” — use só letras e números (ex.: ORSE, SEINFRA)")
    if base in RESERVADAS:
        raise LayoutDesconhecido(f"aba Base: o {base} tem importador próprio (pacote oficial completo, conferido); "
                                 "importe-o em Bases de preços")
    mes = campos["mes"]
    if re.fullmatch(r"\d{2}/\d{4}", mes):
        mes = f"{mes[3:]}-{mes[:2]}"
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", mes[:7]):
        raise LayoutDesconhecido(f"aba Base: mês “{campos['mes']}” — use AAAA-MM (ex.: 2026-10) ou MM/AAAA")
    uf = campos["uf"].upper()
    if uf not in UFS:
        raise LayoutDesconhecido(f"aba Base: UF “{campos['uf']}” inválida")
    regime = campos["regime"].upper()
    if regime not in REGIMES:
        raise LayoutDesconhecido(f"aba Base: Regime “{campos['regime']}” — use SD (sem desoneração) ou CD (com desoneração)")
    return base, mes[:7], uf, regime


def ler(conteudo: bytes) -> PacotePlanilha:
    """Lê e confere a planilha inteira. Qualquer erro: LayoutDesconhecido, sem nada gravado."""
    try:
        wb = openpyxl.load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
    except Exception as e:  # noqa: BLE001 — arquivo que não é xlsx
        raise LayoutDesconhecido(f"o arquivo não é uma planilha Excel (.xlsx): {e}") from None
    p = PacotePlanilha(*_cabecalho_base(wb))

    for onde, (cod, desc, un, classe, preco) in _linhas(wb, "Insumos"):
        codigo = _codigo(cod, onde)
        if codigo in p.insumos:
            raise LayoutDesconhecido(f"{onde}: código {cod} repetido (já usado por {p.texto[('INSUMO', codigo)]})")
        if _norm(classe) not in CLASSES:
            raise LayoutDesconhecido(f"{onde}: Classe “{classe}” — use Material, Mão de obra ou Equipamento")
        if not str(desc or "").strip() or not str(un or "").strip():
            raise LayoutDesconhecido(f"{onde}: descrição e unidade são obrigatórias")
        valor = _dec(preco, onde, "Preço", vazio_ok=True)
        if valor is not None and valor < 0:
            raise LayoutDesconhecido(f"{onde}: preço negativo")
        p.insumos[codigo] = (CLASSES[_norm(classe)], str(desc).strip(), str(un).strip().upper())
        p.precos[codigo] = valor
        p.texto[("INSUMO", codigo)] = str(cod).strip()

    publicados: dict[int, Decimal | None] = {}
    for onde, (cod, desc, un, grupo, custo) in _linhas(wb, "Composições"):
        codigo = _codigo(cod, onde)
        if codigo in p.composicoes:
            raise LayoutDesconhecido(f"{onde}: código {cod} repetido (já usado por {p.texto[('COMPOSICAO', codigo)]})")
        if not str(desc or "").strip() or not str(un or "").strip():
            raise LayoutDesconhecido(f"{onde}: descrição e unidade são obrigatórias")
        p.composicoes[codigo] = (str(grupo).strip() if grupo else None, str(desc).strip(), str(un).strip().upper())
        publicados[codigo] = _dec(custo, onde, "Custo", vazio_ok=True)
        p.texto[("COMPOSICAO", codigo)] = str(cod).strip()
    if not p.composicoes:
        raise LayoutDesconhecido("aba Composições: nenhuma composição")

    por_comp: dict[int, list[ItemArvore]] = {}
    for onde, (comp, tipo, item, coef) in _linhas(wb, "Itens"):
        c = _codigo(comp, onde)
        if c not in p.composicoes:
            raise LayoutDesconhecido(f"{onde}: composição {comp} não está na aba Composições")
        t = TIPOS.get(_norm(tipo))
        if t is None:
            raise LayoutDesconhecido(f"{onde}: Tipo “{tipo}” — use Insumo ou Composição")
        i = _codigo(item, onde)
        if i not in (p.insumos if t == "INSUMO" else p.composicoes):
            raise LayoutDesconhecido(f"{onde}: {t.lower()} {item} não está na aba {'Insumos' if t == 'INSUMO' else 'Composições'}")
        k = _dec(coef, onde, "Coeficiente")
        if k <= 0:
            raise LayoutDesconhecido(f"{onde}: coeficiente {coef} — precisa ser maior que zero")
        p.itens.append((c, t, i, k))
        por_comp.setdefault(c, []).append(ItemArvore(t, i, k))
    vazias = [p.texto[("COMPOSICAO", c)] for c in p.composicoes if c not in por_comp]
    if vazias:
        raise LayoutDesconhecido(f"aba Itens: composições sem nenhum item: {', '.join(vazias[:10])}")

    def preco_de(codigo: int) -> tuple[Decimal | None, str]:
        return p.precos[codigo], _CLASSE_CUSTO[p.insumos[codigo][0]]

    memo: dict = {}
    divergentes = []
    for c in p.composicoes:
        try:
            calculado, _ = custo_em_arvore(por_comp[c], lambda x: por_comp.get(x, []), preco_de, REGRA_SINAPI, memo)
        except ValueError:
            raise LayoutDesconhecido(f"aba Itens: a composição {p.texto[('COMPOSICAO', c)]} depende dela mesma "
                                     "(direto ou por uma auxiliar)") from None
        p.calculados[c] = calculado
        publicado = publicados[c]
        if publicado is None:
            p.custos[c] = calculado
        elif calculado is not None and publicado > 0 and abs(calculado - publicado) / publicado > TOLERANCIA:
            divergentes.append(f"{p.texto[('COMPOSICAO', c)]}: publicado {_br(publicado)}, calculado {_br(calculado)}")
        else:
            p.custos[c] = publicado
            p.conferidas += calculado is not None
    if divergentes:
        raise LayoutDesconhecido(f"custo publicado diferente do calculado pela planilha em mais de 1% (confira "
                                 f"coeficientes e preços copiados): {'; '.join(divergentes[:10])}"
                                 + (f" e mais {len(divergentes) - 10}" if len(divergentes) > 10 else ""))
    return p


def _br(valor: Decimal) -> str:
    inteiro, _, casas = f"{valor:.2f}".partition(".")
    return f"{int(inteiro):,}".replace(",", ".") + "," + casas


def modelo() -> bytes:
    """Planilha modelo, com um exemplo pequeno já preenchido (apague e cole a base que for importar)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Base"
    for linha in (("Base", "ORSE"), ("Mês", "2026-10"), ("UF", "SE"), ("Regime", "SD")):
        ws.append(list(linha))
    ajuda = wb.create_sheet("Como preencher")
    for linha in (("Campo", "O que pôr"),
                  ("Base", "nome curto da base: ORSE, SEINFRA, SETOP, SBC, TCPO… (SINAPI e SICRO entram pelo pacote oficial)"),
                  ("Mês", "mês da data-base, AAAA-MM"),
                  ("UF", "estado dos preços"),
                  ("Regime", "SD sem desoneração ou CD com desoneração"),
                  ("Abas", "Insumos, Composições e Itens: mantenha os títulos da linha 1; uma linha por insumo, "
                           "composição ou item de composição"),
                  ("Custo", "na aba Composições é opcional: se vier, o programa confere com coeficiente × preço")):
        ajuda.append(list(linha))
    ajuda.column_dimensions["A"].width, ajuda.column_dimensions["B"].width = 12, 110
    exemplo = {
        "Insumos": [("I0001", "CIMENTO PORTLAND CP II-32", "KG", "Material", 0.80),
                    ("I0002", "AREIA MEDIA", "M3", "Material", 110.00),
                    ("I0010", "PEDREIRO", "H", "Mão de obra", 25.00),
                    ("I0011", "SERVENTE", "H", "Mão de obra", 18.00)],
        "Composições": [("C0100", "ARGAMASSA TRACO 1:4", "M3", "Argamassas", None),
                        ("C0200", "REBOCO EM ARGAMASSA 1:4, E=2 CM", "M2", "Revestimentos", None)],
        "Itens": [("C0100", "Insumo", "I0001", 360), ("C0100", "Insumo", "I0002", 1.1), ("C0100", "Insumo", "I0011", 8),
                  ("C0200", "Composição", "C0100", 0.024), ("C0200", "Insumo", "I0010", 0.6),
                  ("C0200", "Insumo", "I0011", 0.3)],
    }
    for nome, linhas in exemplo.items():
        aba = wb.create_sheet(nome)
        aba.append(list(CABECALHOS[nome]))
        for l in linhas:
            aba.append(list(l))
        for coluna, largura in zip("ABCDE", (14, 60, 10, 16, 14)):
            aba.column_dimensions[coluna].width = largura
    saida = io.BytesIO()
    wb.save(saida)
    return saida.getvalue()
