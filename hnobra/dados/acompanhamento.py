"""Acompanhamento da obra: avanço físico por tarefa, gastos reais, previsto × real, projeção e reprogramação.

O previsto vem da linha de base (a mais recente, ou a escolhida); sem linha de base, do cronograma atual. O valor de
cada tarefa é o custo do orçamento meta ligado a ela, então o “real” se compara sempre com o meta (regra 4).
"""

import sqlite3
from datetime import date, timedelta
from decimal import Decimal

from hnobra.dados import obras, planejamento
from hnobra.dados.obras import Invalido, NaoEncontrado, _excluir, _inserir, _linha, _linhas, _texto
from hnobra.nucleo import acompanhamento as regra, fisico

CATEGORIAS = {"material": "Material", "mao_obra": "Mão de obra", "equipamento": "Equipamento",
              "servico": "Serviço / empreitada", "outro": "Outro"}
TOLERANCIA = Decimal(10)   # pontos percentuais de atraso de uma tarefa antes de virar “problema”


def _br(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _folhas(pl: dict) -> list[dict]:
    return [t for t in pl["tarefas"] if t["tipo"] != "resumo"]


def _base(con: sqlite3.Connection, obra_id: str, base_id: str | None) -> dict | None:
    if base_id:
        return planejamento._copia_da_base(con, obra_id, base_id) | {"id": base_id}
    linhas = _linhas(con, "SELECT id FROM linha_base WHERE obra_id=? AND excluido_em IS NULL ORDER BY criado_em DESC",
                     obra_id)
    return planejamento._copia_da_base(con, obra_id, linhas[0]["id"]) | {"id": linhas[0]["id"]} if linhas else None


# ---------------------------------------------------------------- lançamentos

def lancar_avanco(con: sqlite3.Connection, obra_id: str, dados: dict) -> dict:
    """Avanço acumulado (% do serviço da tarefa) medido na data. Na mesma data, corrige o lançamento anterior."""
    obras.obter_obra(con, obra_id)
    dia = planejamento._data(dados.get("data"), "data da medição")
    lista = dados.get("avancos")
    if not isinstance(lista, list) or not lista:
        raise Invalido("informe o avanço de pelo menos uma tarefa")
    pl = planejamento.plano(con, obra_id)
    por_id = {t["id"]: t for t in _folhas(pl)}
    novos = []
    for a in lista:
        t = por_id.get(a.get("tarefa_id"))
        if not t:
            raise Invalido("tarefa não encontrada neste cronograma (resumos não recebem avanço)")
        pct = obras._decimal(a.get("percentual"), f"avanço de {t['numero']}")
        if pct > 100:
            raise Invalido(f"avanço de {t['numero']} {t['nome']}: no máximo 100%")
        outros = _linhas(con, "SELECT data, percentual FROM avanco WHERE tarefa_id=? AND data<>? AND excluido_em IS NULL",
                         t["id"], dia.isoformat())
        antes = [Decimal(o["percentual"]) for o in outros if o["data"] < dia.isoformat()]
        depois = [(o["data"], Decimal(o["percentual"])) for o in outros if o["data"] > dia.isoformat()]
        if antes and pct < max(antes):
            raise Invalido(f"{t['numero']} {t['nome']}: o avanço é acumulado e já tinha {_texto(max(antes))}% "
                           f"antes de {_br(dia)}; corrija a medição anterior se ela estava errada")
        if any(p < pct for _, p in depois):
            d, p = min(depois)
            raise Invalido(f"{t['numero']} {t['nome']}: em {_br(date.fromisoformat(d))} já está lançado {_texto(p)}%, "
                           f"menos que {_texto(pct)}%")
        inicio_real = a.get("inicio_real")
        if inicio_real:
            inicio_real = planejamento._data(inicio_real, "início real").isoformat()
        elif pct > 0 and t["inicio"]:
            inicio_real = min(t["inicio"], dia.isoformat())
        novos.append((t["id"], pct, inicio_real, str(a.get("observacao") or "").strip() or None))
    with con:
        for tarefa_id, pct, inicio_real, obs in novos:
            _excluir(con, "avanco", "tarefa_id=? AND data=?", tarefa_id, dia.isoformat())
            _inserir(con, "avanco", obra_id=obra_id, tarefa_id=tarefa_id, data=dia.isoformat(), percentual=_texto(pct),
                     inicio_real=inicio_real if pct > 0 else None, observacao=obs)
    return situacao(con, obra_id, dia)


def excluir_avanco(con: sqlite3.Connection, avanco_id: str) -> dict:
    a = _linha(con, "SELECT obra_id, data FROM avanco WHERE id=? AND excluido_em IS NULL", avanco_id)
    with con:
        _excluir(con, "avanco", "id=?", avanco_id)
    return situacao(con, a["obra_id"], date.fromisoformat(a["data"]))


def lancar_gasto(con: sqlite3.Connection, obra_id: str, dados: dict) -> dict:
    """Gasto real da obra (nota, recibo, folha): data, valor, categoria e, se quiser, a tarefa."""
    obras.obter_obra(con, obra_id)
    dia = planejamento._data(dados.get("data"), "data do gasto")
    descricao = str(dados.get("descricao") or "").strip()
    if not descricao:
        raise Invalido("descreva o gasto (ex.: concreto usinado, folha da semana)")
    valor = obras._decimal(dados.get("valor"), "valor do gasto")
    if valor <= 0:
        raise Invalido("valor do gasto: maior que zero")
    categoria = dados.get("categoria") or "outro"
    if categoria not in CATEGORIAS:
        raise Invalido(f"categoria: use uma de {', '.join(CATEGORIAS.values())}")
    tarefa_id = dados.get("tarefa_id") or None
    if tarefa_id and not _linhas(con, "SELECT id FROM tarefa WHERE id=? AND obra_id=? AND excluido_em IS NULL",
                                 tarefa_id, obra_id):
        raise Invalido("tarefa do gasto não encontrada nesta obra")
    with con:
        _inserir(con, "gasto_real", obra_id=obra_id, data=dia.isoformat(), descricao=descricao, categoria=categoria,
                 valor=_texto(valor), tarefa_id=tarefa_id, fornecedor=str(dados.get("fornecedor") or "").strip() or None,
                 documento=str(dados.get("documento") or "").strip() or None)
    return situacao(con, obra_id, max(dia, date.today()))


def excluir_gasto(con: sqlite3.Connection, gasto_id: str) -> dict:
    g = _linha(con, "SELECT obra_id FROM gasto_real WHERE id=? AND excluido_em IS NULL", gasto_id)
    with con:
        _excluir(con, "gasto_real", "id=?", gasto_id)
    return situacao(con, g["obra_id"], date.today())


# ---------------------------------------------------------------- previsto × real

class _Previsto:
    """Distribuição prevista de cada tarefa (pela linha de base, ou pelo cronograma atual sem ela)."""

    def __init__(self, con: sqlite3.Connection, obra_id: str, base: dict | None):
        self.p = planejamento._Plano(con, obra_id)
        self.base = base
        self._cache: dict[str, tuple[list[date], list[Decimal]]] = {}

    def dias(self, tarefa_id: str) -> tuple[list[date], list[Decimal]]:
        if tarefa_id in self._cache:
            return self._cache[tarefa_id]
        bruta = self.p.por_id.get(tarefa_id)
        b = (self.base or {}).get("tarefas", {}).get(tarefa_id) if self.base else None
        if b and self.p.linha:
            linha = self.p.linha
            ini, fim = linha.indice(date.fromisoformat(b["inicio"])), linha.indice(date.fromisoformat(b["termino"]))
            externa = bool(bruta["externa"]) if bruta else False
            rend = linha.rendimentos(ini, fim + 1, externa) if fim >= ini else []
            r = ([d for d, _ in rend], fisico.pesos([x for _, x in rend], bruta["curva"] if bruta else "linear")) \
                if rend and sum((x for _, x in rend), Decimal(0)) > 0 else ([date.fromisoformat(b["inicio"])], [Decimal(1)])
        elif not self.base and bruta and self.p.cpm:
            r = self.p.distribuicao(bruta)
        else:
            r = ([], [])
        total = sum(r[1], Decimal(0))
        if total > 0:  # pesos são rendimentos do dia; a fração prevista é a parte de cada dia no total
            r = (r[0], [x / total for x in r[1]])
        self._cache[tarefa_id] = r
        return r

    def fracao(self, tarefa_id: str, corte: date) -> Decimal:
        dias, pesos = self.dias(tarefa_id)
        return sum((p for d, p in zip(dias, pesos) if d <= corte), Decimal(0))


def situacao(con: sqlite3.Connection, obra_id: str, corte: date | None = None, base_id: str | None = None) -> dict:
    """Previsto × real na data de corte: por tarefa, índices da obra, curva S, gastos e projeção do término."""
    corte = corte or date.today()
    pl = planejamento.plano(con, obra_id)
    base = _base(con, obra_id, base_id)
    prev = _Previsto(con, obra_id, base)
    avancos = planejamento.avancos_ate(con, obra_id, corte)
    folhas = _folhas(pl)
    meta_total = sum((Decimal(t["custo_meta"]) for t in folhas), Decimal(0))

    def valores(dia: date, av: dict) -> tuple[Decimal, Decimal]:
        pv = sum((Decimal(t["custo_meta"]) * prev.fracao(t["id"], dia) for t in folhas), Decimal(0))
        ev = sum((Decimal(t["custo_meta"]) * av[t["id"]]["percentual"] / 100 for t in folhas if t["id"] in av), Decimal(0))
        return pv, ev

    linhas = []
    for t in folhas:
        meta = Decimal(t["custo_meta"])
        previsto = (prev.fracao(t["id"], corte) * 100).quantize(Decimal("0.1"))
        a = avancos.get(t["id"])
        real = a["percentual"] if a else Decimal(0)
        atraso = previsto - real
        estado = "ok" if atraso <= 0 else ("atencao" if atraso <= TOLERANCIA else "problema")
        b = (base or {}).get("tarefas", {}).get(t["id"]) if base else None
        linhas.append({"id": t["id"], "numero": t["numero"], "nome": t["nome"], "custo_meta": _texto(meta),
                       "previsto": _texto(previsto), "real": _texto(real), "estado": estado,
                       "inicio_base": b["inicio"] if b else t["inicio"], "termino_base": b["termino"] if b else t["termino"],
                       "inicio": t["inicio"], "termino": t["termino"], "medido_em": a["data"] if a else None})

    gastos = _linhas(con, "SELECT id, data, descricao, categoria, valor, tarefa_id, fornecedor, documento FROM gasto_real "
                          "WHERE obra_id=? AND excluido_em IS NULL ORDER BY data DESC, criado_em DESC", obra_id)
    real_total = sum((Decimal(g["valor"]) for g in gastos if g["data"] <= corte.isoformat()), Decimal(0))
    pv, ev = valores(corte, avancos)
    ind = regra.indicadores(meta_total, pv, ev, real_total)

    # curva S: real nas datas de medição (e no corte); previsto semana a semana pela linha de base
    medicoes = sorted({r["data"] for r in _linhas(con, "SELECT DISTINCT data FROM avanco WHERE obra_id=? AND data<=? "
                                                       "AND excluido_em IS NULL", obra_id, corte.isoformat())})
    curva = []
    for d in medicoes + ([corte.isoformat()] if corte.isoformat() not in medicoes else []):
        dia = date.fromisoformat(d)
        p_, e_ = valores(dia, planejamento.avancos_ate(con, obra_id, dia))
        curva.append({"data": d, "previsto": _texto(_pct(p_, meta_total)), "real": _texto(_pct(e_, meta_total))})
    inicio_base = date.fromisoformat(base["inicio"]) if base else (date.fromisoformat(pl["prazo"]["inicio"]) if pl["prazo"] else None)
    termino_base = date.fromisoformat(base["termino"]) if base else (date.fromisoformat(pl["prazo"]["termino"]) if pl["prazo"] else None)
    prevista = []
    if inicio_base and termino_base:
        dia = inicio_base
        while True:
            prevista.append({"data": dia.isoformat(), "previsto": _texto(_pct(valores(dia, {})[0], meta_total))})
            if dia >= termino_base:
                break
            dia = min(dia + timedelta(days=7), termino_base)

    projetado = planejamento.plano(con, obra_id, corte=corte)["prazo"] if folhas else None
    projecao = None
    if termino_base and projetado:
        fim = date.fromisoformat(projetado["termino"])
        projecao = {"termino_base": termino_base.isoformat(), "termino_atual": pl["prazo"]["termino"],
                    "termino_projetado": fim.isoformat(), "atraso_dias": (fim - termino_base).days}
    return {"obra_id": obra_id, "corte": corte.isoformat(),
            "base": {"id": base["id"], "nome": base["nome"]} if base else None,
            "status_em": pl.get("status_em"),
            "indicadores": {k: (_texto(v) if isinstance(v, Decimal) else v) for k, v in ind.items()},
            "estados": {"prazo": regra.situacao(ind["idp"]), "custo": regra.situacao(ind["idc"])},
            "tarefas": linhas, "curva": curva, "curva_prevista": prevista,
            "gastos": [g | {"rotulo": CATEGORIAS.get(g["categoria"], g["categoria"])} for g in gastos],
            "gastos_por_categoria": {c: _texto(sum((Decimal(g["valor"]) for g in gastos if g["categoria"] == c), Decimal(0)))
                                     for c in CATEGORIAS},
            "categorias": CATEGORIAS, "projecao": projecao}


def _pct(valor: Decimal, total: Decimal) -> Decimal:
    return (valor / total * 100).quantize(Decimal("0.01")) if total > 0 else Decimal("0.00")


# ---------------------------------------------------------------- reprogramação

def reprogramar(con: sqlite3.Connection, obra_id: str, dados: dict) -> dict:
    """Refaz o cronograma a partir da data de corte, com o avanço lançado até ela. Prévia primeiro; ao aplicar,
    guarda o cronograma de antes como linha de base e passa a contar o avanço até a data de corte."""
    corte = planejamento._data(dados.get("data"), "data de corte")
    antes = planejamento.plano(con, obra_id)
    if not antes["prazo"]:
        raise Invalido("não há cronograma para reprogramar")
    depois = planejamento.plano(con, obra_id, corte=corte)
    if not dados.get("aplicar"):
        return {"corte": corte.isoformat(), "termino_antes": antes["prazo"]["termino"],
                "termino_depois": depois["prazo"]["termino"],
                "atraso_dias": (date.fromisoformat(depois["prazo"]["termino"])
                                - date.fromisoformat(antes["prazo"]["termino"])).days}
    planejamento.salvar_base(con, obra_id, {"nome": f"Antes da reprogramação de {_br(corte)}"})
    cfg = planejamento._config(con, obra_id)
    cfg["status_em"] = corte.isoformat()
    with con:
        planejamento._gravar_config(con, obra_id, cfg)
    return planejamento.plano(con, obra_id)
