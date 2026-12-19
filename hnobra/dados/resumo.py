"""Aba Resumo: números macro da obra (custos, preço, impostos, lucro) e o lucro desejado.

As contas ficam em `hnobra.nucleo.resumo`; aqui só se lê o banco e se aplica o novo lucro do BDI geral.
"""

import sqlite3
from decimal import Decimal

from hnobra.dados import obras, planejamento
from hnobra.dados.obras import Invalido, _texto
from hnobra.nucleo import resumo as regra
from hnobra.nucleo.bdi import ComponentesBDI, calcular_bdi
from hnobra.nucleo.dinheiro import Modo, arredondar

ALVOS = ("margem", "bdi")


def _componentes(bdi: dict) -> ComponentesBDI:
    return ComponentesBDI(**{c: Decimal(bdi[c]) for c in ComponentesBDI.__dataclass_fields__})


def _dados(con: sqlite3.Connection, obra_id: str) -> tuple[dict, dict, dict | None]:
    obra = obras.obter_obra(con, obra_id)
    ids = {o["tipo"]: o["id"] for o in obra["orcamentos"]}
    venda = obras.montar(con, ids["venda"])
    meta = obras.montar(con, ids["meta"]) if "meta" in ids else None
    return obra, venda, meta


def _parcelas(venda: dict, bdi: dict[str, ComponentesBDI] | None = None) -> list[regra.Parcela]:
    """Uma parcela por tipo de BDI (geral primeiro), com o custo e o preço dos itens que usam aquele BDI."""
    bdi = bdi or {tipo: _componentes(v) for tipo, v in venda["bdi"].items()}
    custo = {t: Decimal("0.00") for t in bdi}
    preco = {t: Decimal("0.00") for t in bdi}
    for l in venda["linhas"]:
        if l["tipo"] == "item":
            custo[l["bdi_tipo"]] += Decimal(l["custo_total"])
            preco[l["bdi_tipo"]] += Decimal(l["preco_total"])
    ordem = ["geral"] + [t for t in bdi if t != "geral"]
    return [regra.Parcela(bdi[t], custo[t], preco[t]) for t in ordem if t == "geral" or custo[t]]


def _custos_por_classe(venda: dict) -> dict[str, Decimal]:
    fator = obras._fatores(venda)
    total = {"material": Decimal("0.00"), "mao_obra": Decimal("0.00"), "equipamento": Decimal("0.00")}
    for l in venda["linhas"]:
        if l["tipo"] != "item":
            continue
        qtd = Decimal(l["quantidade"]) * fator[l["id"]]
        for classe in total:
            total[classe] += arredondar(Decimal(l[f"custo_{classe}"] or 0) * qtd, 2, Modo.ARREDONDAR)
    return total


def _numeros(r: regra.Resumo) -> dict:
    return {"custo_direto": _texto(r.custo_direto), "preco_venda": _texto(r.preco_venda), "valor_bdi": _texto(r.valor_bdi),
            "custo_meta": _texto(r.custo_meta), "meta_estimado": r.meta_estimado, "tributos": _texto(r.tributos),
            "despesas_indiretas": _texto(r.despesas_indiretas), "lucro": _texto(r.lucro),
            "lucro_pct": None if r.lucro_pct is None else _texto(r.lucro_pct)}


def _prazo(con: sqlite3.Connection, obra_id: str) -> dict | None:
    if not planejamento._tarefas(con, obra_id):
        return None
    return planejamento.plano(con, obra_id)["prazo"]


def resumo(con: sqlite3.Connection, obra_id: str) -> dict:
    obra, venda, meta = _dados(con, obra_id)
    r = regra.resumir(_parcelas(venda), Decimal(meta["totais"]["custo_total"]) if meta else None)
    classes = _custos_por_classe(venda)
    area = Decimal(obra["area"]) if obra.get("area") else None

    def por_m2(valor: Decimal) -> str | None:
        return _texto(arredondar(valor / area, 2, Modo.ARREDONDAR)) if area else None

    meta_classes = _custos_por_classe(meta) if meta else classes
    lado_venda = {"material": venda["totais"]["preco_total_material"], "mao_obra": venda["totais"]["preco_total_mao_obra"],
                  "total": venda["totais"]["preco_total"]}
    lado_meta = {c: _texto(v) for c, v in meta_classes.items()} | {"total": _texto(r.custo_meta), "estimado": meta is None}
    return {"obra_id": obra_id, "venda_id": venda["id"], "meta_id": meta["id"] if meta else None,
            "venda": lado_venda, "meta": lado_meta,
            "base": venda["base"], "uf": venda["uf"], "mes": venda["mes"], "regime": venda["regime"],
            "custo_material": _texto(classes["material"]), "custo_mao_obra": _texto(classes["mao_obra"]),
            "custo_equipamento": _texto(classes["equipamento"]),
            "preco_material": venda["totais"]["preco_total_material"],
            "preco_mao_obra": venda["totais"]["preco_total_mao_obra"],
            "bdi_pct": venda["bdi"]["geral"]["bdi"], "lucro_bdi_pct": venda["bdi"]["geral"]["lucro"],
            "area": obra.get("area") or None, "custo_m2": por_m2(r.custo_meta), "preco_m2": por_m2(r.preco_venda),
            "prazo": _prazo(con, obra_id), "cub": _cub(con, venda["uf"], por_m2(r.preco_venda), por_m2(r.custo_meta))} | _numeros(r)


