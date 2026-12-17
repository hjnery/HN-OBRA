"""Avisos da tela inicial e o resumo semanal. Tudo é calculado ao ler; a tabela `aviso` só guarda o que o
usuário marcou como visto (o aviso some até a situação mudar)."""

import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

from hnobra.dados import backup, configuracao, obras, suprimentos
from hnobra.dados import planejamento as plan
from hnobra.dados.banco import agora, novo_id

# gravidade → cor e forma na tela: alto = vermelho quadrado, medio = amarelo triângulo, baixo = verde círculo
_ORDEM = {"alto": 0, "medio": 1, "baixo": 2}


def _br(texto: str) -> str:
    return date.fromisoformat(texto[:10]).strftime("%d/%m/%Y")


def marcar_conferencia(con: sqlite3.Connection, orc_id: str) -> None:
    """Registra que o orçamento foi conferido contra a base (hoje, na revisão em que está)."""
    configuracao.gravar(con, f"conferencia:{orc_id}", {"data": date.today().isoformat()})


def _da_obra(con, con_bases, obra: dict, hoje: date) -> list[dict]:
    saida = []

    def aviso(tipo: str, chave: str, gravidade: str, texto: str, aba: str) -> None:
        saida.append({"chave": f"{tipo}:{obra['id']}:{chave}", "tipo": tipo, "gravidade": gravidade, "texto": texto,
                      "obra_id": obra["id"], "obra": obra["nome"], "aba": aba})

    if obra.get("pendente_revisao"):
        aviso("revisao", obra.get("revisao") or "R00", "medio", "Orçamento de venda com alterações ainda não emitidas em revisão.",
              "revisoes")
    venda = next((o for o in obra["orcamentos"] if o["tipo"] == "venda"), None)
    if obra["modo"] == "licitacao" and venda and obra.get("preco_total") not in (None, "0.00"):
        if not configuracao.ler(con, f"conferencia:{venda['id']}"):
            aviso("conferencia", venda["id"], "alto", "Orçamento de licitação ainda sem conferência contra a base oficial.",
                  "relatorios")
    if obra["situacao"] != "encerrada" and any(o["tipo"] == "meta" for o in obra["orcamentos"]):
        s = suprimentos.plano(con, con_bases, obra["id"], hoje)
        for prazo, gravidade, quando in (("atrasado", "alto", "com a data de pedir já vencida"),
                                         ("7dias", "medio", "para fazer nos próximos 7 dias"),
                                         ("14dias", "baixo", "para fazer entre 8 e 14 dias")):
            for tipo, nome, aba in (("pedido", ("pedido de material", "pedidos de material"), "suprimentos"),
                                    ("contratacao", ("contratação", "contratações"), "suprimentos")):
                itens = [a for a in s["agenda"] if a["tipo"] == tipo and a["prazo"] == prazo]
                if itens:
                    primeiro = min(a["data"] for a in itens)
                    exemplos = ", ".join(a["descricao"][:32].strip(" /,") for a in itens[:2]) + ("…" if len(itens) > 2 else "")
                    aviso(f"{tipo}_{prazo}", f"{len(itens)}:{primeiro}", gravidade,
                          f"{len(itens)} {nome[len(itens) > 1]} {quando} (a partir de {_br(primeiro)}): {exemplos}.", aba)
    return saida


