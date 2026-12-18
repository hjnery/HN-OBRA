"""Pacote de troca com o assistente: prévia (o que entra, o que muda, o que tem erro) e aplicação.

O pacote já chega validado na forma por `hnobra.nucleo.pacote`. Aqui ele é conferido contra a obra e as bases.
Nada é gravado na prévia; `aplicar` grava só as linhas que a prévia marcou como "entra" ou "muda".
"""

import json
import sqlite3
from datetime import date, datetime
from decimal import Decimal

from hnobra.dados import bases, mercado, obras, suprimentos
from hnobra.dados import planejamento as plan
from hnobra.dados.obras import Invalido, NaoEncontrado, _atualizar, _excluir, _inserir, _linhas
from hnobra.nucleo import codigos
from hnobra.nucleo import pacote as regra
from hnobra.nucleo.pacote import chave

ROTULO = {"entra": "entra", "muda": "muda", "ja_existe": "já existe", "manual": "escolha manual", "erro": "erro"}


def _orcamento(con: sqlite3.Connection, pacote: dict, obra_id: str | None, tipo: str) -> tuple[dict, dict]:
    obra_id = obra_id or pacote["obra"]["id"]
    if not obra_id:
        raise Invalido("o pacote não diz a obra: escolha a obra que vai receber os itens")
    obra = obras.obter_obra(con, obra_id)
    orc = next((o for o in obra["orcamentos"] if o["tipo"] == obras._escolha(tipo, ("venda", "meta"), "orçamento")), None)
    if orc is None:
        raise Invalido("esta obra ainda não tem orçamento meta; importe no orçamento de venda ou crie o meta antes")
    return obra, orc


