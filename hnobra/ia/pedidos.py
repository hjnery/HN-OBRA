"""Pedir ao Claude do app, sem API: o programa guarda o pedido; o Claude, numa sessão do Claude Code ligada a este
computador, busca a fila, lê os projetos e devolve o resultado pela API local.

O pedido usa a mesma tabela `leitura_ia` (modelo "claude-app"). Situações: "aguardando" (ninguém pegou),
"com_claude" (o Claude assumiu e informa o progresso), "concluida" ou "cancelada". O resultado devolvido passa pelas
mesmas conferências da leitura pela API: esquema fixo, pacote validado e prévia antes de gravar.
"""

import json
import sqlite3
from pathlib import Path

from hnobra.dados import contexto
from hnobra.dados.obras import Invalido, _atualizar, _inserir, _linhas
from hnobra.ia import instrucoes, leitura

MODELO = "claude-app"
ABERTAS = ("aguardando", "com_claude")


class Encerrado(Exception):
    """O pedido já foi concluído ou cancelado."""


def pedir(con: sqlite3.Connection, obra_id: str, etapa: str) -> dict:
    leitura.conferir_pedido(con, obra_id, etapa)
    with con:
        pedido_id = _inserir(con, "leitura_ia", obra_id=obra_id, etapa=etapa, situacao="aguardando", modelo=MODELO,
                             progresso="Aguardando o Claude", tokens_entrada=0, tokens_saida=0, tokens_cache=0, custo_usd="0")
    return leitura.obter(con, pedido_id)


def fila(con: sqlite3.Connection, pasta_dados: Path) -> list[dict]:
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
            "dados_da_obra": leitura._dados_da_obra(con, obra, l["etapa"]),
            "regras": instrucoes.SISTEMA,
            "tarefa": instrucoes.ANALISAR if l["etapa"] == "analisar" else instrucoes.ORCAR,
            "esquema": leitura.ESQUEMA_ANALISE if l["etapa"] == "analisar" else leitura.ESQUEMA_ITENS,
        })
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


def receber(con: sqlite3.Connection, pedido_id: str, dados) -> dict:
    """Recebe o resultado do Claude. Fora do formato, recusa inteiro e o pedido continua em aberto."""
    l = _aberto(con, pedido_id)
    esquema = leitura.ESQUEMA_ANALISE if l["etapa"] == "analisar" else leitura.ESQUEMA_ITENS
    erros = conferir(dados, esquema)
    if erros:
        raise Invalido("Resultado recusado, nada foi gravado. " + " · ".join(erros[:20]))
    obra = leitura.obras.obter_obra(con, l["obra_id"])
    if l["etapa"] == "analisar":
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