def listar(con: sqlite3.Connection, con_bases: sqlite3.Connection, pasta_backup: str | None, hoje: date | None = None,
           incluir_vistos: bool = False) -> list[dict]:
    """Pendências do programa e das obras, das mais graves para as mais leves."""
    hoje = hoje or date.today()
    saida = []
    if not pasta_backup:
        saida.append({"chave": "backup:sem-pasta", "tipo": "backup", "gravidade": "alto", "obra_id": None, "obra": None,
                      "tela": "config", "texto": "Backup sem pasta: escolha a pasta do Google Drive em Configurações."})
    else:
        copias = backup.listar(pasta_backup)
        if not Path(pasta_backup).expanduser().is_dir():
            saida.append({"chave": "backup:pasta-sumiu", "tipo": "backup", "gravidade": "alto", "obra_id": None, "obra": None,
                          "tela": "config", "texto": f"A pasta de backup “{pasta_backup}” não existe neste computador."})
        elif not copias or date.fromisoformat(copias[0]["data"][:10]) < hoje - timedelta(days=2):
            ultima = f"a última é de {_br(copias[0]['data'])}" if copias else "ainda não há nenhuma cópia"
            saida.append({"chave": f"backup:atrasado:{copias[0]['data'][:10] if copias else ''}", "tipo": "backup",
                          "gravidade": "medio", "obra_id": None, "obra": None, "tela": "config",
                          "texto": f"Backup atrasado: {ultima}."})
    for nova in configuracao.ler(con, "bases_novas") or []:
        saida.append({"chave": f"base:{nova['base']}:{nova.get('uf', '')}:{nova['mes']}", "tipo": "base_nova", "gravidade": "baixo",
                      "obra_id": None, "obra": None, "tela": "bases",
                      "texto": f"Base nova disponível: {nova['base']} {nova.get('uf') or ''} {nova['mes']}.".replace("  ", " ")})
    for obra in obras.listar_obras(con):
        saida += _da_obra(con, con_bases, obra, hoje)
    vistos = {l[0] for l in con.execute("SELECT chave FROM aviso WHERE situacao='visto' AND excluido_em IS NULL")}
    for a in saida:
        a["visto"] = a["chave"] in vistos
    if not incluir_vistos:
        saida = [a for a in saida if not a["visto"]]
    return sorted(saida, key=lambda a: (_ORDEM[a["gravidade"]], a["obra"] or "", a["texto"]))


def marcar_visto(con: sqlite3.Connection, chave: str, visto: bool = True) -> None:
    """Esconde o aviso até a situação mudar (a chave muda quando mudam a quantidade ou a data)."""
    momento = agora()
    with con:
        con.execute("DELETE FROM aviso WHERE chave=?", (chave,))
        if visto:
            partes = chave.split(":")
            con.execute("INSERT INTO aviso (id, criado_em, alterado_em, tipo, obra_id, chave, data, situacao) VALUES (?,?,?,?,?,?,?,?)",
                        (novo_id(), momento, momento, partes[0], partes[1] if len(partes) > 2 else None, chave,
                         date.today().isoformat(), "visto"))


def resumo_semanal(con: sqlite3.Connection, con_bases: sqlite3.Connection, pasta_backup: str | None,
                   hoje: date | None = None) -> str:
    """Texto de `resumo-semanal.md`: o que fazer nos próximos 14 dias em cada obra, para o lembrete no celular."""
    hoje = hoje or date.today()
    linhas = [f"# HN OBRA · resumo semanal de {hoje.strftime('%d/%m/%Y')}", "",
              f"Gerado pelo programa em {datetime.now().strftime('%d/%m/%Y %H:%M')}. Datas em dias corridos.", ""]
    pendencias = listar(con, con_bases, pasta_backup, hoje, incluir_vistos=True)
    gerais = [a for a in pendencias if not a["obra_id"]]
    if gerais:
        linhas += ["## Programa", ""] + [f"- {a['texto']}" for a in gerais] + [""]
    for obra in obras.listar_obras(con):
        if obra["situacao"] == "encerrada":
            continue
        linhas += [f"## {obra['nome']}", ""]
        p = plan.plano(con, obra["id"])
        if p["prazo"]:
            linhas.append(f"- Cronograma: {_br(p['prazo']['inicio'])} a {_br(p['prazo']['termino'])} "
                          f"({p['prazo']['dias_corridos']} dias corridos, {p['criticas']} tarefa(s) crítica(s)).")
        if any(o["tipo"] == "meta" for o in obra["orcamentos"]):
            s = suprimentos.plano(con, con_bases, obra["id"], hoje)
            proximos = [a for a in s["agenda"] if a["prazo"] in ("atrasado", "7dias", "14dias")]
            for a in proximos:
                quando = "ATRASADO desde" if a["prazo"] == "atrasado" else "até"
                if a["tipo"] == "pedido":
                    linhas.append(f"- Pedir {quando} {_br(a['data'])}: {a['quantidade'].replace('.', ',')} {a['unidade']} de "
                                  f"{a['descricao']} (na obra em {_br(a['na_obra'])}).")
                else:
                    linhas.append(f"- Contratar {quando} {_br(a['data'])}: {a['descricao']} (começa em {_br(a['na_obra'])}).")
            if not proximos and s["tem_cronograma"]:
                linhas.append("- Nenhum pedido ou contratação para os próximos 14 dias.")
        for a in pendencias:
            if a["obra_id"] == obra["id"] and a["tipo"] in ("revisao", "conferencia"):
                linhas.append(f"- {a['texto']}")
        if linhas[-1] == "":
            linhas.append("- Sem pendências.")
        linhas.append("")
    return "\n".join(linhas)
