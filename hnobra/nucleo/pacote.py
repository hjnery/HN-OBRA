"""Validação do pacote de troca com o assistente (`*.hnobra.json`, versão 1).

Formato em `docs/pacote-de-troca.md`. Aqui só se confere a forma do arquivo, sem banco: o que existe ou não nas
bases e na obra é conferido na prévia. Todos os erros são levantados juntos, cada um dizendo o item e o campo.
"""

import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation

from hnobra.nucleo import codigos, cpm

FORMATO = "hnobra-pacote"
VERSAO = 1
TIPOS = ("itens_orcamento", "precos_mercado", "modelo_sequencia", "nota_fiscal", "contexto_obra")
BASES = ("SINAPI", "SICRO")
CONFIANCAS = ("alta", "media", "baixa")
FONTES = ("web", "cotacao", "nf")
TIPOLOGIAS = ("residencial", "comercial", "galpao", "reforma", "pavimentacao", "outra")

_ITEM = ("etapa", "subetapa", "local", "descricao", "unidade", "quantidade", "memoria", "composicao_sugerida",
         "confianca", "observacoes")
_PRECO = ("base", "codigo", "descricao", "unidade", "preco", "fonte", "fornecedor", "link", "data", "cidade", "documento",
          "observacoes")
_NUMERO_ETAPA = re.compile(r"^\d+(\.\d+)*\.?\s+")


class PacoteInvalido(ValueError):
    def __init__(self, erros: list[str]):
        self.erros = erros
        super().__init__("pacote recusado: " + "; ".join(erros))


def chave(texto: str) -> str:
    """Nome sem acento, caixa e espaços repetidos, para comparar etapas e atividades."""
    sem = unicodedata.normalize("NFD", str(texto)).encode("ascii", "ignore").decode()
    return " ".join(sem.lower().split())


def _texto(valor) -> str:
    return valor.strip() if isinstance(valor, str) else ""


def _decimal(valor, campo: str, onde: str, erros: list[str], positivo: bool = False) -> str | None:
    if isinstance(valor, float):
        erros.append(f"{onde}: {campo} veio como número quebrado; mande como texto (\"4.35\") para não perder precisão")
        return None
    try:
        if isinstance(valor, bool) or not isinstance(valor, (str, int)):
            raise InvalidOperation
        d = Decimal(str(valor).strip())
        if not d.is_finite():
            raise InvalidOperation
    except InvalidOperation:
        erros.append(f"{onde}: {campo} “{valor}” não é número (use ponto como separador decimal, sem separador de milhar)")
        return None
    if d < 0:
        erros.append(f"{onde}: {campo} não pode ser negativo")
        return None
    if positivo and d == 0:
        erros.append(f"{onde}: {campo} precisa ser maior que zero")
        return None
    return format(d, "f")


def _codigo(valor, base: str, onde: str, erros: list[str]) -> int | None:
    """Código como a base escreve (SINAPI "94971"; SICRO "4011209" ou insumo "M0191") → inteiro guardado."""
    numero = None
    if not isinstance(valor, (bool, float)) and valor is not None:
        numero = codigos.numero(base if base in BASES else "SINAPI", str(valor))
    if numero is None:
        erros.append(f"{onde}: codigo “{valor}” não é um código de composição ou insumo do {base or 'SINAPI'}")
    return numero


def _desconhecidos(linha: dict, campos: tuple[str, ...], onde: str, erros: list[str]) -> None:
    for campo in linha:
        if campo not in campos:
            erros.append(f"{onde}: campo desconhecido “{campo}” (campos aceitos: {', '.join(campos)})")


