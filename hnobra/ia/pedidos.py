"""Pedir ao Claude do app, sem API: o programa guarda o pedido; o Claude, numa sessão do Claude Code ligada a este
computador, busca a fila, lê os projetos e devolve o resultado pela API local.

O pedido usa a mesma tabela `leitura_ia` (modelo "claude-app"). Situações: "aguardando" (ninguém pegou),
"com_claude" (o Claude assumiu e informa o progresso), "concluida" ou "cancelada". O resultado devolvido passa pelas
mesmas conferências da leitura pela API: esquema fixo, pacote validado e prévia antes de gravar.
"""

import json
import sqlite3
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from hnobra.dados import contexto
from hnobra.dados.obras import Invalido, _atualizar, _inserir, _linhas
from hnobra.ia import instrucoes, leitura

MODELO = "claude-app"
_TAREFA = {"analisar": instrucoes.ANALISAR, "orcar": instrucoes.ORCAR, "cotar": instrucoes.COTAR}
_ESQUEMA = {"analisar": leitura.ESQUEMA_ANALISE, "orcar": leitura.ESQUEMA_ITENS, "cotar": leitura.ESQUEMA_COTACAO}
ABERTAS = ("aguardando", "com_claude")


class Encerrado(Exception):
    """O pedido já foi concluído ou cancelado."""


def pedir(con: sqlite3.Connection, obra_id: str, etapa: str) -> dict:
    leitura.conferir_pedido(con, obra_id, etapa)
    with con:
        pedido_id = _inserir(con, "leitura_ia", obra_id=obra_id, etapa=etapa, situacao="aguardando", modelo=MODELO,
                             progresso="Aguardando o Claude", tokens_entrada=0, tokens_saida=0, tokens_cache=0, custo_usd="0")
    return leitura.obter(con, pedido_id)


def _orcamento_para_cotar(obra: dict) -> dict | None:
    """O meta é o custo real da HN; sem meta, cota-se o de venda."""
    por_tipo = {o["tipo"]: o for o in obra["orcamentos"]}
    return por_tipo.get("meta") or por_tipo.get("venda")


def insumos_para_cotar(con: sqlite3.Connection, con_bases: sqlite3.Connection, obra: dict) -> list[dict]:
    """Materiais das faixas A e B da curva ABC de insumos, do que mais pesa para o que menos pesa."""
    from hnobra.dados import mercado  # evita import circular (mercado -> precos -> obras)
    orc = _orcamento_para_cotar(obra)
    if orc is None:
        return []
    linhas = mercado.comparativo(con, con_bases, orc["id"])["insumos"]
    return [{k: l[k] for k in ("codigo", "descricao", "unidade", "quantidade", "preco_orcamento", "preco_oficial",
                               "faixa", "percentual")} | {"base": orc["base"]}
            for l in linhas if l["faixa"] in ("A", "B") and l["classe"] == "material" and isinstance(l["codigo"], int)]


def fila(con: sqlite3.Connection, pasta_dados: Path, con_bases: sqlite3.Connection | None = None) -> list[dict]:
    """Pedidos em aberto, do mais antigo para o mais novo, com tudo o que o Claude precisa para trabalhar."""
    saida = []
    for p in _linhas(con, "SELECT id FROM leitura_ia WHERE modelo=? AND situacao IN (?, ?) AND excluido_em IS NULL "
                          "ORDER BY criado_em", MODELO, *ABERTAS):
        l = leitura.obter(con, p["id"])
        obra = leitura.obras.obter_obra(con, l["obra_id"])
        venda = next((o for o in obra["orcamentos"] if o["tipo"] == "venda"), None)
        anexos = contexto.anexos_com_caminho(con, pasta_dados, obra["id"])
        saida.append({
            "id": l["id"], "etapa": l["etapa"], "situacao": l["situacao"], "pedido_em": l["criado_em"],
            "obra": {"id": obra["id"], "nome": obra["nome"]},
            "data_base": {k: venda[k] for k in ("base", "uf", "mes", "regime")} if venda else None,
            "anexos": [{"nome": a["nome"], "paginas": a["paginas"], "caminho": str(caminho)} for a, caminho in anexos],
            "arquivos": [{"nome": a["nome"], "caminho": str(caminho)}
                         for a, caminho in contexto.anexos_com_caminho(con, pasta_dados, obra["id"], "arquivo")],
            "dados_da_obra": leitura._dados_da_obra(con, obra, l["etapa"]),
            "regras": instrucoes.SISTEMA,
            "tarefa": _TAREFA[l["etapa"]],
            "esquema": _ESQUEMA[l["etapa"]],
        })
        if l["etapa"] == "cotar":
            saida[-1]["insumos"] = insumos_para_cotar(con, con_bases, obra) if con_bases is not None else []
            saida[-1]["anexos"] = []
    return saida


def _aberto(con: sqlite3.Connection, pedido_id: str) -> dict:
    l = leitura.obter(con, pedido_id)
    if l["modelo"] != MODELO:
        raise Invalido("esta leitura foi feita pela API, não é um pedido ao Claude do app")
    if l["situacao"] not in ABERTAS:
        raise Encerrado(f"o pedido está {l['situacao']}; peça de novo na aba Projeto e contexto")
    return l


def assumir(con: sqlite3.Connection, pedido_id: str, progresso: str = "") -> dict:
    _aberto(con, pedido_id)
    with con:
        _atualizar(con, "leitura_ia", pedido_id, situacao="com_claude",
                   progresso=(progresso or "O Claude está lendo os projetos").strip()[:200])
    return leitura.obter(con, pedido_id)


