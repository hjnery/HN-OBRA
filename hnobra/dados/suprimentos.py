"""Plano de suprimentos da obra: o que pedir, quando, quanto e quanto falta — do orçamento meta e do cronograma.

Nada do plano é gravado: os pedidos sugeridos são calculados ao ler, a partir do consumo de cada insumo de
material nas tarefas. Ficam no banco só o que o usuário decide: os pedidos já feitos (`pedido`), os parâmetros
que ele ajustou (`parametro_familia`, `suprimento_insumo`) e as contratações (`contratacao_prevista`).
"""

import json
import sqlite3
from datetime import date, timedelta
from decimal import Decimal

from hnobra.dados import configuracao, obras, precos
from hnobra.dados import planejamento as plan
from hnobra.dados.obras import Invalido, _atualizar, _excluir, _inserir, _linha, _linhas, _texto
from hnobra.nucleo import abc, codigos
from hnobra.nucleo import suprimentos as regra
from hnobra.nucleo.dinheiro import Modo, arredondar

DIAS_DE_COTACAO = 5      # faixa A: antecedência a mais para cotar com 3 fornecedores
JANELA_MENSAL = 30       # faixa C: compras agrupadas por mês
ESTRATEGIA = {"A": "programada, cotar com 3 fornecedores", "B": "por etapa da obra", "C": "agrupada por mês"}
SITUACOES_CONTRATACAO = ("a_contratar", "contratado")
ZERO = Decimal(0)


def _qtd(valor: Decimal) -> str:
    return _texto(valor.quantize(Decimal("0.0001")).normalize())


def _reais(valor: Decimal) -> str:
    return _texto(arredondar(valor, 2, Modo.ARREDONDAR))


def _inteiro(valor, campo: str) -> int:
    try:
        numero = int(str(valor).strip())
    except (TypeError, ValueError):
        raise Invalido(f"{campo}: informe um número inteiro de dias") from None
    if numero < 0 or numero > 3650:
        raise Invalido(f"{campo}: use de 0 a 3650 dias")
    return numero


def _data(valor, campo: str) -> date:
    try:
        return date.fromisoformat(str(valor))
    except ValueError:
        raise Invalido(f"{campo}: use o formato AAAA-MM-DD") from None


def _prazo(pedir_em: date, hoje: date) -> str:
    """Estado do pedido ou da contratação pela data: atrasado, em 7 dias, em 14 dias ou adiante."""
    if pedir_em < hoje:
        return "atrasado"
    if pedir_em <= hoje + timedelta(days=7):
        return "7dias"
    return "14dias" if pedir_em <= hoje + timedelta(days=14) else "adiante"


# ---------------------------------------------------------------- parâmetros por família

def familias(con: sqlite3.Connection) -> list[dict]:
    """Parâmetros de cada família: os gravados pelo usuário ou, na falta, os iniciais da especificação."""
    gravados = {l["familia"]: l for l in _linhas(con, "SELECT * FROM parametro_familia WHERE excluido_em IS NULL")}
    saida = []
    for f in regra.FAMILIAS:
        g = gravados.get(f.chave)
        saida.append({"familia": f.chave, "nome": f.nome, "lote_nome": f.lote_nome,
                      "prazo": g["prazo"] if g else f.prazo, "margem": g["margem"] if g else f.margem,
                      "janela": g["janela"] if g else f.janela,
                      "lotes": json.loads(g["lotes"]) if g else {un: lote for un, lote in f.lotes},
                      "perda": g["perda"] if g else "0", "origem": g["origem"] if g else "padrao",
                      "n_obras": g["n_obras"] if g else 0,
                      "padrao": {"prazo": f.prazo, "margem": f.margem, "janela": f.janela,
                                 "lotes": {un: lote for un, lote in f.lotes}}})
    return saida


