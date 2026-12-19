"""Planilhas anexadas à obra (licitação, orçamento anterior): ler, comparar com o orçamento e levar os itens.

A leitura em si é regra pura (`hnobra.nucleo.planilha`); aqui se abre o arquivo, guarda-se o mapa de colunas
escolhido (`anexo.planilha`) e se monta a comparação. Os itens só entram no orçamento pela mesma prévia do pacote de
troca: “levar” cria uma proposta (tabela `leitura_ia`, modelo "planilha") e a prévia decide.
"""

import csv
import io
import json
import sqlite3
from decimal import Decimal
from pathlib import Path

from hnobra.dados import contexto, obras
from hnobra.dados.obras import Invalido, _atualizar, _inserir
from hnobra.nucleo import planilha as regra
from hnobra.nucleo.dinheiro import Modo, arredondar

MAX_LINHAS = 5000
MOSTRAR = 60  # linhas que a tela mostra para o engenheiro conferir o mapa


def _abrir(caminho: Path, nome: str) -> dict[str, list[list]]:
    """Abas e células (valores, não fórmulas). Arquivo que não abre vira erro claro."""
    extensao = Path(nome).suffix.lower()
    if extensao == ".csv":
        bruto = caminho.read_bytes()
        for codificacao in ("utf-8-sig", "cp1252"):
            try:
                texto = bruto.decode(codificacao)
                break
            except UnicodeDecodeError:
                continue
        separador = ";" if texto.count(";") >= texto.count(",") else ","
        return {"CSV": [linha for linha in csv.reader(io.StringIO(texto), delimiter=separador)][:MAX_LINHAS]}
    if extensao not in (".xlsx", ".xlsm"):
        raise Invalido("só planilhas .xlsx, .xlsm ou .csv são lidas; .xls antigo: abra no Excel e salve como .xlsx")
    from openpyxl import load_workbook
    try:
        wb = load_workbook(caminho, read_only=True, data_only=True)
    except Exception as erro:  # noqa: BLE001 - qualquer falha de leitura vira mensagem
        raise Invalido(f"a planilha não abriu ({erro.__class__.__name__}); confira se não está protegida por senha") from erro
    try:
        abas = {}
        for ws in wb.worksheets:
            linhas = []
            for linha in ws.iter_rows(values_only=True):
                linhas.append(list(linha))
                if len(linhas) >= MAX_LINHAS:
                    break
            abas[ws.title] = linhas
        return abas
    finally:
        wb.close()


def _escolha(con: sqlite3.Connection, anexo_id: str) -> dict | None:
    a = contexto._anexo(con, anexo_id)
    return json.loads(a["planilha"]) if a["planilha"] else None


def _ler(con: sqlite3.Connection, pasta_dados: Path, anexo_id: str, pedido: dict | None = None):
    anexo, caminho = contexto.caminho(con, pasta_dados, anexo_id)
    if not anexo["planilha"]:
        raise Invalido(f"“{anexo['nome']}” não é planilha (.xlsx, .xlsm ou .csv)")
    abas = _abrir(caminho, anexo["nome"])
    escolha = pedido or _escolha(con, anexo_id) or {}
    aba = escolha.get("aba") if escolha.get("aba") in abas else None
    if aba is None:  # a aba com cabeçalho reconhecível; senão a primeira
        aba = next((n for n, l in abas.items() if regra.sugerir_mapa(l)[0]), next(iter(abas)))
    linhas = abas[aba]
    mapa, inicio = regra.sugerir_mapa(linhas)
    if escolha.get("mapa") and (pedido or escolha.get("aba") == aba):
        mapa = {k: int(v) for k, v in escolha["mapa"].items() if k in regra.CAMPOS and v not in (None, "")}
        inicio = int(escolha.get("inicio", inicio))
    return anexo, abas, aba, linhas, mapa, inicio


def _texto(d: Decimal | None) -> str | None:
    return None if d is None else obras._texto(d)


def _leitura_publica(r: regra.Leitura) -> dict:
    return {"itens": [{"linha": i.linha, "item": i.item, "codigo": i.codigo, "base": i.base, "descricao": i.descricao,
                       "unidade": i.unidade, "quantidade": _texto(i.quantidade), "preco_unitario": _texto(i.preco_unitario),
                       "total": _texto(i.total), "etapa": i.etapa, "subetapa": i.subetapa} for i in r.itens],
            "etapas": [{"linha": e.linha, "item": e.item, "descricao": e.descricao} for e in r.etapas],
            "ignoradas": r.ignoradas, "erros": r.erros, "total": _texto(r.total)}