def _itens(con, con_bases, pacote: dict, obra_id: str | None, tipo: str, escolhas: dict, aplicar: bool) -> dict:
    obra, orc = _orcamento(con, pacote, obra_id, tipo)
    montado = obras.montar(con, orc["id"])
    por_id = {l["id"]: l for l in montado["linhas"]}
    grupos = {(l["pai"], chave(l["descricao"])): l["id"] for l in montado["linhas"] if l["tipo"] == "grupo"}
    existentes = {(l["pai"], l["origem"]["codigo"], Decimal(l["quantidade"]))
                  for l in montado["linhas"] if l["tipo"] == "item" and l["origem"]["tipo"] == "COMPOSICAO"}
    locais = {chave(l["nome"]): l for l in obra["locais"]}
    linhas, novas_etapas = [], []
    plano_etapas: dict[tuple, str | None] = dict(grupos)

    def etapa_de(item: dict) -> tuple[str | None, list[str]]:
        """Id do grupo que recebe o item (None enquanto a etapa é nova e ainda não foi criada) e os nomes a criar."""
        pai, criar = None, []
        for nome in filter(None, (item["etapa"], item["subetapa"])):
            k = (pai, chave(nome))
            if k not in plano_etapas:
                criar.append(nome)
                plano_etapas[k] = f"novo:{len(plano_etapas)}"
                novas_etapas.append(nome)
            pai = plano_etapas[k]
        return pai, criar

    for n, item in enumerate(pacote["conteudo"], 1):
        linha = {"n": n, "etapa": " › ".join(filter(None, (item["etapa"], item["subetapa"]))), "descricao": item["descricao"],
                 "unidade": item["unidade"], "quantidade": item["quantidade"], "confianca": item["confianca"],
                 "local": item["local"], "observacoes": item["observacoes"], "memoria": item["memoria"], "notas": []}
        sugestao = item["composicao_sugerida"]
        codigo = escolhas.get(str(n)) or (sugestao["codigo"] if sugestao else None)
        escolhido = str(n) in escolhas
        servico = None
        if sugestao and sugestao["base"] != orc["base"] and not escolhido:
            linha |= {"situacao": "manual", "detalhe": f"a sugestão é do {sugestao['base']} e este orçamento usa {orc['base']}: "
                                                       "escolha a composição"}
        elif codigo is None:
            linha |= {"situacao": "manual", "detalhe": "o assistente não sugeriu composição: escolha a composição"}
        else:
            try:
                if isinstance(codigo, str):
                    codigo = codigos.numero(orc["base"], codigo)
                    if codigo is None:
                        raise ValueError(f"“{escolhas[str(n)]}” não é um código de composição do {orc['base']}")
                servico = obras._servico(con, con_bases, orc, {"tipo": "COMPOSICAO", "codigo": codigo})
            except (NaoEncontrado, Invalido, ValueError) as erro:
                linha |= {"situacao": "manual", "detalhe": f"{erro}: escolha outra composição"}
        if servico:
            pai, criar = etapa_de(item)
            linha |= {"codigo": codigos.texto(orc["base"], servico["codigo"]), "composicao": servico["descricao"],
                      "unidade_base": servico["unidade"]}
            if chave(servico["unidade"]).replace("²", "2").replace("³", "3") != chave(item["unidade"]).replace("²", "2").replace("³", "3"):
                linha["notas"].append(f"unidade do pacote ({item['unidade']}) diferente da composição ({servico['unidade']}): confira a quantidade")
            if item["local"] and chave(item["local"]) not in locais:
                linha["notas"].append(f"local “{item['local']}” não está cadastrado na obra: a quantidade entra sem local")
            if criar:
                linha["notas"].append("cria a etapa " + " › ".join(criar))
            if (pai, servico["codigo"], Decimal(item["quantidade"])) in existentes:
                linha |= {"situacao": "ja_existe", "detalhe": "mesma composição e quantidade já estão nesta etapa"}
            else:
                linha |= {"situacao": "entra", "detalhe": ""}
                existentes.add((pai, servico["codigo"], Decimal(item["quantidade"])))
            linha["_servico"], linha["_item"] = servico, item
        linhas.append(linha)

    if aplicar:
        criados: dict[tuple, str] = dict(grupos)
        for linha in linhas:
            if linha["situacao"] != "entra":
                continue
            item, pai = linha["_item"], None
            for nome in filter(None, (item["etapa"], item["subetapa"])):
                k = (pai, chave(nome))
                if k not in criados:
                    criados[k] = obras.inserir_no(con, con_bases, orc["id"], {"tipo": "grupo", "pai_id": pai,
                                                                              "descricao": nome})["novo_id"]
                pai = criados[k]
            memoria = " — ".join(filter(None, (item["descricao"], item["memoria"],
                                               f"Obs.: {item['observacoes']}" if item["observacoes"] else "",
                                               f"(pacote do assistente, confiança {item['confianca']})")))
            novo = obras.inserir_no(con, con_bases, orc["id"], {
                "tipo": "item", "pai_id": pai, "quantidade": item["quantidade"], "memoria": memoria,
                "origem": {"tipo": "COMPOSICAO", "codigo": linha["_servico"]["codigo"]}})["novo_id"]
            local = locais.get(chave(item["local"])) if item["local"] else None
            if local:
                obras.atualizar_no(con, novo, {"quantidades_local": [{
                    "local_id": local["id"], "quantidade": str(Decimal(item["quantidade"]) / (local["repeticao"] or 1))}]})
    for linha in linhas:
        linha.pop("_servico", None)
        linha.pop("_item", None)
    return {"obra": {"id": obra["id"], "nome": obra["nome"]}, "orcamento": {"id": orc["id"], "tipo": orc["tipo"],
            "base": orc["base"], "uf": orc["uf"], "mes": orc["mes"], "regime": orc["regime"]},
            "linhas": linhas, "novas_etapas": novas_etapas}