def conferir(dados, esquema: dict, onde: str = "resposta") -> list[str]:
    """Confere o JSON contra o subconjunto de JSON Schema usado nos esquemas da leitura. Devolve todos os erros."""
    tipo = esquema.get("type")
    if tipo == "object":
        if not isinstance(dados, dict):
            return [f"{onde}: deveria ser um objeto"]
        erros = [f"{onde}: falta o campo “{c}”" for c in esquema["required"] if c not in dados]
        erros += [f"{onde}: campo desconhecido “{c}”" for c in dados if c not in esquema["properties"]]
        for c, sub in esquema["properties"].items():
            if c in dados:
                erros += conferir(dados[c], sub, f"{onde}.{c}")
        return erros
    if tipo == "array":
        if not isinstance(dados, list):
            return [f"{onde}: deveria ser uma lista"]
        return [e for i, x in enumerate(dados, 1) for e in conferir(x, esquema["items"], f"{onde}[{i}]")]
    if tipo == "string":
        if not isinstance(dados, str):
            return [f"{onde}: deveria ser texto"]
        if "enum" in esquema and dados not in esquema["enum"]:
            return [f"{onde}: “{dados}” não é aceito (use {', '.join(repr(v) for v in esquema['enum'])})"]
    return []


def _conferir_precos(dados: dict, pedidos_de: dict[str, dict]) -> list[str]:
    erros = []
    for n, p in enumerate(dados["precos"], 1):
        onde = f"precos[{n}]"
        if p["codigo"].strip() not in pedidos_de:
            erros.append(f"{onde}: o insumo {p['codigo']} não está na lista pedida")
        try:
            valor = Decimal(p["preco"].strip())
            if not valor.is_finite() or valor <= 0:
                erros.append(f"{onde}: o preço precisa ser maior que zero")
        except InvalidOperation:
            erros.append(f"{onde}: “{p['preco']}” não é um número (use ponto decimal, sem R$)")
        if not p["link"].strip().startswith(("http://", "https://")):
            erros.append(f"{onde}: falta o link da página onde o preço foi visto")
        if not p["fornecedor"].strip():
            erros.append(f"{onde}: falta a loja")
        try:
            date.fromisoformat(p["data"].strip())
        except ValueError:
            erros.append(f"{onde}: data “{p['data']}” fora do formato AAAA-MM-DD")
    return erros


def _receber_cotacao(con: sqlite3.Connection, con_bases: sqlite3.Connection | None, obra: dict, dados: dict) -> dict:
    from hnobra.dados import mercado
    pedidos_de = {str(i["codigo"]): i for i in (insumos_para_cotar(con, con_bases, obra) if con_bases is not None else [])}
    erros = _conferir_precos(dados, pedidos_de)
    if erros:
        raise Invalido("Resultado recusado, nada foi gravado. " + " · ".join(erros[:20]))
    gravados = []
    try:
        for p in dados["precos"]:
            i = pedidos_de[p["codigo"].strip()]
            obs = p["observacao"].strip()
            gravados.append(mercado.registrar_preco(con, {
                "fonte_tipo": "web", "base": i["base"], "insumo": i["codigo"], "preco": p["preco"].strip(),
                "descricao": (p["descricao"].strip() or i["descricao"]) + (f" ({obs})" if obs else ""),
                "unidade": p["unidade"].strip() or i["unidade"], "fornecedor": p["fornecedor"].strip(),
                "cidade": p["cidade"].strip(), "link": p["link"].strip(), "data": p["data"].strip(),
                "obra_id": obra["id"]}))
    except Exception:
        for g in gravados:  # tudo ou nada
            mercado.excluir_preco(con, g["id"])
        raise
    return {"precos": gravados, "observacoes": dados["observacoes"]}


def receber(con: sqlite3.Connection, pedido_id: str, dados, con_bases: sqlite3.Connection | None = None) -> dict:
    """Recebe o resultado do Claude. Fora do formato, recusa inteiro e o pedido continua em aberto."""
    l = _aberto(con, pedido_id)
    erros = conferir(dados, _ESQUEMA[l["etapa"]])
    if erros:
        raise Invalido("Resultado recusado, nada foi gravado. " + " · ".join(erros[:20]))
    obra = leitura.obras.obter_obra(con, l["obra_id"])
    if l["etapa"] == "cotar":
        resultado = _receber_cotacao(con, con_bases, obra, dados)
        texto = f"Cotação devolvida pelo Claude: {len(resultado['precos'])} preços da internet"
    elif l["etapa"] == "analisar":
        leitura._aplicar_analise(con, obra["id"], dados)
        resultado = {"analise": dados}
        texto = "Análise devolvida pelo Claude"
    else:
        try:
            pacote = leitura._pacote(obra, dados)
        except leitura.ErroLeitura as erro:
            raise Invalido(f"Resultado recusado, nada foi gravado. {erro}") from erro
        resultado = {"pacote": pacote, "premissas": dados["premissas"], "pendencias": dados["pendencias"]}
        texto = f"Proposta devolvida pelo Claude: {len(pacote['conteudo'])} itens"
    with con:
        _atualizar(con, "leitura_ia", pedido_id, situacao="concluida", progresso=texto,
                   resultado=json.dumps(resultado, ensure_ascii=False))
    return leitura.obter(con, pedido_id)