def _interpretar(linhas, mapa, inicio) -> regra.Leitura:
    try:
        return regra.interpretar(linhas, mapa, inicio)
    except ValueError as erro:
        raise Invalido(str(erro)) from erro


def ler(con: sqlite3.Connection, pasta_dados: Path, anexo_id: str) -> dict:
    """Abas, primeiras linhas, mapa (o guardado ou o sugerido) e o que o programa entendeu com ele."""
    anexo, abas, aba, linhas, mapa, inicio = _ler(con, pasta_dados, anexo_id)
    leitura = _leitura_publica(_interpretar(linhas, mapa, inicio)) if {"descricao", "unidade", "quantidade"} <= set(mapa) else None
    largura = max((len(l) for l in linhas[:MOSTRAR]), default=0)
    return {"anexo": anexo, "abas": list(abas), "aba": aba, "mapa": mapa, "inicio": inicio, "guardado": bool(_escolha(con, anexo_id)),
            "campos": [{"campo": c, "rotulo": regra.ROTULOS[c]} for c in regra.CAMPOS], "colunas": largura,
            "linhas": [[regra.texto(c) for c in l] for l in linhas[:MOSTRAR]], "total_linhas": len(linhas),
            "leitura": leitura}


def guardar(con: sqlite3.Connection, pasta_dados: Path, anexo_id: str, pedido: dict) -> dict:
    """Guarda a aba, a linha de início e o mapa de colunas escolhidos pelo engenheiro."""
    _, _, aba, linhas, mapa, inicio = _ler(con, pasta_dados, anexo_id, pedido)
    _interpretar(linhas, mapa, inicio)
    with con:
        _atualizar(con, "anexo", anexo_id, planilha=json.dumps({"aba": aba, "inicio": inicio, "mapa": mapa}))
    return ler(con, pasta_dados, anexo_id)


def _leitura(con, pasta_dados, anexo_id) -> tuple[dict, regra.Leitura]:
    anexo, _, _, linhas, mapa, inicio = _ler(con, pasta_dados, anexo_id)
    return anexo, _interpretar(linhas, mapa, inicio)


def _pct(nosso: Decimal | None, deles: Decimal | None) -> str | None:
    if nosso is None or not deles:
        return None
    return obras._texto(arredondar((nosso - deles) * 100 / deles, 2, Modo.ARREDONDAR))


def comparar(con: sqlite3.Connection, pasta_dados: Path, anexo_id: str, orc_id: str) -> dict:
    """Cada item da planilha ao lado do item do orçamento com o mesmo código da base (na ordem em que aparecem).

    Venda: compara preço unitário com BDI. Meta: compara com o custo unitário da HN (sem BDI).
    Diferença em % = (nosso − planilha) ÷ planilha.
    """
    anexo, r = _leitura(con, pasta_dados, anexo_id)
    if r.erros:
        raise Invalido("a planilha tem linhas ilegíveis; corrija o mapa ou o arquivo: " + " · ".join(r.erros[:10]))
    orc = obras.montar(con, orc_id)
    if orc["obra_id"] != anexo["obra_id"]:
        raise Invalido("o orçamento é de outra obra")
    campo = "preco_unitario" if orc["tipo"] == "venda" else "custo_unitario"
    total_campo = "preco_total" if orc["tipo"] == "venda" else "custo_total"
    livres: dict[int, list[dict]] = {}
    for l in orc["linhas"]:
        if l["tipo"] == "item" and (l["origem"] or {}).get("tipo") != "HN":
            codigo = (l["origem"] or {}).get("codigo")
            if isinstance(codigo, int) and codigo:
                livres.setdefault(codigo, []).append(l)
    linhas, casados = [], set()
    for i in r.itens:
        cod = regra.codigo_da_base(i.codigo, i.base, orc["base"])
        nosso = livres.get(cod, []).pop(0) if cod in livres and livres[cod] else None
        if nosso:
            casados.add(nosso["id"])
        n_unit = Decimal(nosso[campo]) if nosso else None
        n_qtd = Decimal(nosso["quantidade"]) if nosso else None
        linhas.append({"linha": i.linha, "item": i.item, "codigo": i.codigo, "base": i.base, "descricao": i.descricao,
                       "unidade": i.unidade, "quantidade": _texto(i.quantidade), "unitario": _texto(i.preco_unitario),
                       "total": _texto(i.total), "etapa": i.etapa,
                       "nosso": {"id": nosso["id"], "numero": nosso["numero"], "descricao": nosso["descricao"],
                                 "unidade": nosso["unidade"], "quantidade": nosso["quantidade"], "unitario": nosso[campo],
                                 "total": nosso[total_campo]} if nosso else None,
                       "unidade_diferente": bool(nosso) and nosso["unidade"].upper().replace("²", "2").replace("³", "3")
                       != i.unidade.upper().replace("²", "2").replace("³", "3"),
                       "dif_quantidade_pct": _pct(n_qtd, i.quantidade), "dif_unitario_pct": _pct(n_unit, i.preco_unitario)})
    so_nosso = [{"id": l["id"], "numero": l["numero"], "codigo": str((l["origem"] or {}).get("codigo") or ""),
                 "descricao": l["descricao"], "unidade": l["unidade"], "quantidade": l["quantidade"], "unitario": l[campo],
                 "total": l[total_campo]}
                for l in orc["linhas"] if l["tipo"] == "item" and l["id"] not in casados]
    casado_planilha = sum((Decimal(x["total"]) for x in linhas if x["nosso"] and x["total"]), Decimal("0.00"))
    casado_nosso = sum((Decimal(x["nosso"]["total"]) for x in linhas if x["nosso"]), Decimal("0.00"))
    return {"anexo": anexo, "orcamento_id": orc_id, "tipo": orc["tipo"], "comparado": campo, "linhas": linhas,
            "so_no_orcamento": so_nosso,
            "totais": {"planilha": _texto(r.total), "orcamento": orc["totais"][total_campo],
                       "casados_planilha": _texto(casado_planilha), "casados_orcamento": _texto(casado_nosso),
                       "dif_casados_pct": _pct(casado_nosso, casado_planilha),
                       "itens_casados": len(casados), "itens_planilha": len(linhas)}}