def _precos(con, con_bases, pacote: dict, aplicar: bool) -> dict:
    linhas = []
    atuais = {(p["base"], p["insumo"], Decimal(p["preco"]), p["data"], p["fonte_tipo"], p["link"] or p["fornecedor"])
              for p in mercado.listar_precos(con, limite=100000)}
    for n, p in enumerate(pacote["conteudo"], 1):
        linha = {"n": n, "descricao": p["descricao"], "unidade": p["unidade"], "preco": p["preco"], "fonte": p["fonte"],
                 "data": p["data"], "cidade": p["cidade"], "link": p["link"], "fornecedor": p["fornecedor"], "notas": [],
                 "codigo": codigos.texto(p["base"], p["codigo"]) if p["codigo"] is not None else None}
        if p["codigo"] is not None:
            achado = con_bases.execute("SELECT i.descricao, i.unidade FROM insumo i JOIN pacote k ON k.id=i.pacote_id "
                                       "WHERE k.base=? AND i.codigo=? ORDER BY k.mes DESC LIMIT 1", (p["base"], p["codigo"])).fetchone() \
                if _tem_tabela(con_bases, "insumo") else None
            if achado is None:
                linhas.append(linha | {"situacao": "erro", "detalhe": f"insumo {linha['codigo']} não existe no {p['base']} importado"})
                continue
            linha["insumo_base"] = achado[0]
            if chave(achado[1]) != chave(p["unidade"]):
                linha["notas"].append(f"unidade do pacote ({p['unidade']}) diferente da base ({achado[1]}): o programa não converte")
        else:
            linha["notas"].append("sem código de insumo: fica registrado só pela descrição")
        if p["fonte"] == "web":
            linha["notas"].append("pesquisa web é indicativa: não entra em orçamento sem nota fiscal ou 3 cotações")
        if p["fonte"] == "nf" and not p["documento"]:
            linhas.append(linha | {"situacao": "erro", "detalhe": "nota fiscal sem o número da nota (campo documento)"})
            continue
        k = (p["base"], p["codigo"], Decimal(p["preco"]), p["data"], p["fonte"], p["link"] or p["fornecedor"])
        if k in atuais:
            linhas.append(linha | {"situacao": "ja_existe", "detalhe": "este preço já está registrado"})
            continue
        atuais.add(k)
        linhas.append(linha | {"situacao": "entra", "detalhe": ""})
        if aplicar:
            mercado.registrar_preco(con, {"base": p["base"], "insumo": p["codigo"], "descricao": p["descricao"],
                                          "unidade": p["unidade"], "preco": p["preco"], "fonte_tipo": p["fonte"],
                                          "fornecedor": p["fornecedor"], "cidade": p["cidade"], "data": p["data"],
                                          "documento": p["documento"], "link": p["link"]})
    return {"linhas": linhas}


def _tem_tabela(con: sqlite3.Connection, nome: str) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nome,)).fetchone() is not None


def listar_modelos(con: sqlite3.Connection) -> list[dict]:
    return [{"id": m["id"], "tipologia": m["tipologia"], "nome": m["nome"], "atividades": json.loads(m["atividades"]),
             "dependencias": json.loads(m["dependencias"]), "alterado_em": m["alterado_em"]}
            for m in _linhas(con, "SELECT * FROM modelo_sequencia WHERE excluido_em IS NULL ORDER BY tipologia, nome")]


def excluir_modelo(con: sqlite3.Connection, modelo_id: str) -> None:
    with con:
        _excluir(con, "modelo_sequencia", "id=?", modelo_id)


def _modelo(con, pacote: dict, aplicar: bool) -> dict:
    m = pacote["conteudo"]
    atual = next((x for x in listar_modelos(con) if x["tipologia"] == m["tipologia"] and chave(x["nome"]) == chave(m["nome"])), None)
    linha = {"n": 1, "descricao": f"{m['nome']} ({m['tipologia']})", "notas": [],
             "detalhe": f"{len(m['atividades'])} atividades e {len(m['dependencias'])} dependências",
             "situacao": "muda" if atual else "entra", "atividades": [a["nome"] for a in m["atividades"]],
             "dependencias": [f"{d['de']} → {d['para']} ({d['tipo']}{d['defasagem']:+d})" if d["defasagem"] else
                              f"{d['de']} → {d['para']} ({d['tipo']})" for d in m["dependencias"]]}
    if atual:
        linha["notas"].append("substitui o modelo de mesmo nome e tipologia")
    if aplicar:
        campos = {"tipologia": m["tipologia"], "nome": m["nome"], "atividades": json.dumps(m["atividades"], ensure_ascii=False),
                  "dependencias": json.dumps(m["dependencias"], ensure_ascii=False)}
        with con:
            if atual:
                _atualizar(con, "modelo_sequencia", atual["id"], **campos)
            else:
                _inserir(con, "modelo_sequencia", **campos)
    return {"linhas": [linha]}


