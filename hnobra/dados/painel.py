"""Painel da obra: três sinais para ver de longe como cada obra está — prazo, custo e compras/restrições.

Cada sinal diz o estado (ok, atencao, problema; None quando ainda não se aplica), um valor curto, uma frase e a aba
onde agir. A fase diz em que ponto a obra está: orçamento, planejada (cronograma sem medição) ou em obra.
"""

import sqlite3
from datetime import date
from decimal import Decimal

from hnobra.relatorios.apresentacao import moeda
from hnobra.dados import acompanhamento, curto_prazo, obras, planejamento, resumo
from hnobra.dados.obras import _linhas

LUCRO_ATENCAO = Decimal(5)   # lucro previsto (% do preço) abaixo disso pede atenção; negativo é problema


def _br(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


def _num(v) -> str:
    return f"{Decimal(v):.2f}".replace(".", ",")


def _sinal(estado, valor, texto, aba):
    return {"estado": estado, "valor": valor, "texto": texto, "aba": aba}


def painel(con: sqlite3.Connection, con_bases: sqlite3.Connection, obra_id: str, hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    obra = obras.obter_obra(con, obra_id)
    tem_cronograma = bool(planejamento._tarefas(con, obra_id))
    medida = bool(_linhas(con, "SELECT id FROM avanco WHERE obra_id=? AND excluido_em IS NULL AND data<=? LIMIT 1",
                          obra_id, hoje.isoformat()))
    com_gasto = bool(_linhas(con, "SELECT id FROM gasto_real WHERE obra_id=? AND excluido_em IS NULL LIMIT 1", obra_id))
    fase = "em_obra" if medida or com_gasto else ("planejada" if tem_cronograma else "orcamento")
    sit = acompanhamento.situacao(con, obra_id, hoje) if tem_cronograma and fase == "em_obra" else None

    # prazo
    if not tem_cronograma:
        prazo = _sinal(None, "sem cronograma", "Gere o cronograma para ver prazo, equipe e compras.", "planejamento")
    elif sit and sit["projecao"]:
        pj, est = sit["projecao"], sit["estados"]["prazo"]
        atraso = pj["atraso_dias"]
        estado = "problema" if atraso > 7 or est == "problema" else ("atencao" if atraso > 0 or est == "atencao" else "ok")
        texto = (f"{atraso} dias depois do combinado ({_br(pj['termino_base'])})" if atraso > 0
                 else f"no prazo combinado ({_br(pj['termino_base'])})")
        ind = sit["indicadores"]
        prazo = _sinal(estado, f"término {_br(pj['termino_projetado'])}",
                       f"{texto}; feito {_num(ind['fisico_real'])}% de {_num(ind['fisico_previsto'])}% previsto.",
                       "acompanhamento")
    else:
        termino = planejamento.plano(con, obra_id)["prazo"]["termino"]
        bases = _linhas(con, "SELECT id FROM linha_base WHERE obra_id=? AND excluido_em IS NULL ORDER BY criado_em DESC",
                        obra_id)
        if bases and termino:
            desvio = (planejamento.plano(con, obra_id, bases[0]["id"]).get("base") or {}).get("desvio_dias") or 0
            estado = "atencao" if desvio > 0 else "ok"
            texto = (f"{desvio} dias úteis depois da linha de base" if estado == "atencao"
                     else "obra não iniciada; cronograma igual à linha de base")
        else:
            estado, texto = "ok", "obra não iniciada; salve a linha de base quando o cliente aprovar"
        prazo = _sinal(estado, f"término {_br(termino)}" if termino else "sem datas", texto, "planejamento")

    # custo
    if sit and com_gasto and sit["indicadores"]["idc"] is not None:
        ind = sit["indicadores"]
        estado = sit["estados"]["custo"]
        custo = _sinal(estado, f"IDC {_num(ind['idc'])}",
                       f"custo final previsto R$ {moeda(ind['custo_final'])} para meta de R$ {moeda(ind['meta'])}.",
                       "acompanhamento")
    else:
        try:
            r = resumo.resumo(con, obra_id)
        except obras.Invalido:
            r = None
        if r and r.get("lucro_pct") is not None:
            lucro = Decimal(r["lucro_pct"])
            estado = "problema" if lucro < 0 else ("atencao" if lucro < LUCRO_ATENCAO else "ok")
            texto = ("custo meta estimado pela venda; crie o orçamento meta" if r["meta"].get("estimado")
                     else f"venda R$ {moeda(r['preco_venda'])} · custo meta R$ {moeda(r['custo_meta'])}")
            custo = _sinal(estado, f"lucro previsto {_num(lucro)}%", texto, "resumo")
        else:
            custo = _sinal(None, "sem orçamento", "Monte o orçamento de venda.", "orcamento")

    # compras e restrições das próximas semanas
    if not tem_cronograma:
        compras = _sinal(None, "sem cronograma", "Sem datas não há quando comprar.", "planejamento")
    else:
        la = curto_prazo.lookahead(con, con_bases, obra_id, hoje, curto_prazo.SEMANAS_PADRAO, hoje)["resumo"]
        atrasadas, vencidas, abertas = la["compras_atrasadas"], la["vencidas"], la["restricoes_abertas"]
        estado = "problema" if atrasadas or vencidas else ("atencao" if abertas else "ok")
        partes = []
        if atrasadas:
            partes.append(f"{atrasadas} compra{'s' if atrasadas > 1 else ''} atrasada{'s' if atrasadas > 1 else ''}")
        if vencidas:
            partes.append(f"{vencidas} serviço{'s' if vencidas > 1 else ''} com restrição vencida")
        if abertas and not vencidas:
            partes.append(f"{abertas} restrição{'ões' if abertas > 1 else ''} aberta{'s' if abertas > 1 else ''}")
        compras = _sinal(estado, "em dia" if estado == "ok" else partes[0],
                         "; ".join(partes) + "." if partes else "nada atrasado nas próximas 6 semanas.",
                         "suprimentos" if atrasadas else "curto-prazo")
    return {"obra_id": obra_id, "nome": obra["nome"], "fase": fase, "prazo": prazo, "custo": custo, "compras": compras}


def todas(con: sqlite3.Connection, con_bases: sqlite3.Connection, hoje: date | None = None) -> list[dict]:
    """Painel de cada obra, da alterada mais recentemente para a mais antiga."""
    ids = [o["id"] for o in _linhas(con, "SELECT id FROM obra WHERE excluido_em IS NULL ORDER BY alterado_em DESC")]
    return [painel(con, con_bases, i, hoje) for i in ids]
