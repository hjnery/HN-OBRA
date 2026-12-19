"""O que o orçamento mostra ao ser exportado (PDF e Excel para o cliente).

Nível de detalhe dos itens:
- `completo`: código, unidade, quantidade, preço unitário e total (o padrão de sempre);
- `item_total`: o item aparece só com a descrição e o total;
- `item_descricao`: o item aparece só com a descrição; o valor fica nas etapas;
- `etapas`: só as etapas (e subetapas), com os totais; os itens saem.

`codigo` (padrão sim) mostra o código da base; `bdi` (padrão sim) mostra custo direto e BDI no cabeçalho do PDF.
Os valores são os do orçamento: aqui só se decide o que aparece, nunca se recalcula nada.
"""

from __future__ import annotations

from decimal import Decimal

DETALHES = ("completo", "item_total", "item_descricao", "etapas")
_SIM = {"1", "true", "sim", "s", "yes", "on"}
_NAO = {"0", "false", "nao", "não", "n", "no", "off"}


def _booleano(valor, nome: str) -> bool:
    if isinstance(valor, bool):
        return valor
    texto = str(valor).strip().lower()
    if texto in _SIM:
        return True
    if texto in _NAO:
        return False
    raise ValueError(f"{nome}: use sim ou não")


def opcoes(dados: dict | None) -> dict:
    """Opções validadas, com os padrões. Erro claro para valor que não existe."""
    dados = dados or {}
    detalhe = dados.get("detalhe") or "completo"
    if detalhe not in DETALHES:
        raise ValueError(f"detalhe da exportação: use {', '.join(DETALHES)}")
    return {"detalhe": detalhe,
            "codigo": _booleano(dados.get("codigo", True), "mostrar código"),
            "bdi": _booleano(dados.get("bdi", True), "mostrar custo direto e BDI")}


def padrao(op: dict) -> bool:
    return op == opcoes({})


def moeda(valor) -> str:
    if valor in (None, ""):
        return "—"
    inteiro, _, cent = f"{Decimal(valor):,.2f}".partition(".")
    return f"{inteiro.replace(',', '.')},{cent}"


def numero(valor) -> str:
    if valor in (None, ""):
        return "—"
    texto = f"{Decimal(valor).normalize():,f}"
    inteiro, _, resto = texto.partition(".")
    return inteiro.replace(",", ".") + (f",{resto}" if resto else "")


def _cod(orcamento: dict, codigo) -> str:
    from hnobra.nucleo import codigos

    return str(codigos.texto("SICRO", codigo) if orcamento["base"] == "SICRO" else codigo)


def colunas(orcamento: dict, dados: dict | None) -> list[dict]:
    """Colunas que aparecem, em ordem: chave, título e largura relativa (o PDF converte em mm)."""
    op = opcoes(dados)
    meta = orcamento["tipo"] == "meta"
    cols = [{"chave": "numero", "titulo": "Item", "largura": 9}]
    if op["codigo"] and op["detalhe"] != "etapas":
        cols.append({"chave": "codigo", "titulo": "Código", "largura": 11})
    if op["detalhe"] == "completo":
        cols += [{"chave": "descricao", "titulo": "Descrição", "largura": 66 + (0 if op["codigo"] else 11)},
                 {"chave": "unidade", "titulo": "Un.", "largura": 7},
                 {"chave": "quantidade", "titulo": "Quantidade", "largura": 15},
                 {"chave": "unitario", "titulo": "Custo unit." if meta else "Preço unit.", "largura": 17}]
    else:
        cols.append({"chave": "descricao", "titulo": "Descrição", "largura": 105 + (0 if op["codigo"] and op["detalhe"] != "etapas" else 11)})
    cols.append({"chave": "total", "titulo": "Total", "largura": 21})
    return cols


def linhas(orcamento: dict, dados: dict | None) -> list[dict]:
    """Linhas a exportar: tipo (grupo, item ou total), nível, os textos de cada coluna ("" = em branco) e, em
    `brutos`, os números que aparecem (para o Excel gravar como número)."""
    op = opcoes(dados)
    saida = []
    for l in orcamento["linhas"]:
        if l["tipo"] == "grupo":
            vezes = f" (× {numero(l['multiplicador'])})" if Decimal(l["multiplicador"]) != 1 else ""
            saida.append({"tipo": "grupo", "nivel": l.get("nivel", 1), "numero": l["numero"], "codigo": "",
                          "descricao": l["descricao"] + vezes, "unidade": "", "quantidade": "", "unitario": "",
                          "total": moeda(l["preco_total"]), "brutos": {"total": l["preco_total"]}})
            continue
        if op["detalhe"] == "etapas":
            continue
        completo = op["detalhe"] == "completo"
        saida.append({"tipo": "item", "nivel": l.get("nivel", 1), "numero": l["numero"],
                      "codigo": _cod(orcamento, l["origem"]["codigo"]) if op["codigo"] else "",
                      "descricao": l["descricao"],
                      "unidade": l["unidade"] if completo else "",
                      "quantidade": numero(l["quantidade"]) if completo else "",
                      "unitario": moeda(l["preco_unitario"]) if completo else "",
                      "total": moeda(l["preco_total"]) if op["detalhe"] in ("completo", "item_total") else "",
                      "brutos": ({"quantidade": l["quantidade"], "unitario": l["preco_unitario"]} if completo else {})
                      | ({"total": l["preco_total"]} if op["detalhe"] in ("completo", "item_total") else {})})
    saida.append({"tipo": "total", "nivel": 0, "numero": "", "codigo": "", "descricao": "Total do orçamento",
                  "unidade": "", "quantidade": "", "unitario": "", "total": moeda(orcamento["totais"]["preco_total"]),
                  "brutos": {"total": orcamento["totais"]["preco_total"]}})
    return saida