def salvar_familia(con: sqlite3.Connection, chave: str, dados: dict) -> list[dict]:
    """Grava os parâmetros de uma família; `{"padrao": true}` volta aos iniciais."""
    if chave not in regra.FAMILIA:
        raise Invalido(f"família desconhecida: {chave}")
    with con:
        con.execute("DELETE FROM parametro_familia WHERE familia=?", (chave,))
        if not dados.get("padrao"):
            atual = next(f for f in familias(con) if f["familia"] == chave)
            lotes = dados.get("lotes", atual["lotes"])
            if not isinstance(lotes, dict):
                raise Invalido("lotes: informe um lote por unidade, por exemplo KG = 50")
            limpos = {}
            for unidade, lote in lotes.items():
                valor = obras._decimal(lote, f"lote em {unidade}")
                if str(unidade).strip() and valor > 0:
                    limpos[regra._normal(str(unidade))] = _texto(valor.normalize())
            perda = obras._decimal(dados.get("perda", atual["perda"]), "perda")
            if perda > 100:
                raise Invalido("perda: informe a porcentagem a mais sobre o consumo (0 a 100)")
            _inserir(con, "parametro_familia", familia=chave, prazo=_inteiro(dados.get("prazo", atual["prazo"]), "prazo de entrega"),
                     margem=_inteiro(dados.get("margem", atual["margem"]), "margem de segurança"),
                     janela=_inteiro(dados.get("janela", atual["janela"]), "janela de consumo"),
                     lotes=json.dumps(limpos), perda=_texto(perda.normalize()), origem="editado", n_obras=0)
    return familias(con)


def _ajustes(con: sqlite3.Connection, obra_id: str) -> dict[tuple[str, str], dict]:
    return {(l["base"], l["insumo"]): l
            for l in _linhas(con, "SELECT * FROM suprimento_insumo WHERE obra_id=? AND excluido_em IS NULL", obra_id)}


def ajustar_insumo(con: sqlite3.Connection, obra_id: str, dados: dict) -> None:
    """Família e parâmetros de um insumo só nesta obra; campo vazio volta a valer o da família."""
    obras.obter_obra(con, obra_id)
    base, insumo = str(dados.get("base") or "").upper(), str(dados.get("insumo") or "").strip()
    if not base or not insumo:
        raise Invalido("informe a base e o insumo")
    campos: dict = {}
    familia = dados.get("familia") or None
    if familia is not None and familia not in regra.FAMILIA:
        raise Invalido(f"família desconhecida: {familia}")
    campos["familia"] = familia
    for campo, rotulo in (("prazo", "prazo de entrega"), ("margem", "margem de segurança"), ("janela", "janela de consumo")):
        campos[campo] = None if dados.get(campo) in (None, "") else _inteiro(dados[campo], rotulo)
    campos["lote"] = None if dados.get("lote") in (None, "") else _texto(obras._decimal(dados["lote"], "lote").normalize())
    with con:
        con.execute("DELETE FROM suprimento_insumo WHERE obra_id=? AND base=? AND insumo=?", (obra_id, base, insumo))
        if any(v is not None for v in campos.values()):
            _inserir(con, "suprimento_insumo", obra_id=obra_id, base=base, insumo=insumo, **campos)


# ---------------------------------------------------------------- pedidos feitos

def registrar_pedido(con: sqlite3.Connection, obra_id: str, dados: dict) -> str:
    """Pedido de compra já feito: abate do saldo a comprar do insumo."""
    obras.obter_obra(con, obra_id)
    quantidade = obras._decimal(dados.get("quantidade"), "quantidade")
    if quantidade <= 0:
        raise Invalido("informe a quantidade pedida")
    texto = {c: str(dados.get(c) or "").strip() for c in ("base", "insumo", "descricao", "unidade", "fornecedor", "observacao")}
    if not texto["base"] or not texto["insumo"] or not texto["descricao"]:
        raise Invalido("pedido sem insumo: informe a base, o código e a descrição")
    with con:
        return _inserir(con, "pedido", obra_id=obra_id, data=_data(dados.get("data"), "data do pedido").isoformat(),
                        quantidade=_texto(quantidade.normalize()), **texto | {"base": texto["base"].upper()})