def _reais(valor: Decimal) -> str:
    texto = f"{arredondar(valor, 2, Modo.ARREDONDAR):,.2f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def levar(con: sqlite3.Connection, pasta_dados: Path, anexo_id: str) -> dict:
    """Os itens da planilha viram uma proposta de itens, que passa pela prévia antes de entrar no orçamento."""
    from hnobra.ia import leitura as ia  # evita import circular
    anexo, r = _leitura(con, pasta_dados, anexo_id)
    if r.erros:
        raise Invalido("a planilha tem linhas ilegíveis; nada foi levado: " + " · ".join(r.erros[:10]))
    if not r.itens:
        raise Invalido("a planilha não tem itens com unidade e quantidade nas colunas escolhidas")
    obra = obras.obter_obra(con, anexo["obra_id"])
    venda = next((o for o in obra["orcamentos"] if o["tipo"] == "venda"), None)
    if venda is None:
        raise Invalido("a obra não tem orçamento de venda para receber os itens")
    if ia.ocupada(con, obra["id"]):
        raise Invalido("já há uma leitura ou um pedido ao Claude em aberto nesta obra; espere terminar ou cancele")
    itens, sem_codigo = [], 0
    for i in r.itens:
        cod = regra.codigo_da_base(i.codigo, i.base, venda["base"])
        sem_codigo += cod is None
        origem = f"{i.base} {i.codigo}".strip() or "sem código"
        preco = (f"; preço na planilha R$ {_reais(i.preco_unitario)}" if i.preco_unitario is not None else "")
        itens.append({"etapa": i.etapa, "subetapa": i.subetapa, "local": "", "descricao": i.descricao, "unidade": i.unidade,
                      "quantidade": obras._texto(i.quantidade),
                      "memoria": f"Planilha “{anexo['nome']}”, linha {i.linha}, item {i.item or '-'}",
                      "base": venda["base"] if cod else "", "codigo": str(cod) if cod else "", "confianca": "alta",
                      "observacoes": f"Código na planilha: {origem}{preco}"})
    try:
        pacote = ia._pacote(obra, {"itens": itens})
    except ia.ErroLeitura as erro:
        raise Invalido(str(erro).replace("da IA", "da planilha")) from erro
    pendencias = [f"{sem_codigo} item(ns) sem código da {venda['base']} (composição própria ou de outra base): "
                  "escolha a composição na prévia ou crie composição HN"] if sem_codigo else []
    resultado = {"pacote": pacote, "premissas": [f"Itens e quantidades da planilha “{anexo['nome']}”"],
                 "pendencias": pendencias + [f"Linhas ignoradas (totais e textos): {', '.join(map(str, r.ignoradas))}"] * bool(r.ignoradas)}
    with con:
        leitura_id = _inserir(con, "leitura_ia", obra_id=obra["id"], etapa="orcar", situacao="concluida", modelo="planilha",
                              progresso=f"Itens da planilha {anexo['nome']}: {len(itens)}", tokens_entrada=0, tokens_saida=0,
                              tokens_cache=0, custo_usd="0", resultado=json.dumps(resultado, ensure_ascii=False))
    return ia.obter(con, leitura_id)
