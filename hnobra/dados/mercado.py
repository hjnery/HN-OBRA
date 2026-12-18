"""Base própria de preços de mercado: fornecedores, preços (nota fiscal, cotação, pesquisa web) e CUB.

O comparativo oficial × mercado de um orçamento também sai daqui. As regras (mediana, faixas de cor, fonte
forte, licitação) ficam em `hnobra.nucleo.mercado`; aqui só se lê, grava e monta a entrada.
"""

import sqlite3
from datetime import date
from decimal import Decimal

from hnobra.dados import bases, configuracao, obras, precos
from hnobra.nucleo import abc, codigos
from hnobra.nucleo import mercado as regra
from hnobra.nucleo.dinheiro import Modo, arredondar
from hnobra.nucleo.orcamento import calcular

ROTULO_FONTE = {"nf": "nota fiscal", "cotacao": "cotação", "web": "pesquisa web"}


# ---------------------------------------------------------------- fornecedores

_CAMPOS_FORNECEDOR = ("nome", "cnpj", "cidade", "contato", "familias")


def listar_fornecedores(con: sqlite3.Connection) -> list[dict]:
    return obras._linhas(con, f"SELECT id, {', '.join(_CAMPOS_FORNECEDOR)} FROM fornecedor WHERE excluido_em IS NULL "
                              "ORDER BY nome COLLATE NOCASE")


def salvar_fornecedor(con: sqlite3.Connection, dados: dict, id: str | None = None) -> dict:
    campos = {c: str(dados[c] or "").strip() for c in _CAMPOS_FORNECEDOR if c in dados}
    if (id is None or "nome" in campos) and not campos.get("nome"):
        raise obras.Invalido("informe o nome do fornecedor")
    with con:
        if id is None:
            id = obras._inserir(con, "fornecedor", **campos)
        else:
            obras._linha(con, "SELECT id FROM fornecedor WHERE id=? AND excluido_em IS NULL", id)
            obras._atualizar(con, "fornecedor", id, **campos)
    return obras._linha(con, f"SELECT id, {', '.join(_CAMPOS_FORNECEDOR)} FROM fornecedor WHERE id=?", id)


def excluir_fornecedor(con: sqlite3.Connection, id: str) -> None:
    with con:
        obras._excluir(con, "fornecedor", "id=?", id)


# ---------------------------------------------------------------- preços de mercado

_CAMPOS_PRECO = ("base", "insumo", "descricao", "unidade", "preco", "fonte_tipo", "fornecedor_id", "fornecedor", "cidade", "data",
                 "documento", "link", "obra_id")


def _data(texto) -> str:
    try:
        return date.fromisoformat(str(texto)).isoformat()
    except ValueError:
        raise obras.Invalido("data do preço: use o formato AAAA-MM-DD") from None


def registrar_preco(con: sqlite3.Connection, dados: dict) -> dict:
    """Todo preço de mercado guarda a fonte: nota fiscal (número), cotação (fornecedor) ou pesquisa web (link)."""
    tipo = obras._escolha(dados.get("fonte_tipo", ""), regra.TIPOS_FONTE, "fonte")
    preco = obras._decimal(dados.get("preco"), "preço")
    if preco <= 0:
        raise obras.Invalido("informe o preço")
    texto = {c: str(dados.get(c) or "").strip() for c in ("descricao", "unidade", "fornecedor", "cidade", "documento", "link")}
    if not texto["descricao"] or not texto["unidade"]:
        raise obras.Invalido("informe a descrição e a unidade")
    fornecedor_id = dados.get("fornecedor_id") or None
    if fornecedor_id:
        texto["fornecedor"] = obras._linha(con, "SELECT nome FROM fornecedor WHERE id=? AND excluido_em IS NULL",
                                           fornecedor_id)["nome"]
    if tipo in ("nf", "cotacao") and not texto["fornecedor"]:
        raise obras.Invalido(f"{ROTULO_FONTE[tipo]}: informe o fornecedor")
    if tipo == "nf" and not texto["documento"]:
        raise obras.Invalido("nota fiscal: informe o número da nota")
    if tipo == "web" and not texto["link"]:
        raise obras.Invalido("pesquisa web: informe o link da fonte")
    insumo = dados.get("insumo")
    base = str(dados.get("base") or "SINAPI").upper()
    with con:
        id = obras._inserir(con, "preco_mercado", base=base, insumo=int(insumo) if insumo not in (None, "") else None,
                            preco=obras._texto(preco), fonte_tipo=tipo, fornecedor_id=fornecedor_id,
                            data=_data(dados.get("data")), obra_id=dados.get("obra_id") or None, **texto)
    return _com_codigo(obras._linha(con, f"SELECT id, {', '.join(_CAMPOS_PRECO)} FROM preco_mercado WHERE id=?", id))