def excluir_pedido(con: sqlite3.Connection, pedido_id: str) -> str:
    obra_id = _linha(con, "SELECT obra_id FROM pedido WHERE id=? AND excluido_em IS NULL", pedido_id)["obra_id"]
    with con:
        _excluir(con, "pedido", "id=?", pedido_id)
    return obra_id


# ---------------------------------------------------------------- contratações

def _campos_contratacao(con: sqlite3.Connection, obra_id: str, dados: dict, atual: dict | None = None) -> dict:
    atual = atual or {"servico": "", "tarefa_id": None, "antecedencia": 7, "prazo": 0, "situacao": "a_contratar",
                      "contratado_em": None, "fornecedor": "", "observacao": ""}
    c = {k: dados.get(k, atual[k]) for k in atual}
    c["servico"] = str(c["servico"] or "").strip()
    if not c["servico"]:
        raise Invalido("informe o serviço ou o empreiteiro a contratar")
    if not c["tarefa_id"] or not _linhas(con, "SELECT 1 FROM tarefa WHERE id=? AND obra_id=? AND excluido_em IS NULL",
                                         c["tarefa_id"], obra_id):
        raise Invalido("escolha a tarefa do cronograma em que o contratado começa a trabalhar")
    c["antecedencia"] = _inteiro(c["antecedencia"], "antecedência de contratação")
    c["prazo"] = _inteiro(c["prazo"], "prazo de fabricação ou mobilização")
    c["situacao"] = obras._escolha(c["situacao"], SITUACOES_CONTRATACAO, "situação")
    c["contratado_em"] = (_data(c["contratado_em"] or date.today().isoformat(), "data da contratação").isoformat()
                          if c["situacao"] == "contratado" else None)
    c["fornecedor"], c["observacao"] = str(c["fornecedor"] or "").strip(), str(c["observacao"] or "").strip()
    return c


def criar_contratacao(con: sqlite3.Connection, obra_id: str, dados: dict) -> str:
    obras.obter_obra(con, obra_id)
    with con:
        return _inserir(con, "contratacao_prevista", obra_id=obra_id, **_campos_contratacao(con, obra_id, dados))


def _contratacao(con: sqlite3.Connection, id: str) -> dict:
    return _linha(con, "SELECT * FROM contratacao_prevista WHERE id=? AND excluido_em IS NULL", id)


def atualizar_contratacao(con: sqlite3.Connection, id: str, dados: dict) -> str:
    atual = _contratacao(con, id)
    campos = _campos_contratacao(con, atual["obra_id"], dados, {k: atual[k] for k in (
        "servico", "tarefa_id", "antecedencia", "prazo", "situacao", "contratado_em", "fornecedor", "observacao")})
    with con:
        _atualizar(con, "contratacao_prevista", id, **campos)
    return atual["obra_id"]


def excluir_contratacao(con: sqlite3.Connection, id: str) -> str:
    obra_id = _contratacao(con, id)["obra_id"]
    with con:
        _excluir(con, "contratacao_prevista", "id=?", id)
    return obra_id


# ---------------------------------------------------------------- o plano

def _chave(dados: dict, chave: tuple) -> str:
    """Identificação do insumo dentro da base: o código, ou a descrição do item livre de composição HN."""
    return str(dados["codigo"]) if chave[0] != "livre" else f"livre:{dados['descricao']}|{dados['unidade']}"