def _cub(con: sqlite3.Connection, uf: str, preco_m2: str | None, custo_m2: str | None) -> dict | None:
    """Conferência com o CUB do mês mais recente cadastrado na UF (Mercado › CUB): preço e custo por m² da obra contra
    cada projeto-padrão. Na obra particular é a régua do mercado; o CUB não inclui fundação, BDI e outros itens da NBR
    12721, então a diferença é para ler, não para igualar."""
    if not preco_m2:
        return None
    linhas = con.execute("""SELECT mes, projeto, valor FROM cub WHERE uf=? AND excluido_em IS NULL
                            AND mes=(SELECT MAX(mes) FROM cub WHERE uf=? AND excluido_em IS NULL) ORDER BY projeto""",
                         (uf, uf)).fetchall()

    def dif(valor_m2: str | None, cub: Decimal) -> str | None:
        return None if not valor_m2 else _texto(arredondar((Decimal(valor_m2) - cub) * 100 / cub, 2, Modo.ARREDONDAR))

    opcoes = [{"mes": m, "projeto": p, "valor": v, "dif_preco_pct": dif(preco_m2, Decimal(v)),
               "dif_custo_pct": dif(custo_m2, Decimal(v))} for m, p, v in linhas if Decimal(v) > 0]
    return opcoes[0] | {"opcoes": opcoes} if opcoes else None


def lucro_desejado(con: sqlite3.Connection, obra_id: str, dados: dict) -> dict:
    """`dados`: {alvo: "margem" (lucro real em % do preço) | "bdi" (BDI geral total), valor, aplicar}.

    Sem `aplicar`, só simula: mostra o lucro do BDI e os números de depois. Com `aplicar`, grava o novo lucro no BDI
    geral do orçamento de venda (o resto do BDI não muda).
    """
    alvo = obras._escolha(dados.get("alvo", ""), ALVOS, "alvo")
    valor = obras._decimal(dados.get("valor"), "valor")
    obra, venda, meta = _dados(con, obra_id)
    parcelas = _parcelas(venda)
    custo_meta = Decimal(meta["totais"]["custo_total"]) if meta else None
    geral = parcelas[0].bdi
    try:
        desconto = Decimal(venda.get("desconto") or "0")
        lucro = (regra.lucro_para_margem(parcelas, custo_meta, valor, desconto) if alvo == "margem"
                 else regra.lucro_para_bdi(geral, valor))
    except ValueError as erro:
        raise Invalido(str(erro)) from erro
    novo = ComponentesBDI(**{**geral.__dict__, "lucro": lucro})
    bdi_novo = calcular_bdi(novo)
    # previsão: o preço do BDI geral muda na proporção do novo BDI (cada item é arredondado depois, ao aplicar)
    p0 = parcelas[0]
    preco_geral = arredondar(p0.custo_direto * (1 + bdi_novo / 100) * (1 - desconto / 100), 2, Modo.ARREDONDAR)
    depois = regra.resumir([regra.Parcela(novo, p0.custo_direto, preco_geral)] + parcelas[1:], custo_meta)
    antes = regra.resumir(parcelas, custo_meta)
    aplicar = bool(dados.get("aplicar"))
    if aplicar:
        obras.salvar_bdi(con, venda["id"], {"geral": {"lucro": _texto(lucro)}})
    return {"alvo": alvo, "valor": _texto(valor), "lucro_bdi": _texto(lucro), "bdi": _texto(bdi_novo),
            "antes": _numeros(antes), "depois": _numeros(depois), "aplicado": aplicar}