def _com_codigo(linha: dict) -> dict:
    """`codigo`: o insumo como a base escreve (SICRO: "M0191")."""
    return linha | {"codigo": codigos.texto(linha["base"], linha["insumo"]) if linha["insumo"] is not None else None}


def listar_precos(con: sqlite3.Connection, insumo: int | None = None, termo: str = "", limite: int = 500,
                  base: str = "SINAPI") -> list[dict]:
    """Sem `insumo`, lista tudo; com ele, só os preços daquele insumo na `base` (o número sozinho não identifica)."""
    sql = f"SELECT id, {', '.join(_CAMPOS_PRECO)} FROM preco_mercado WHERE excluido_em IS NULL"
    params: list = []
    if insumo is not None:
        sql += " AND insumo=? AND base=?"
        params += [insumo, base]
    linhas = [_com_codigo(l) for l in obras._linhas(con, sql + " ORDER BY data DESC, criado_em DESC", *params)]
    palavras = [bases.normalizar(p) for p in termo.split()]
    if palavras:
        linhas = [l for l in linhas if all(p in bases.normalizar(f"{l['codigo'] or ''} {l['descricao']} {l['fornecedor']}")
                                           for p in palavras)]
    return linhas[:limite]


def excluir_preco(con: sqlite3.Connection, id: str) -> None:
    with con:
        obras._excluir(con, "preco_mercado", "id=?", id)


def comparacao(con: sqlite3.Connection, insumo: int, oficial: Decimal | None, hoje: date,
               limite_ok: Decimal | None = None, limite_atencao: Decimal | None = None,
               base: str = "SINAPI") -> tuple[regra.Comparacao, list[dict]]:
    """Preço oficial × fontes de mercado registradas para o insumo. Devolve também as fontes, com a origem de cada uma."""
    fontes = [{"tipo": l["fonte_tipo"], "preco": l["preco"], "data": l["data"], "fornecedor": l["fornecedor"] or "",
               "documento": l["documento"] or l["link"] or "", "cidade": l["cidade"] or ""}
              for l in listar_precos(con, insumo, base=base)]
    entrada = [regra.Fonte(Decimal(f["preco"]), f["tipo"], date.fromisoformat(f["data"])) for f in fontes]
    limites = configuracao.limites(con)
    return regra.comparar(oficial, entrada, hoje, Decimal(limites["mercado_ok"]) if limite_ok is None else limite_ok,
                          Decimal(limites["mercado_atencao"]) if limite_atencao is None else limite_atencao,
                          limites["mercado_meses"]), fontes


# ---------------------------------------------------------------- CUB

def listar_cub(con: sqlite3.Connection) -> list[dict]:
    return obras._linhas(con, "SELECT id, uf, mes, projeto, valor FROM cub WHERE excluido_em IS NULL ORDER BY mes DESC, uf, projeto")


def salvar_cub(con: sqlite3.Connection, dados: dict) -> dict:
    uf, mes, projeto = str(dados.get("uf") or "").upper(), str(dados.get("mes") or ""), str(dados.get("projeto") or "").strip()
    valor = obras._decimal(dados.get("valor"), "valor do CUB")
    if len(uf) != 2 or len(mes) != 7 or mes[4] != "-" or not projeto or valor <= 0:
        raise obras.Invalido("CUB: informe UF, mês (AAAA-MM), projeto-padrão (ex.: R1-N) e valor por m²")
    with con:
        obras._excluir(con, "cub", "uf=? AND mes=? AND projeto=?", uf, mes, projeto)
        id = obras._inserir(con, "cub", uf=uf, mes=mes, projeto=projeto, valor=obras._texto(valor))
    return obras._linha(con, "SELECT id, uf, mes, projeto, valor FROM cub WHERE id=?", id)


def excluir_cub(con: sqlite3.Connection, id: str) -> None:
    with con:
        obras._excluir(con, "cub", "id=?", id)


# ---------------------------------------------------------------- comparativo oficial × mercado do orçamento

def _texto(valor: Decimal | None) -> str | None:
    return None if valor is None else obras._texto(valor)