def plano(con: sqlite3.Connection, con_bases: sqlite3.Connection, obra_id: str, hoje: date | None = None) -> dict:
    """Insumos de material do orçamento meta com total previsto, já pedido, saldo e os pedidos que faltam fazer;
    contratações com a data de contratar; e a agenda (tudo em ordem de data). Energia elétrica (kWh) é material nas
    bases, mas não se compra por pedido: fica fora."""
    hoje = hoje or date.today()
    p = plan._Plano(con, obra_id)
    meta = p.valores.meta
    vazio = {"obra_id": obra_id, "hoje": hoje.isoformat(), "tem_meta": meta is not None, "tem_cronograma": bool(p.cpm and p.folhas),
             "insumos": [], "contratacoes": [], "agenda": [], "avisos": [],
             "resumo": {"atrasados": 0, "em_7_dias": 0, "em_14_dias": 0, "valor_material": "0.00", "valor_pedido": "0.00",
                        "pct_pedido": "0.00", "insumos": 0}}
    if meta is None:
        return vazio | {"avisos": [{"tipo": "sem_meta", "texto": "O plano de compras nasce do orçamento meta: crie o orçamento meta."}]}

    # dias e pesos de cada tarefa; itens e a fração de cada um em cada tarefa
    dias_de = {t["id"]: p.distribuicao(t) for t in p.folhas} if p.cpm else {}
    partes: dict[str, list[tuple[str, Decimal]]] = {}
    for v in p.vinculos:
        if v["tarefa_id"] in dias_de:
            partes.setdefault(v["item_eap_id"], []).append((v["tarefa_id"], Decimal(v["fracao"])))
    etapa_de = {i: item["etapa"]["id"] for i, item in p.valores.itens.items()}

    fam = {f["familia"]: f for f in familias(con)}
    ajustes = _ajustes(con, obra_id)
    insumos: dict[tuple[str, str], dict] = {}
    for item_id, linhas in precos.insumos_por_item(con, con_bases, meta).items():
        for chave, quantidade, dados in linhas:
            if dados["classe"] != "material" or quantidade <= 0 or str(dados["unidade"]).strip().upper() == "KWH":
                continue
            k = (dados["base"], _chave(dados, chave))
            x = insumos.setdefault(k, {"dados": dados, "total": ZERO, "valor": ZERO, "sem_data": ZERO,
                                       "consumo": {}, "por_etapa": {}})
            ajuste = ajustes.get(k) or {}
            familia = ajuste.get("familia") or regra.familia_de(dados["descricao"])
            x["familia"] = familia
            quantidade *= 1 + Decimal(fam[familia]["perda"]) / 100
            x["total"] += quantidade
            x["valor"] += quantidade * dados["preco"]
            ligado = ZERO
            for tarefa_id, fracao in partes.get(item_id, []):
                dias, pesos = dias_de[tarefa_id]
                soma = sum(pesos, ZERO)
                for dia, peso in zip(dias, pesos):
                    parte = quantidade * fracao * peso / soma
                    x["consumo"][dia] = x["consumo"].get(dia, ZERO) + parte
                    etapa = x["por_etapa"].setdefault(etapa_de.get(item_id), {})
                    etapa[dia] = etapa.get(dia, ZERO) + parte
                ligado += fracao
            if ligado < Decimal("0.999999"):
                x["sem_data"] += quantidade * (1 - ligado)

    faixas = {l.chave: l.faixa for l in abc.classificar([(k, arredondar(x["valor"], 2, Modo.ARREDONDAR))
                                                         for k, x in insumos.items()],
                                                        *(Decimal(configuracao.limites(con)[c]) for c in ("abc_a", "abc_b")))}
    feitos: dict[tuple[str, str], list[dict]] = {}
    for f in _linhas(con, "SELECT id, base, insumo, descricao, unidade, data, quantidade, fornecedor, observacao FROM pedido "
                          "WHERE obra_id=? AND excluido_em IS NULL ORDER BY data, criado_em", obra_id):
        feitos.setdefault((f["base"], f["insumo"]), []).append(f)

    lista, agenda = [], []
    for k, x in insumos.items():
        d, f, ajuste, faixa = x["dados"], fam[x["familia"]], ajustes.get(k) or {}, faixas[k]
        proprio = {c: ajuste.get(c) for c in ("prazo", "margem", "janela", "lote") if ajuste.get(c) is not None}
        lote = Decimal(proprio["lote"]) if "lote" in proprio else next(
            (Decimal(l) for un, l in f["lotes"].items() if un == regra._normal(d["unidade"].replace("³", "3").replace("²", "2"))), ZERO)
        janela, margem = proprio.get("janela", f["janela"]), proprio.get("margem", f["margem"])
        consumo = x["consumo"]
        if "janela" not in proprio and janela:
            if faixa == "B":   # um pedido por etapa: todo o consumo da etapa precisa estar na obra quando ela começa
                consumo, janela = {}, 1
                for dias in x["por_etapa"].values():
                    primeiro = min(dias)
                    consumo[primeiro] = consumo.get(primeiro, ZERO) + sum(dias.values(), ZERO)
            elif faixa == "C":
                janela = max(janela, JANELA_MENSAL)
        if faixa == "A" and "margem" not in proprio:
            margem += DIAS_DE_COTACAO
        parametros = regra.Parametros(proprio.get("prazo", f["prazo"]), margem, janela, lote)
        meus = feitos.pop(k, [])
        ja = sum((Decimal(m["quantidade"]) for m in meus), ZERO)
        sugeridos = regra.pedidos(sorted(consumo.items()), parametros, ja_pedido=ja)
        s = regra.situacao(x["total"], [ja])
        proximos = [{"pedir_em": q.pedir_em.isoformat(), "na_obra": q.na_obra.isoformat(), "quantidade": _qtd(q.quantidade),
                     "percentual": _texto(q.percentual), "saldo": _qtd(q.saldo), "prazo": _prazo(q.pedir_em, hoje),
                     "valor": _reais(q.quantidade * d["preco"]), "local": q.local} for q in sugeridos]
        codigo = codigos.texto(d["base"], d["codigo"]) if d["codigo"] != "HN" else "HN"
        linha = {"base": k[0], "insumo": k[1], "codigo": codigo, "descricao": d["descricao"], "unidade": d["unidade"],
                 "familia": x["familia"], "familia_nome": f["nome"], "faixa": faixa, "estrategia": ESTRATEGIA[faixa],
                 "preco": _texto(d["preco"]), "valor": _reais(x["valor"]), "total": _qtd(s.total), "pedido": _qtd(s.pedido),
                 "saldo": _qtd(s.saldo), "pct_pedido": _texto(s.pct_pedido), "pct_falta": _texto(s.pct_falta),
                 "sem_data": _qtd(x["sem_data"]),
                 "parametros": {"prazo": parametros.prazo, "margem": parametros.margem, "janela": parametros.janela,
                                "lote": _qtd(lote), "proprios": sorted(proprio), "familia_propria": bool(ajuste.get("familia"))},
                 "proximos": proximos, "feitos": meus,
                 "semanas": [{"inicio": a.isoformat(), "quantidade": _qtd(q)} for a, q in regra.consumo_semanal(sorted(x["consumo"].items()))]}
        lista.append(linha)
        for q in proximos:
            agenda.append({"tipo": "pedido", "data": q["pedir_em"], "prazo": q["prazo"], "na_obra": q["na_obra"],
                           "base": k[0], "insumo": k[1], "codigo": codigo, "descricao": d["descricao"], "unidade": d["unidade"],
                           "quantidade": q["quantidade"], "valor": q["valor"], "faixa": faixa, "local": q["local"]})
    lista.sort(key=lambda l: (-Decimal(l["valor"]), l["descricao"]))

    tarefas = {t["id"]: t for t in p.tarefas}
    contratacoes = []
    for c in _linhas(con, "SELECT * FROM contratacao_prevista WHERE obra_id=? AND excluido_em IS NULL ORDER BY criado_em", obra_id):
        t = tarefas.get(c["tarefa_id"])
        inicio = None
        if t and p.cpm:
            if t["tipo"] == "resumo":
                abaixo = [f for f in p.folhas if _descende(f, t["id"], tarefas)]
                inicio = min((p.datas(f)["inicio"] for f in abaixo), default=None)
            else:
                inicio = p.datas(t)["inicio"]
        contratar = regra.data_de_contratar(inicio, c["antecedencia"], c["prazo"]) if inicio else None
        linha = {k: c[k] for k in ("id", "servico", "tarefa_id", "antecedencia", "prazo", "situacao", "contratado_em",
                                   "fornecedor", "observacao")}
        linha |= {"tarefa": f"{t['numero']} {t['nome']}" if t else None, "inicio": inicio.isoformat() if inicio else None,
                  "contratar_em": contratar.isoformat() if contratar else None,
                  "prazo_estado": _prazo(contratar, hoje) if contratar and c["situacao"] == "a_contratar" else None}
        contratacoes.append(linha)
        if contratar and c["situacao"] == "a_contratar":
            agenda.append({"tipo": "contratacao", "data": contratar.isoformat(), "prazo": linha["prazo_estado"],
                           "na_obra": inicio.isoformat(), "id": c["id"], "descricao": c["servico"], "tarefa": linha["tarefa"]})
    contratacoes.sort(key=lambda c: (c["situacao"] == "contratado", c["contratar_em"] or "9999"))
    agenda.sort(key=lambda a: (a["data"], a["tipo"], a["descricao"]))

    valor = sum((Decimal(l["valor"]) for l in lista), Decimal("0.00"))
    valor_pedido = sum((arredondar(min(Decimal(l["pedido"]), Decimal(l["total"])) * Decimal(l["preco"]), 2, Modo.ARREDONDAR)
                        for l in lista), Decimal("0.00"))
    avisos = []
    if not vazio["tem_cronograma"]:
        avisos.append({"tipo": "sem_cronograma", "texto": "Sem cronograma não há datas: gere o cronograma na aba Planejamento "
                                                          "para o programa dizer quando pedir cada material."})
    else:
        sem_data = sum(1 for l in lista if Decimal(l["sem_data"]) > 0)
        if sem_data:
            avisos.append({"tipo": "sem_data", "texto": f"{sem_data} insumo(s) têm consumo em item do orçamento sem tarefa no "
                                                        "cronograma: essa parte entra no total, mas fica sem data de pedido."})
    sem_tarefa = [c for c in contratacoes if not c["tarefa"]]
    if sem_tarefa:
        avisos.append({"tipo": "contratacao_sem_tarefa", "texto": f"{len(sem_tarefa)} contratação(ões) apontam para tarefa que "
                                                                  "saiu do cronograma: escolha a tarefa de novo."})
    pendentes = [a for a in agenda]
    return vazio | {
        "insumos": lista, "contratacoes": contratacoes, "agenda": agenda, "avisos": avisos,
        "familias": [{"familia": f["familia"], "nome": f["nome"]} for f in fam.values()],
        "tarefas": [{"id": t["id"], "numero": t["numero"], "nome": t["nome"], "tipo": t["tipo"]} for t in p.tarefas],
        "resumo": {"atrasados": sum(1 for a in pendentes if a["prazo"] == "atrasado"),
                   "em_7_dias": sum(1 for a in pendentes if a["prazo"] == "7dias"),
                   "em_14_dias": sum(1 for a in pendentes if a["prazo"] in ("7dias", "14dias")),
                   "valor_material": _texto(valor), "valor_pedido": _texto(valor_pedido),
                   "pct_pedido": _texto(arredondar(valor_pedido * 100 / valor, 2, Modo.ARREDONDAR)) if valor else "0.00",
                   "insumos": len(lista)}}


def _descende(t: dict, ancestral: str, tarefas: dict[str, dict]) -> bool:
    pai = t["pai_id"]
    while pai:
        if pai == ancestral:
            return True
        pai = tarefas[pai]["pai_id"] if pai in tarefas else None
    return False