def processar(con: sqlite3.Connection, con_bases: sqlite3.Connection, dados, obra_id: str | None = None,
              orcamento: str = "venda", escolhas: dict | None = None, aplicar: bool = False) -> dict:
    """Valida o pacote e devolve a prévia; com `aplicar`, grava o que a prévia marcou como entra ou muda."""
    try:
        pacote = regra.validar(dados)
    except regra.PacoteInvalido as erro:
        raise Invalido("Pacote recusado, nada foi importado. " + " · ".join(erro.erros)) from erro
    if pacote["tipo"] == "itens_orcamento":
        r = _itens(con, con_bases, pacote, obra_id, orcamento, {str(k): v for k, v in (escolhas or {}).items() if v not in (None, "")},
                   aplicar)
    elif pacote["tipo"] == "precos_mercado":
        r = _precos(con, con_bases, pacote, aplicar)
    else:
        r = _modelo(con, pacote, aplicar)
    resumo = {s: sum(1 for l in r["linhas"] if l["situacao"] == s) for s in ROTULO}
    return r | {"tipo": pacote["tipo"], "gerado_em": pacote["gerado_em"], "obra_do_pacote": pacote["obra"],
                "resumo": resumo, "aplicado": aplicar}


# ---------------------------------------------------------------- contexto da obra (app → assistente)

def contexto(con: sqlite3.Connection, con_bases: sqlite3.Connection, obra_id: str, hoje: date | None = None) -> dict:
    """Pacote `contexto_obra`: orçamento, cronograma e suprimentos resumidos, para o assistente revisar."""
    obra = obras.obter_obra(con, obra_id)
    ids = {o["tipo"]: o["id"] for o in obra["orcamentos"]}
    conteudo: dict = {"obra": {k: obra[k] for k in ("nome", "cliente", "municipio", "uf", "tipologia", "modo", "situacao", "area")}}
    for tipo in ("venda", "meta"):
        if tipo not in ids:
            continue
        orc = obras.montar(con, ids[tipo])
        conteudo[f"orcamento_{tipo}"] = {
            "data_base": {k: orc[k] for k in ("base", "uf", "mes", "regime")}, "revisao": orc["revisao"],
            "pendente_revisao": orc["pendente_revisao"], "totais": orc["totais"],
            "linhas": [{"numero": l["numero"], "tipo": l["tipo"], "descricao": l["descricao"]} | (
                {"codigo": l["origem"]["codigo"], "origem": l["origem"]["tipo"], "unidade": l["unidade"],
                 "quantidade": l["quantidade"], "custo_unitario": l["custo_unitario"], "custo_total": l["custo_total"],
                 "preco_total": l["preco_total"], "memoria": l.get("memoria") or ""} if l["tipo"] == "item"
                else {"custo_total": l["custo_total"], "preco_total": l["preco_total"]}) for l in orc["linhas"]]}
    if "meta" in ids:
        conteudo["margem"] = {k: v for k, v in obras.margem(con, obra_id).items() if not isinstance(v, (list, dict))}
    p = plan.plano(con, obra_id)
    conteudo["cronograma"] = {
        "prazo": p["prazo"], "criticas": p["criticas"], "avisos": [a["texto"] for a in p["avisos"]],
        "tarefas": [{k: t[k] for k in ("numero", "tipo", "nome", "duracao", "inicio", "termino", "folga_total", "critica",
                                       "predecessoras", "custo_meta", "valor_venda")} for t in p["tarefas"]]}
    s = suprimentos.plano(con, con_bases, obra_id, hoje)
    conteudo["suprimentos"] = {
        "resumo": s["resumo"], "avisos": [a["texto"] for a in s["avisos"]],
        "insumos": [{k: i[k] for k in ("codigo", "descricao", "unidade", "familia_nome", "faixa", "total", "pedido", "saldo",
                                       "pct_falta", "valor")} | {"proximos": i["proximos"][:3]} for i in s["insumos"]],
        "contratacoes": [{k: c[k] for k in ("servico", "tarefa", "contratar_em", "situacao", "fornecedor")} for c in s["contratacoes"]]}
    return {"formato": regra.FORMATO, "versao": regra.VERSAO, "tipo": "contexto_obra", "gerado_por": "app",
            "gerado_em": datetime.now().astimezone().isoformat(timespec="seconds"),
            "obra": {"id": obra["id"], "nome": obra["nome"]}, "conteudo": conteudo}