def comparativo(con: sqlite3.Connection, con_bases: sqlite3.Connection, orc_id: str, hoje: date | None = None,
                limite_ok: Decimal | None = None, limite_atencao: Decimal | None = None) -> dict:
    """Aba de mercado: cada insumo do orçamento a preço oficial × mediana de mercado, e o total da obra nos dois.

    O total "a mercado" troca o preço de todo insumo que tem preço de mercado (nota fiscal, cotação ou, sem elas,
    pesquisa na internet). Nada é gravado: é uma simulação.
    """
    hoje = hoje or date.today()
    limites = configuracao.limites(con)
    limite_ok = Decimal(limites["mercado_ok"]) if limite_ok is None else limite_ok
    limite_atencao = Decimal(limites["mercado_atencao"]) if limite_atencao is None else limite_atencao
    orc = obras._orcamento(con, orc_id)
    orcamento = obras.montar(con, orc_id)
    modo_obra = precos._modo_da_obra(con, orc)
    insumos = precos.insumos_do_orcamento(con, con_bases, orcamento)
    valores = {chave: (i["quantidade"] * (i["preco_oficial"] if i["preco_oficial"] is not None else i["preco"]))
               for chave, i in insumos.items()}
    faixa = {l.chave: l for l in abc.classificar([(k, v.quantize(Decimal("0.01"))) for k, v in valores.items()],
                                                  Decimal(limites["abc_a"]), Decimal(limites["abc_b"]))}

    from hnobra.dados import base_hn  # base_hn usa este módulo

    hn = base_hn.vigentes(con, orc["base"], orc["uf"], hoje)
    linhas, simulacao, simulacao_hn = [], {}, {}
    for chave, i in insumos.items():
        linha = {"codigo": i["codigo"], "descricao": i["descricao"], "unidade": i["unidade"], "classe": i["classe"],
                 "quantidade": obras._texto(i["quantidade"].quantize(Decimal("0.0001")).normalize()),
                 "preco_oficial": _texto(i["preco_oficial"]), "preco_orcamento": _texto(i["preco"]), "trocado": i["trocado"],
                 "valor_oficial": obras._texto(faixa[chave].valor), "faixa": faixa[chave].faixa,
                 "percentual": obras._texto(faixa[chave].percentual),
                 "referencias": [], "mediana": None, "fontes": 0, "fontes_web": 0, "mais_recente": None, "dif_pct": None, "estado": None,
                 "desatualizado": False, "indicativa": False, "pode_usar": False, "motivo": "sem preço de mercado registrado"}
        p = hn.get(i["codigo"]) if isinstance(i["codigo"], int) else None
        linha["hn"] = None if p is None else {k: p[k] for k in ("id", "preco", "origem", "rotulo_origem", "data", "validade",
                                                                 "vencido", "fonte")}
        if p is not None:
            simulacao_hn[i["codigo"]] = Decimal(p["preco"])
            # em licitação, no orçamento de venda, o preço oficial não sai (art. 23, § 2º, da Lei 14.133/2021)
            linha["pode_usar_hn"] = not (modo_obra == "licitacao" and orc["tipo"] == "venda" and i["preco_oficial"] is not None)
        else:
            linha["pode_usar_hn"] = False
        if isinstance(i["codigo"], int):
            comp, fontes = comparacao(con, i["codigo"], i["preco_oficial"], hoje, limite_ok, limite_atencao, orc["base"])
            # de onde vêm os preços da mediana (as fortes; se não houver, as da internet), para o preço HN citar
            usadas = [f for f in fontes if f["tipo"] != "web"] or fontes
            linha["referencias"] = [{"fornecedor": f["fornecedor"], "link": f["documento"] if f["tipo"] == "web" else "",
                                     "documento": "" if f["tipo"] == "web" else f["documento"], "preco": f["preco"],
                                     "unidade": i["unidade"], "data": f["data"], "tipo": f["tipo"]} for f in usadas]
            if comp.mediana is not None:
                pode, porque = regra.pode_usar_mercado(modo_obra, orc["tipo"], i["preco_oficial"] is not None, comp.fontes)
                linha |= {"mediana": _texto(comp.mediana), "fontes": comp.fontes, "fontes_web": comp.fontes_web,
                          "mais_recente": comp.mais_recente.isoformat(), "dif_pct": _texto(comp.dif_pct),
                          "estado": comp.estado, "desatualizado": comp.desatualizado, "indicativa": comp.indicativa,
                          "pode_usar": pode and comp.utilizavel, "motivo": porque or comp.motivo}
                simulacao[i["codigo"]] = comp.mediana
        linhas.append(linha)
    linhas.sort(key=lambda l: -Decimal(l["valor_oficial"]))

    # total da obra a preço oficial × a preço de mercado, item a item pela árvore das composições
    nos = obras._nos_do_banco(con, orc_id)
    bdi = {tipo: obras.calcular_bdi(c) for tipo, c in obras._componentes(con, orc_id).items()}
    modo = Modo(orc["arredondamento"])

    def total(trocas: dict[int, Decimal]):
        custos = precos._novos_custos(con, con_bases, orc, nos, trocas)
        return calcular(obras._entrada(nos, {id: c for id, (c, _) in custos.items()}), bdi, modo, obras.desconto_de(orc))

    oficial, mercado = total({}), total(simulacao)
    com_hn = {c: v for c, v in simulacao_hn.items()
              if next(l for l in linhas if l["codigo"] == c)["pode_usar_hn"]}
    a_base_hn = total(com_hn) if com_hn else oficial
    dados = {n["id"]: n for n in nos}
    itens = []
    for a, d in zip(oficial.linhas, mercado.linhas):
        if a.tipo != "item":
            continue
        n = dados[a.id]
        dif = arredondar((d.custo_unitario - a.custo_unitario) * 100 / a.custo_unitario, 2, Modo.ARREDONDAR) if a.custo_unitario else None
        estado = None
        if dif is not None and d.custo_unitario != a.custo_unitario:
            estado = "ok" if abs(dif) <= limite_ok else "atencao" if abs(dif) <= limite_atencao else "erro"
        itens.append({"id": a.id, "numero": a.numero, "codigo": n["hn_codigo"] if n["origem_tipo"] == "HN" else n["codigo"],
                      "descricao": n["descricao"], "unidade": n["unidade"], "quantidade": n["quantidade"],
                      "custo_oficial": obras._texto(a.custo_unitario), "custo_mercado": obras._texto(d.custo_unitario),
                      "total_oficial": obras._texto(a.custo_total), "total_mercado": obras._texto(d.custo_total),
                      "dif_pct": _texto(dif), "estado": estado})

    diferenca = mercado.custo_total - oficial.custo_total
    com_mercado = [l for l in linhas if l["mediana"] is not None]
    saida = {"orcamento_id": orc_id, "tipo": orc["tipo"], "modo": modo_obra, "hoje": hoje.isoformat(),
             "limite_ok": obras._texto(limite_ok), "limite_atencao": obras._texto(limite_atencao),
             "meses": limites["mercado_meses"],
             "insumos": linhas, "itens": itens,
             "totais": {"oficial": obras._texto(oficial.custo_total), "mercado": obras._texto(mercado.custo_total),
                        "diferenca": obras._texto(diferenca),
                        "dif_pct": _texto(arredondar(diferenca * 100 / oficial.custo_total, 2, Modo.ARREDONDAR)
                                          if oficial.custo_total else None),
                        "atual": orcamento["totais"]["custo_total"], "insumos": len(linhas),
                        "insumos_com_mercado": len(com_mercado),
                        "base_hn": obras._texto(a_base_hn.custo_total), "insumos_com_hn": len(simulacao_hn),
                        "cobertura_hn_pct": obras._texto(sum((Decimal(l["percentual"]) for l in linhas if l["hn"]), Decimal(0))),
                        "cobertura_pct": obras._texto(sum((Decimal(l["percentual"]) for l in com_mercado), Decimal(0)))},
             "cub": None}

    area = con.execute("SELECT area FROM obra WHERE id=?", (orc["obra_id"],)).fetchone()[0]
    cub = con.execute("SELECT mes, projeto, valor FROM cub WHERE uf=? AND excluido_em IS NULL ORDER BY mes DESC, projeto LIMIT 1",
                      (orc["uf"],)).fetchone()
    if area and Decimal(area) > 0:
        custo_m2 = arredondar(Decimal(orcamento["totais"]["custo_total"]) / Decimal(area), 2, Modo.ARREDONDAR)
        saida["cub"] = {"area": area, "custo_m2": obras._texto(custo_m2), "mes": None, "projeto": None, "valor": None,
                        "dif_pct": None}
        if cub:
            saida["cub"] |= {"mes": cub[0], "projeto": cub[1], "valor": cub[2],
                             "dif_pct": obras._texto(arredondar((custo_m2 - Decimal(cub[2])) * 100 / Decimal(cub[2]), 2,
                                                                Modo.ARREDONDAR))}
    return saida