def _itens(conteudo: list, erros: list[str]) -> list[dict]:
    saida = []
    for n, bruto in enumerate(conteudo, 1):
        onde = f"item {n}"
        if not isinstance(bruto, dict):
            erros.append(f"{onde}: deveria ser um objeto com os campos do item")
            continue
        _desconhecidos(bruto, _ITEM, onde, erros)
        item = {c: _texto(bruto.get(c)) for c in ("etapa", "subetapa", "local", "descricao", "unidade", "memoria",
                                                  "observacoes")}
        for campo in ("etapa", "descricao", "unidade"):
            if not item[campo]:
                erros.append(f"{onde}: {campo} é obrigatório")
        for campo in ("etapa", "subetapa"):
            item[campo] = _NUMERO_ETAPA.sub("", item[campo])
        item["quantidade"] = _decimal(bruto.get("quantidade"), "quantidade", onde, erros)
        item["confianca"] = bruto.get("confianca") or "media"
        if item["confianca"] not in CONFIANCAS:
            erros.append(f"{onde}: confianca “{item['confianca']}” — use {', '.join(CONFIANCAS)}")
        sugestao = bruto.get("composicao_sugerida")
        item["composicao_sugerida"] = None
        if sugestao is not None:
            if not isinstance(sugestao, dict):
                erros.append(f"{onde}: composicao_sugerida deveria ser um objeto {{base, codigo}} ou null")
            else:
                base = str(sugestao.get("base") or "").upper()
                if base not in BASES:
                    erros.append(f"{onde}: base “{sugestao.get('base')}” — o app trabalha com {' e '.join(BASES)}")
                codigo = _codigo(sugestao.get("codigo"), base, onde, erros)
                item["composicao_sugerida"] = {"base": base, "codigo": codigo}
        saida.append(item)
    return saida


def _precos(conteudo: list, erros: list[str], hoje: date) -> list[dict]:
    saida = []
    for n, bruto in enumerate(conteudo, 1):
        onde = f"preço {n}"
        if not isinstance(bruto, dict):
            erros.append(f"{onde}: deveria ser um objeto com os campos do preço")
            continue
        _desconhecidos(bruto, _PRECO, onde, erros)
        p = {c: _texto(bruto.get(c)) for c in ("descricao", "unidade", "fornecedor", "link", "cidade", "documento",
                                               "observacoes")}
        for campo in ("descricao", "unidade"):
            if not p[campo]:
                erros.append(f"{onde}: {campo} é obrigatório")
        p["base"] = str(bruto.get("base") or "SINAPI").upper()
        if p["base"] not in BASES:
            erros.append(f"{onde}: base “{bruto.get('base')}” — o app trabalha com {' e '.join(BASES)}")
        p["codigo"] = None if bruto.get("codigo") in (None, "") else _codigo(bruto.get("codigo"), p["base"], onde, erros)
        p["preco"] = _decimal(bruto.get("preco"), "preco", onde, erros, positivo=True)
        p["fonte"] = bruto.get("fonte") or "web"
        if p["fonte"] not in FONTES:
            erros.append(f"{onde}: fonte “{p['fonte']}” — use {', '.join(FONTES)}")
        elif p["fonte"] == "web" and not p["link"]:
            erros.append(f"{onde}: pesquisa web exige o link da página")
        elif p["fonte"] != "web" and not p["fornecedor"]:
            erros.append(f"{onde}: nota fiscal e cotação exigem o fornecedor")
        try:
            dia = date.fromisoformat(str(bruto.get("data")))
            if dia > hoje:
                erros.append(f"{onde}: data {dia.isoformat()} está no futuro")
            p["data"] = dia.isoformat()
        except ValueError:
            erros.append(f"{onde}: data “{bruto.get('data')}” — use o formato AAAA-MM-DD")
        saida.append(p)
    return saida


def _modelo(conteudo: dict, erros: list[str]) -> dict:
    onde = "modelo"
    m = {"tipologia": _texto(conteudo.get("tipologia")), "nome": _texto(conteudo.get("nome")), "atividades": [],
         "dependencias": []}
    if m["tipologia"] not in TIPOLOGIAS:
        erros.append(f"{onde}: tipologia “{conteudo.get('tipologia')}” — use {', '.join(TIPOLOGIAS)}")
    if not m["nome"]:
        erros.append(f"{onde}: nome é obrigatório")
    atividades = conteudo.get("atividades")
    if not isinstance(atividades, list) or not atividades:
        erros.append(f"{onde}: precisa de ao menos uma atividade em “atividades”")
        return m
    nomes: dict[str, str] = {}
    for n, a in enumerate(atividades, 1):
        nome = _texto(a.get("nome")) if isinstance(a, dict) else ""
        if not nome:
            erros.append(f"atividade {n}: nome é obrigatório")
        elif chave(nome) in nomes:
            erros.append(f"atividade {n}: “{nome}” está repetida")
        else:
            nomes[chave(nome)] = nome
            m["atividades"].append({"nome": nome})
    dependencias = conteudo.get("dependencias") or []
    if not isinstance(dependencias, list):
        erros.append(f"{onde}: “dependencias” deveria ser uma lista")
        return m
    for n, d in enumerate(dependencias, 1):
        ond = f"dependência {n}"
        if not isinstance(d, dict):
            erros.append(f"{ond}: deveria ser um objeto {{de, para, tipo, defasagem}}")
            continue
        pontas = {}
        for campo in ("de", "para"):
            nome = _texto(d.get(campo))
            if chave(nome) not in nomes:
                erros.append(f"{ond}: a atividade “{nome}” ({campo}) não está na lista de atividades")
            else:
                pontas[campo] = nomes[chave(nome)]
        tipo = str(d.get("tipo") or "TI").upper()
        if tipo not in cpm.TIPOS:
            erros.append(f"{ond}: tipo “{d.get('tipo')}” — use {', '.join(cpm.TIPOS)}")
        defasagem = d.get("defasagem", 0)
        if isinstance(defasagem, bool) or not isinstance(defasagem, int):
            erros.append(f"{ond}: defasagem “{defasagem}” deveria ser um número inteiro de dias úteis")
            defasagem = 0
        if len(pontas) == 2 and tipo in cpm.TIPOS:
            m["dependencias"].append({"de": pontas["de"], "para": pontas["para"], "tipo": tipo, "defasagem": defasagem})
    if not erros:
        try:
            cpm.calcular([cpm.Tarefa(a["nome"], 1) for a in m["atividades"]],
                         [cpm.Dependencia(d["de"], d["para"], d["tipo"], d["defasagem"]) for d in m["dependencias"]])
        except cpm.Ciclo as ciclo:
            erros.append("modelo: dependência circular entre " + " → ".join(ciclo.tarefas))
    return m


def validar(dados, hoje: date | None = None) -> dict:
    """Devolve o pacote normalizado ou levanta PacoteInvalido com todos os erros encontrados."""
    if not isinstance(dados, dict) or dados.get("formato") != FORMATO:
        raise PacoteInvalido(["o arquivo não é um pacote do HN OBRA (falta \"formato\": \"hnobra-pacote\")"])
    erros: list[str] = []
    if dados.get("versao") != VERSAO:
        raise PacoteInvalido([f"pacote na versão {dados.get('versao')}; este programa lê a versão {VERSAO}"])
    tipo = dados.get("tipo")
    if tipo not in TIPOS:
        raise PacoteInvalido([f"tipo “{tipo}” desconhecido — use {', '.join(TIPOS)}"])
    if tipo == "nota_fiscal":
        raise PacoteInvalido(["pacote de nota fiscal está previsto para a v2 do programa; registre o preço em Mercado"])
    if tipo == "contexto_obra":
        raise PacoteInvalido(["este pacote foi gerado pelo app para o assistente ler; não há o que importar"])
    if "conteudo" not in dados:
        raise PacoteInvalido(["falta o campo “conteudo”"])
    conteudo = dados["conteudo"]
    obra = dados.get("obra") if isinstance(dados.get("obra"), dict) else {}
    saida = {"formato": FORMATO, "versao": VERSAO, "tipo": tipo, "gerado_por": _texto(dados.get("gerado_por")) or "assistente",
             "gerado_em": _texto(dados.get("gerado_em")), "obra": {"id": obra.get("id") or None, "nome": _texto(obra.get("nome"))}}
    if tipo == "modelo_sequencia":
        if not isinstance(conteudo, dict):
            raise PacoteInvalido(["em modelo_sequencia, “conteudo” deveria ser um objeto {tipologia, nome, atividades, dependencias}"])
        saida["conteudo"] = _modelo(conteudo, erros)
    else:
        if not isinstance(conteudo, list):
            raise PacoteInvalido([f"em {tipo}, “conteudo” deveria ser uma lista"])
        if not conteudo:
            raise PacoteInvalido(["o pacote está vazio: “conteudo” não tem nenhuma linha"])
        saida["conteudo"] = _itens(conteudo, erros) if tipo == "itens_orcamento" else _precos(conteudo, erros, hoje or date.today())
    if erros:
        raise PacoteInvalido(erros)
    return saida
