"""Preço dos itens do orçamento além do custo publicado: composições HN, troca de preço de insumo e conferência.

Enquanto nada é trocado, o item usa o custo publicado pela base. Quando o preço de um insumo é trocado no
orçamento (`substituicao_preco`) ou o item usa uma composição própria HN, o custo é recalculado pela árvore da
composição com a regra da base em cada nível (`hnobra.nucleo.composicao.custo_em_arvore`).

O custo fica gravado no item, como antes: trocar preço ou editar uma composição HN regrava os itens afetados,
registra no histórico e deixa o orçamento com revisão pendente. Revisões já emitidas não mudam.
"""

import json
import sqlite3
from datetime import date
from decimal import Decimal

from hnobra.dados import bases, obras
from hnobra.nucleo import codigos
from hnobra.nucleo import conferencia as regra_conferencia
from hnobra.nucleo import sicro as regra_sicro
from hnobra.nucleo.composicao import REGRA_SINAPI, ItemArvore, custo_em_arvore
from hnobra.nucleo.dinheiro import Modo, arredondar
from hnobra.nucleo.mercado import pode_usar_mercado
from hnobra.nucleo.orcamento import Custos, calcular, repartir

CLASSES = ("material", "mao_obra", "equipamento")
TIPOS_ITEM_HN = ("INSUMO", "COMPOSICAO", "LIVRE")


# ---------------------------------------------------------------- árvore de uma referência

class Arvore:
    """Leitura de uma referência (base, UF, regime, mês) com trocas de preço por insumo, tudo em cache."""

    def __init__(self, con_bases: sqlite3.Connection, base: str, uf: str, regime: str, mes: str,
                 trocas: dict[int, Decimal] | None = None):
        self.con, self.base, self.uf, self.regime, self.mes = con_bases, base, uf, regime, mes
        self.trocas = trocas or {}
        self.ref = bases._referencia(con_bases, base, uf, regime, mes)
        self.memo: dict = {}
        self._itens: dict[int, list[ItemArvore]] = {}
        self._insumos: dict[int, dict | None] = {}
        self._explosao: dict[int, dict[int, Decimal]] = {}
        self._publicados: dict[tuple, Custos | None] = {}

    def itens_de(self, codigo: int) -> list[ItemArvore]:
        if codigo not in self._itens:
            linhas = self.con.execute("SELECT tipo, item, coeficiente FROM composicao_item WHERE pacote_id=? AND composicao=? "
                                      "ORDER BY rowid", (self.ref[1], codigo)).fetchall() if self.ref else []
            self._itens[codigo] = [ItemArvore(t, i, Decimal(c)) for t, i, c in linhas]
        return self._itens[codigo]

    def insumo(self, codigo: int) -> dict | None:
        """Descrição, unidade, classe e preço oficial do insumo; None se não existe na referência."""
        if codigo not in self._insumos:
            self._insumos[codigo] = bases.insumos_da_referencia(self.con, self.base, self.uf, self.regime, self.mes,
                                                                {codigo}).get(codigo)
        return self._insumos[codigo]

    def preco_de(self, codigo: int) -> tuple[Decimal | None, str]:
        dado = self.insumo(codigo)
        if dado is None:
            return None, "material"
        return self.trocas.get(codigo, dado["preco"]), dado["classe"]

    def explosao(self, codigo: int) -> dict[int, Decimal]:
        if codigo not in self._explosao:
            self._explosao[codigo] = bases.explodir(self.con, self.base, self.uf, self.regime, self.mes, codigo)
        return self._explosao[codigo]

    def custo(self, itens: list[ItemArvore]) -> tuple[Decimal | None, dict[str, Decimal]]:
        """Custo de uma lista de itens (composição HN). No SICRO, cada composição auxiliar entra pelo custo dela."""
        return custo_em_arvore(itens, self.itens_de, self.preco_de, REGRA_SINAPI, self.memo,
                               self.custo_sicro if self.base == "SICRO" else None)

    def custo_composicao(self, codigo: int) -> tuple[Decimal | None, dict[str, Decimal]]:
        """Custo de uma composição da base recalculado com as trocas de preço, pela regra da base."""
        return self.custo_sicro(codigo) if self.base == "SICRO" else self.custo(self.itens_de(codigo))

    def trocada(self, codigo: int) -> bool:
        return bool(self.trocas) and bool(set(self.explosao(codigo)) & set(self.trocas))

    def preco_sicro(self, tipo: str, codigo: int) -> Decimal | None:
        """Preço que entra numa linha de composição do SICRO: insumo (com troca) ou custo da composição auxiliar."""
        if tipo == "INSUMO":
            return self.preco_de(codigo)[0]
        if self.trocada(codigo):
            return self.custo_sicro(codigo)[0]
        return bases.custo_unitario(self.con, self.base, self.uf, self.regime, self.mes, "COMPOSICAO", codigo)

    def custo_sicro(self, codigo: int) -> tuple[Decimal | None, dict[str, Decimal]]:
        """Composição do SICRO pela regra do DNIT (`hnobra.nucleo.sicro`), descendo só onde há preço trocado."""
        chave = ("sicro", codigo)
        if chave not in self.memo:
            estrutura = bases.sicro_estrutura(self.con, self.ref[1], codigo) if self.ref else None
            if estrutura is None:
                self.memo[chave] = (None, {})
            else:
                def partes_de(aux: int) -> dict[str, Decimal]:
                    if self.trocada(aux):
                        return self.custo_sicro(aux)[1]
                    c = self.publicado("COMPOSICAO", aux)
                    return {} if c is None else {"material": c.material, "mao_obra": c.mao_obra, "equipamento": c.equipamento}

                r = regra_sicro.custo_sicro(estrutura, self.preco_sicro, partes_de)
                self.memo[chave] = (r.custo or None, r.partes)
        return self.memo[chave]

    def publicado(self, tipo: str, codigo: int) -> Custos | None:
        """Custo publicado pela base, repartido em material, mão de obra e equipamento."""
        if (tipo, codigo) not in self._publicados:
            s = bases.servico(self.con, self.base, self.uf, self.regime, self.mes, tipo, codigo)
            self._publicados[(tipo, codigo)] = s["custos"] if s else None
        return self._publicados[(tipo, codigo)]


def trocas_do_orcamento(con: sqlite3.Connection, orc_id: str) -> dict[int, Decimal]:
    return {i: Decimal(p) for i, p in con.execute(
        "SELECT insumo, preco FROM substituicao_preco WHERE orcamento_id=? AND excluido_em IS NULL", (orc_id,))}


def arvore_do_orcamento(con: sqlite3.Connection, con_bases: sqlite3.Connection, orc: dict) -> Arvore:
    return Arvore(con_bases, orc["base"], orc["uf"], orc["regime"], orc["mes"], trocas_do_orcamento(con, orc["id"]))


class _Arvores:
    """Uma árvore por referência: itens que ficaram em data-base antiga usam a referência deles."""

    def __init__(self, con_bases: sqlite3.Connection, base: str, trocas: dict[int, Decimal]):
        self.con, self.base, self.trocas, self._cache = con_bases, base, trocas, {}

    def de(self, uf: str, regime: str, mes: str) -> Arvore:
        chave = (uf, regime, mes)
        if chave not in self._cache:
            self._cache[chave] = Arvore(self.con, self.base, uf, regime, mes, self.trocas)
        return self._cache[chave]


# ---------------------------------------------------------------- custo de um item

def _itens_hn(con: sqlite3.Connection, hn_id: str) -> list[dict]:
    return obras._linhas(con, """SELECT id, tipo, codigo, descricao, unidade, coeficiente, preco, classe, fonte
                                 FROM composicao_hn_item WHERE composicao_hn_id=? AND excluido_em IS NULL ORDER BY ordem""", hn_id)


def _para_arvore(itens: list[dict]) -> list[ItemArvore]:
    return [ItemArvore(i["tipo"], i["codigo"], Decimal(i["coeficiente"]),
                       None if i["preco"] in (None, "") else Decimal(i["preco"]), i["classe"] or "material") for i in itens]


def _insumos_de(arvore: Arvore, itens: list[ItemArvore]) -> set[int]:
    codigos: set[int] = set()
    for i in itens:
        if i.tipo == "INSUMO":
            codigos.add(i.codigo)
        elif i.tipo == "COMPOSICAO":
            codigos |= set(arvore.explosao(i.codigo))
    return codigos


def custos_do_item(con: sqlite3.Connection, arvore: Arvore, tipo: str, codigo: int,
                   hn_id: str | None = None) -> tuple[Custos | None, bool]:
    """(custo unitário repartido, se algum preço foi trocado). Custo None = falta preço na referência."""
    if tipo == "INSUMO":
        preco, classe = arvore.preco_de(codigo)
        return (None if not preco else repartir(preco, {classe: Decimal(1)})), codigo in arvore.trocas
    if tipo == "COMPOSICAO":
        if not arvore.trocada(codigo):
            return arvore.publicado("COMPOSICAO", codigo), False
        custo, brutos = arvore.custo_composicao(codigo)
        return (None if not custo else repartir(custo, brutos)), True
    else:
        itens = _para_arvore(_itens_hn(con, hn_id or ""))
        trocado = bool(_insumos_de(arvore, itens) & set(arvore.trocas))
    custo, brutos = arvore.custo(itens)
    return (None if not custo else repartir(custo, brutos)), trocado


def _gravar_custos(con: sqlite3.Connection, item_id: str, c: Custos, trocado: bool, **outros) -> None:
    obras._atualizar(con, "item_orcamento", item_id, custo_material=obras._texto(c.material),
                     custo_mao_obra=obras._texto(c.mao_obra), custo_equipamento=obras._texto(c.equipamento),
                     preco_trocado=int(trocado), **outros)


def _custos_atuais(n: dict) -> Custos:
    return Custos(Decimal(n["custo_material"]), Decimal(n["custo_mao_obra"]), Decimal(n["custo_equipamento"]))


def _novos_custos(con: sqlite3.Connection, con_bases: sqlite3.Connection, orc: dict, nos: list[dict],
                  trocas: dict[int, Decimal]) -> dict[str, tuple[Custos, bool]]:
    """Custo de cada item do orçamento com as trocas dadas. Item sem preço é erro: nada fica pela metade."""
    arvores = _Arvores(con_bases, orc["base"], trocas)
    saida = {}
    for n in nos:
        if n["tipo"] != "item":
            continue
        if n["preco_hn"]:   # custo informado pelo engenheiro: a base não mexe
            saida[n["id"]] = (_custos_atuais(n), bool(n["preco_trocado"]))
            continue
        c, trocado = custos_do_item(con, arvores.de(n["uf"], n["regime"], n["mes"]), n["origem_tipo"], n["codigo"],
                                    n["composicao_hn_id"])
        if c is None:
            raise obras.Invalido(f"“{n['descricao']}” ficaria sem preço em {n['base']} {n['mes']} {n['uf']} ({n['regime']})")
        saida[n["id"]] = (c, trocado)
    return saida


def recalcular(con: sqlite3.Connection, con_bases: sqlite3.Connection, orc_id: str, motivo: str) -> int:
    """Regrava o custo dos itens que mudaram (troca de preço ou composição HN editada). Quem chama abre a transação."""
    orc = obras._orcamento(con, orc_id)
    nos = obras._nos_do_banco(con, orc_id)
    novos = _novos_custos(con, con_bases, orc, nos, trocas_do_orcamento(con, orc_id))
    mudou = 0
    for n in nos:
        if n["tipo"] != "item":
            continue
        c, trocado = novos[n["id"]]
        if c != _custos_atuais(n) or trocado != bool(n["preco_trocado"]):
            _gravar_custos(con, n["item_id"], c, trocado)
            if c.total != _custos_atuais(n).total:
                obras._historico(con, orc_id, "item", n["id"], n["descricao"], "custo_unitario",
                                 obras._texto(_custos_atuais(n).total), obras._texto(c.total), motivo)
            mudou += 1
    return mudou


# ---------------------------------------------------------------- preço HN do serviço

def definir_preco_hn(con: sqlite3.Connection, con_bases: sqlite3.Connection, no_id: str, dados: dict) -> dict:
    """Custo unitário do serviço informado pelo engenheiro (preço HN), com motivo e data.

    `dados`: {custo_unitario, motivo} (reparte na proporção que o serviço tinha) ou {material, mao_obra, equipamento,
    motivo}; {remover: true} volta ao custo da base. No orçamento de venda de licitação o preço oficial não é trocado
    (art. 23, § 2º, da Lei 14.133/2021).
    """
    no = obras._no(con, no_id)
    if no["tipo"] != "item":
        raise obras.Invalido("o preço HN é de um serviço, não de uma etapa")
    orc = obras._orcamento(con, no["orcamento_id"])
    n = next(x for x in obras._nos_do_banco(con, orc["id"]) if x["id"] == no_id)
    atual = _custos_atuais(n)
    if dados.get("remover"):
        if not n["preco_hn"]:
            return obras.montar(con, orc["id"])
        arvore = arvore_do_orcamento(con, con_bases, orc)
        c, trocado = custos_do_item(con, arvore, n["origem_tipo"], n["codigo"], n["composicao_hn_id"])
        if c is None:
            raise obras.Invalido(f"“{n['descricao']}” está sem preço na base: mantenha o preço HN")
        with con:
            _gravar_custos(con, n["item_id"], c, trocado, preco_hn=None)
            obras._historico(con, orc["id"], "item", no_id, n["descricao"], "custo_unitario", obras._texto(atual.total),
                             obras._texto(c.total), "preço HN retirado: volta ao custo da base")
        return obras.montar(con, orc["id"])
    if orc["tipo"] == "venda" and _modo_da_obra(con, orc) == "licitacao":
        raise obras.Invalido("modo licitação: o preço do orçamento de venda segue a base oficial (art. 23, § 2º, da "
                             "Lei 14.133/2021); informe o preço HN no orçamento meta")
    motivo = str(dados.get("motivo") or "").strip()
    if not motivo:
        raise obras.Invalido("diga de onde vem o preço HN (cotação, empreiteiro, obra anterior…)")
    if dados.get("custo_unitario") not in (None, ""):
        total = obras._decimal(dados["custo_unitario"], "custo unitário")
        novo = repartir(total, {"material": atual.material, "mao_obra": atual.mao_obra, "equipamento": atual.equipamento}
                        if atual.total else {"material": Decimal(1)})
    else:
        novo = Custos(*(arredondar(obras._decimal(dados.get(c) or 0, c), 2, Modo.ARREDONDAR)
                        for c in ("material", "mao_obra", "equipamento")))
    if novo.total <= 0:
        raise obras.Invalido("o custo unitário precisa ser maior que zero")
    antes = json.loads(n["preco_hn"])["antes"] if n["preco_hn"] else obras._texto(atual.total)
    registro = {"motivo": motivo, "em": date.today().isoformat(), "antes": antes}
    with con:
        _gravar_custos(con, n["item_id"], novo, bool(n["preco_trocado"]), preco_hn=json.dumps(registro, ensure_ascii=False))
        obras._historico(con, orc["id"], "item", no_id, n["descricao"], "custo_unitario", obras._texto(atual.total),
                         obras._texto(novo.total), f"preço HN: {motivo}")
    return obras.montar(con, orc["id"])


# ---------------------------------------------------------------- troca de preço de insumo (em lote)

def _modo_da_obra(con: sqlite3.Connection, orc: dict) -> str:
    return con.execute("SELECT modo FROM obra WHERE id=?", (orc["obra_id"],)).fetchone()[0]


def _fonte_de_mercado(con: sqlite3.Connection, orc: dict, insumo: int, dado: dict, hoje: date) -> tuple[Decimal, dict]:
    from hnobra.dados import mercado  # mercado usa este módulo

    comp, fontes = mercado.comparacao(con, insumo, dado["preco"], hoje, base=orc["base"])
    rotulo = codigos.texto(orc["base"], insumo)
    if comp.mediana is None:
        raise obras.Invalido(f"insumo {rotulo}: não há preço de mercado registrado")
    pode, porque = pode_usar_mercado(_modo_da_obra(con, orc), orc["tipo"], dado["preco"] is not None, comp.fontes)
    if not pode:
        raise obras.Invalido(porque)
    if not comp.utilizavel:
        raise obras.Invalido(f"insumo {rotulo}: {comp.motivo}")
    # as fontes da mediana: notas e cotações; sem elas, as da internet (com o link)
    usadas = [f for f in fontes if f["tipo"] != "web"] or fontes
    origem = [{k: f[k] for k in ("tipo", "preco", "data", "fornecedor", "documento", "cidade")}
              | {"link": f["documento"] if f["tipo"] == "web" else ""} for f in usadas]
    return comp.mediana, {"tipo": "mercado", "em": hoje.isoformat(), "fontes": origem}


def _fonte_de_base(con_bases: sqlite3.Connection, orc: dict, insumo: int, t: dict) -> tuple[Decimal, dict]:
    ref = {"base": t.get("base") or orc["base"], "uf": str(t.get("uf") or orc["uf"]).upper(),
           "mes": t.get("mes") or orc["mes"], "regime": str(t.get("regime") or orc["regime"]).upper()}
    dado = bases.insumos_da_referencia(con_bases, ref["base"], ref["uf"], ref["regime"], ref["mes"], {insumo}).get(insumo)
    if not dado or dado["preco"] is None:
        raise obras.Invalido(f"insumo {insumo} sem preço em {ref['base']} {ref['mes']} {ref['uf']} ({ref['regime']})")
    return dado["preco"], {"tipo": "base"} | ref


def _fonte_hn(con: sqlite3.Connection, orc: dict, insumo: int, dado: dict, t: dict, hoje: date) -> tuple[Decimal, dict]:
    """Preço do insumo adotado pelo engenheiro (preço HN), com motivo e as referências que viu (links, cotações)."""
    rotulo = codigos.texto(orc["base"], insumo)
    preco = obras._decimal(t.get("preco"), f"preço do insumo {rotulo}")
    if preco <= 0:
        raise obras.Invalido(f"insumo {rotulo}: o preço HN precisa ser maior que zero")
    motivo = str(t.get("motivo") or "").strip()
    if not motivo:
        raise obras.Invalido(f"insumo {rotulo}: diga de onde vem o preço HN")
    if orc["tipo"] == "venda" and _modo_da_obra(con, orc) == "licitacao" and dado["preco"] is not None:
        raise obras.Invalido("modo licitação: o preço de referência é o da base oficial (art. 23, § 2º, da Lei 14.133/2021); "
                             "adote o preço HN no orçamento meta")
    referencias = [{k: str(r.get(k) or "") for k in ("fornecedor", "link", "documento", "preco", "unidade", "data")}
                   for r in t.get("referencias") or []]
    return preco, {"tipo": "hn", "em": hoje.isoformat(), "motivo": motivo, "referencias": referencias}


def _fonte_base_hn(con: sqlite3.Connection, orc: dict, insumo: int, dado: dict, hoje: date) -> tuple[Decimal, dict]:
    """Preço que vale na Base HN para o insumo na UF da obra, com a origem e a fonte gravadas na troca."""
    from hnobra.dados import base_hn  # base_hn usa este módulo

    rotulo = codigos.texto(orc["base"], insumo)
    p = base_hn.vigentes(con, orc["base"], orc["uf"], hoje).get(insumo)
    if p is None:
        raise obras.Invalido(f"insumo {rotulo}: não há preço aprovado na Base HN para {orc['uf']}")
    if orc["tipo"] == "venda" and _modo_da_obra(con, orc) == "licitacao" and dado["preco"] is not None:
        raise obras.Invalido("modo licitação: o preço de referência é o da base oficial (art. 23, § 2º, da Lei 14.133/2021); "
                             "use a Base HN no orçamento meta")
    f = p["fonte"]
    return Decimal(p["preco"]), {"tipo": "base_hn", "em": hoje.isoformat(), "id": p["id"], "origem": p["origem"],
                                 "data": p["data"], "validade": p["validade"], "uf": p["uf"],
                                 "fornecedor": f.get("fornecedor", ""), "documento": f.get("documento", ""),
                                 "link": f.get("link", ""), "observacao": f.get("observacao", ""),
                                 "calculo": f.get("calculo"),
                                 "motivo": f"Base HN: {base_hn.ORIGENS[p['origem']]} de {p['data']}"}


def trocar(con: sqlite3.Connection, con_bases: sqlite3.Connection, orc_id: str, pedido: list[dict], aplicar: bool,
           motivo: str = "", hoje: date | None = None) -> dict:
    """Troca (ou destroca) o preço de insumos em todas as composições do orçamento, com prévia do impacto.

    Cada pedido: {insumo, fonte: "mercado" | "base" | "hn" | "base_hn" | "remover"} (+ base, uf, mes, regime quando
    a fonte é outra base; "base_hn" usa o preço aprovado da Base HN na UF da obra). `aplicar=False` só calcula. Preço de mercado segue as regras de `hnobra.nucleo.mercado`: fonte forte
    suficiente e, em licitação, nunca no lugar de preço oficial no orçamento de venda.
    """
    orc = obras._orcamento(con, orc_id)
    if not pedido:
        raise obras.Invalido("escolha ao menos um insumo")
    hoje = hoje or date.today()
    arvore = arvore_do_orcamento(con, con_bases, orc)
    antes = dict(arvore.trocas)
    depois = dict(antes)
    fontes: dict[int, dict] = {}
    for t in pedido:
        insumo = int(t.get("insumo") or 0)
        dado = arvore.insumo(insumo)
        if dado is None:
            raise obras.NaoEncontrado(f"insumo {codigos.texto(orc['base'], insumo)} não existe em {orc['base']} {orc['mes']} {orc['uf']}")
        fonte = t.get("fonte")
        if fonte == "remover":
            depois.pop(insumo, None)
        elif fonte == "mercado":
            depois[insumo], fontes[insumo] = _fonte_de_mercado(con, orc, insumo, dado, hoje)
        elif fonte == "base":
            depois[insumo], fontes[insumo] = _fonte_de_base(con_bases, orc, insumo, t)
        elif fonte == "hn":
            depois[insumo], fontes[insumo] = _fonte_hn(con, orc, insumo, dado, t, hoje)
        elif fonte == "base_hn":
            depois[insumo], fontes[insumo] = _fonte_base_hn(con, orc, insumo, dado, hoje)
        else:
            raise obras.Invalido("fonte da troca: use mercado, base, hn, base_hn ou remover")

    nos = obras._nos_do_banco(con, orc_id)
    novos = _novos_custos(con, con_bases, orc, nos, depois)
    bdi = {tipo: obras.calcular_bdi(c) for tipo, c in obras._componentes(con, orc_id).items()}
    modo = Modo(orc["arredondamento"])
    r_antes = calcular(obras._entrada(nos), bdi, modo, obras.desconto_de(orc))
    r_depois = calcular(obras._entrada(nos, {id: c for id, (c, _) in novos.items()}), bdi, modo, obras.desconto_de(orc))
    descricao = {n["id"]: n["descricao"] for n in nos}
    itens = []
    for a, d in zip(r_antes.linhas, r_depois.linhas):
        if a.tipo == "item" and a.custo_unitario != d.custo_unitario:
            itens.append({"id": a.id, "numero": a.numero, "descricao": descricao[a.id],
                          "custo_antes": obras._texto(a.custo_unitario), "custo_depois": obras._texto(d.custo_unitario),
                          "total_antes": obras._texto(a.custo_total), "total_depois": obras._texto(d.custo_total)})
    saida = {"aplicado": aplicar, "itens": itens,
             "total_antes": obras._texto(r_antes.custo_total), "total_depois": obras._texto(r_depois.custo_total),
             "diferenca": obras._texto(r_depois.custo_total - r_antes.custo_total),
             "preco_antes": obras._texto(r_antes.preco_total), "preco_depois": obras._texto(r_depois.preco_total)}
    if not aplicar:
        return saida

    with con:
        for insumo in set(antes) | set(depois):
            if antes.get(insumo) == depois.get(insumo) and insumo not in fontes:
                continue
            obras._excluir(con, "substituicao_preco", "orcamento_id=? AND insumo=?", orc_id, insumo)
            if insumo in depois:
                obras._inserir(con, "substituicao_preco", orcamento_id=orc_id, insumo=insumo,
                               preco=obras._texto(depois[insumo]), fonte=json.dumps(fontes[insumo], ensure_ascii=False),
                               motivo=motivo or None)
            dado = arvore.insumo(insumo)
            oficial = None if dado["preco"] is None else obras._texto(dado["preco"])
            obras._historico(con, orc_id, "insumo", None, f"{codigos.texto(orc['base'], insumo)} {dado['descricao']}", "preco",
                             obras._texto(antes[insumo]) if insumo in antes else oficial,
                             obras._texto(depois[insumo]) if insumo in depois else oficial, motivo or None)
        recalcular(con, con_bases, orc_id, motivo or "troca de preço de insumo")
    return saida | {"orcamento": obras.montar(con, orc_id)}


def listar_trocas(con: sqlite3.Connection, con_bases: sqlite3.Connection, orc_id: str) -> list[dict]:
    orc = obras._orcamento(con, orc_id)
    arvore = arvore_do_orcamento(con, con_bases, orc)
    saida = []
    for t in obras._linhas(con, "SELECT insumo, preco, fonte, motivo, criado_em FROM substituicao_preco "
                                "WHERE orcamento_id=? AND excluido_em IS NULL ORDER BY insumo", orc_id):
        dado = arvore.insumo(t["insumo"]) or {"descricao": "(insumo fora da referência)", "unidade": "", "preco": None}
        saida.append({"insumo": t["insumo"], "descricao": dado["descricao"], "unidade": dado["unidade"],
                      "preco": t["preco"], "preco_oficial": None if dado["preco"] is None else obras._texto(dado["preco"]),
                      "fonte": json.loads(t["fonte"]), "motivo": t["motivo"] or "", "data": t["criado_em"]})
    return saida


# ---------------------------------------------------------------- composições próprias HN

def composicao_hn(con: sqlite3.Connection, hn_id: str) -> dict:
    try:
        return obras._linha(con, "SELECT * FROM composicao_hn WHERE id=? AND excluido_em IS NULL", hn_id)
    except obras.NaoEncontrado:
        raise obras.NaoEncontrado("composição HN não encontrada") from None


def exigir_justificativa(con: sqlite3.Connection, orc: dict, hn: dict) -> None:
    """Em licitação, composição própria no orçamento de venda só com justificativa registrada."""
    if orc["tipo"] == "venda" and _modo_da_obra(con, orc) == "licitacao" and not (hn["justificativa"] or "").strip():
        raise obras.Invalido(f"modo licitação: a composição própria {hn['codigo']} precisa de justificativa "
                             "para entrar no orçamento de venda")


def _referencia_padrao(con_bases: sqlite3.Connection, base: str = "SINAPI") -> Arvore:
    """Referência mais recente importada da base, para dar preço a uma composição HN fora de um orçamento."""
    linha = con_bases.execute("""SELECT p.base, r.uf, r.regime, p.mes FROM referencia r JOIN pacote p ON p.id=r.pacote_id
                                 WHERE r.excluido_em IS NULL AND p.base=?
                                 ORDER BY p.mes DESC, CASE r.regime WHEN 'SD' THEN 0 WHEN 'CD' THEN 1 ELSE 2 END, r.uf LIMIT 1""",
                              (base,)).fetchone()
    if not linha:
        raise obras.Invalido(f"importe o {base} antes de criar composições")
    return Arvore(con_bases, *linha)


def _arvore_para(con: sqlite3.Connection, con_bases: sqlite3.Connection, orc_id: str | None, base: str = "SINAPI") -> Arvore:
    """Referência de preços de uma composição HN: a do orçamento, se for da mesma base; senão a mais recente da base."""
    if orc_id:
        orc = obras._orcamento(con, orc_id)
        if orc["base"] == base:
            return arvore_do_orcamento(con, con_bases, orc)
    return _referencia_padrao(con_bases, base)


def _validar_itens_hn(arvore: Arvore, itens: list[dict]) -> list[dict]:
    if not itens:
        raise obras.Invalido("a composição precisa de ao menos um item")
    limpos = []
    for n, i in enumerate(itens, start=1):
        tipo = obras._escolha(str(i.get("tipo", "")).upper(), TIPOS_ITEM_HN, f"tipo do item {n}")
        coeficiente = obras._decimal(i.get("coeficiente"), f"coeficiente do item {n}")
        if coeficiente <= 0:
            raise obras.Invalido(f"item {n}: o coeficiente precisa ser maior que zero")
        linha = {"tipo": tipo, "coeficiente": obras._texto(coeficiente), "codigo": None, "preco": None, "classe": None,
                 "fonte": None}
        if tipo == "LIVRE":
            descricao, unidade = str(i.get("descricao") or "").strip(), str(i.get("unidade") or "").strip()
            fonte = str(i.get("fonte") or "").strip()
            if not descricao or not unidade:
                raise obras.Invalido(f"item {n}: informe descrição e unidade")
            if not fonte:
                raise obras.Invalido(f"item {n} ({descricao}): informe a fonte do preço (fornecedor, data, documento)")
            preco = obras._decimal(i.get("preco"), f"preço do item {n}")
            if preco <= 0:
                raise obras.Invalido(f"item {n} ({descricao}): informe o preço")
            linha |= {"descricao": descricao, "unidade": unidade, "preco": obras._texto(preco), "fonte": fonte,
                      "classe": obras._escolha(i.get("classe") or "material", CLASSES, f"classe do item {n}")}
        else:
            codigo = int(obras._decimal(i.get("codigo"), f"código do item {n}"))
            achado = arvore.insumo(codigo) if tipo == "INSUMO" else bases.servico(
                arvore.con, arvore.base, arvore.uf, arvore.regime, arvore.mes, "COMPOSICAO", codigo)
            if achado is None:
                raise obras.NaoEncontrado(f"item {n}: {tipo.lower()} {codigo} não existe em "
                                          f"{arvore.base} {arvore.mes} {arvore.uf}")
            linha |= {"codigo": codigo, "descricao": achado["descricao"], "unidade": achado["unidade"]}
        limpos.append(linha)
    return limpos


def _gravar_itens_hn(con: sqlite3.Connection, hn_id: str, itens: list[dict]) -> None:
    obras._excluir(con, "composicao_hn_item", "composicao_hn_id=?", hn_id)
    for ordem, i in enumerate(itens):
        obras._inserir(con, "composicao_hn_item", composicao_hn_id=hn_id, ordem=ordem, **i)


def _cabecalho_hn(dados: dict, atual: dict | None = None) -> dict:
    campos = {}
    for campo in ("descricao", "unidade", "motivo", "justificativa"):
        if campo in dados or atual is None:
            campos[campo] = str(dados.get(campo) or "").strip()
    for campo, nome in (("descricao", "a descrição"), ("unidade", "a unidade"), ("motivo", "o motivo")):
        if campo in campos and not campos[campo]:
            raise obras.Invalido(f"informe {nome} da composição" + (
                " (por que ela existe ou o que mudou em relação à oficial)" if campo == "motivo" else ""))
    return campos


def criar_composicao_hn(con: sqlite3.Connection, con_bases: sqlite3.Connection, dados: dict,
                        orc_id: str | None = None, origem: dict | None = None) -> dict:
    """Composição própria criada do zero (ou, com `origem`, copiada de uma oficial). Código HN-0001, HN-0002…"""
    base = obras._orcamento(con, orc_id)["base"] if orc_id else "SINAPI"
    arvore = _arvore_para(con, con_bases, orc_id, base)
    campos = _cabecalho_hn(dados)
    itens = _validar_itens_hn(arvore, dados.get("itens") or [])
    with con:
        numero = con.execute("SELECT COUNT(*) FROM composicao_hn").fetchone()[0] + 1
        hn_id = obras._inserir(con, "composicao_hn", codigo=f"HN-{numero:04d}", base=base,
                               origem=json.dumps(origem) if origem else None, **campos)
        _gravar_itens_hn(con, hn_id, itens)
    return obter_composicao_hn(con, con_bases, hn_id, orc_id)


def atualizar_composicao_hn(con: sqlite3.Connection, con_bases: sqlite3.Connection, hn_id: str, dados: dict,
                            orc_id: str | None = None) -> dict:
    """Altera a composição e recalcula os orçamentos que a usam (cada um fica com revisão pendente)."""
    hn = composicao_hn(con, hn_id)
    arvore = _arvore_para(con, con_bases, orc_id, hn["base"])
    campos = _cabecalho_hn(dados, hn)
    itens = _validar_itens_hn(arvore, dados["itens"]) if "itens" in dados else None
    with con:
        obras._atualizar(con, "composicao_hn", hn_id, **campos)
        if itens is not None:
            _gravar_itens_hn(con, hn_id, itens)
        for (usado,) in con.execute("""SELECT DISTINCT e.orcamento_id FROM item_orcamento i JOIN item_eap e ON e.id=i.item_eap_id
                                       JOIN orcamento o ON o.id=e.orcamento_id
                                       WHERE i.composicao_hn_id=? AND i.excluido_em IS NULL AND e.excluido_em IS NULL
                                       AND o.excluido_em IS NULL""", (hn_id,)).fetchall():
            exigir_justificativa(con, obras._orcamento(con, usado), composicao_hn(con, hn_id))
            recalcular(con, con_bases, usado, f"composição {hn['codigo']} alterada")
    return obter_composicao_hn(con, con_bases, hn_id, orc_id)


def _usos(con: sqlite3.Connection, hn_id: str) -> list[dict]:
    return obras._linhas(con, """SELECT DISTINCT ob.id AS obra_id, ob.nome AS obra, o.tipo
                                 FROM item_orcamento i JOIN item_eap e ON e.id=i.item_eap_id
                                 JOIN orcamento o ON o.id=e.orcamento_id JOIN obra ob ON ob.id=o.obra_id
                                 WHERE i.composicao_hn_id=? AND i.excluido_em IS NULL AND e.excluido_em IS NULL
                                 AND o.excluido_em IS NULL ORDER BY ob.nome, o.tipo DESC""", hn_id)


def excluir_composicao_hn(con: sqlite3.Connection, hn_id: str) -> None:
    hn = composicao_hn(con, hn_id)
    usos = _usos(con, hn_id)
    if usos:
        raise obras.Invalido(f"{hn['codigo']} está em uso em {usos[0]['obra']}; troque o serviço do item antes de excluir")
    with con:
        obras._excluir(con, "composicao_hn", "id=?", hn_id)
        obras._excluir(con, "composicao_hn_item", "composicao_hn_id=?", hn_id)


def _numero(d: Decimal | None) -> str:
    """Número para frases lidas pelo usuário: vírgula decimal, sem zeros sobrando em inteiros."""
    if d is None:
        return "sem preço"
    return (obras._texto(d.normalize()) if d == d.to_integral() else obras._texto(d)).replace(".", ",")


def _alteracoes(con_bases: sqlite3.Connection, origem: dict | None, itens: list[dict]) -> list[str]:
    """O que a composição HN tem de diferente da oficial de que foi copiada (a origem registrada)."""
    if not origem:
        return []
    oficial = Arvore(con_bases, origem["base"], origem["uf"], origem["regime"], origem["mes"])
    antes = {(i.tipo, i.codigo): i.coeficiente for i in oficial.itens_de(origem["codigo"])}
    depois = {(i["tipo"], i["codigo"]): i for i in itens if i["tipo"] != "LIVRE"}
    nome = {chave: i["descricao"] for chave, i in depois.items()}
    saida = []
    for chave, coef in antes.items():
        if chave not in depois:
            saida.append(f"{chave[0].lower()} {chave[1]} retirado (coeficiente era {_numero(coef)})")
        elif Decimal(depois[chave]["coeficiente"]) != coef:
            saida.append(f"coeficiente de {chave[1]} ({nome[chave][:60]}) alterado de {_numero(coef)} para "
                         f"{_numero(Decimal(depois[chave]['coeficiente']))}")
    saida += [f"{chave[0].lower()} {chave[1]} ({nome[chave][:60]}) incluído" for chave in depois if chave not in antes]
    saida += [f"item próprio incluído: {i['descricao']}" for i in itens if i["tipo"] == "LIVRE"]
    return saida


def obter_composicao_hn(con: sqlite3.Connection, con_bases: sqlite3.Connection, hn_id: str,
                        orc_id: str | None = None) -> dict:
    """Composição HN aberta, com preços na data-base do orçamento (ou na referência mais recente)."""
    hn = composicao_hn(con, hn_id)
    arvore = _arvore_para(con, con_bases, orc_id, hn["base"])
    itens = _itens_hn(con, hn_id)
    custo, _ = arvore.custo(_para_arvore(itens))
    origem = json.loads(hn["origem"]) if hn["origem"] else None
    return {"id": hn_id, "codigo": hn["codigo"], "base": hn["base"], "descricao": hn["descricao"], "unidade": hn["unidade"],
            "motivo": hn["motivo"] or "", "justificativa": hn["justificativa"] or "", "origem": origem,
            "referencia": {"base": arvore.base, "uf": arvore.uf, "regime": arvore.regime, "mes": arvore.mes},
            "itens": _abrir(arvore, itens), "custo": None if custo is None else obras._texto(custo),
            "alteracoes": _alteracoes(con_bases, origem, itens), "usos": _usos(con, hn_id)}


def listar_composicoes_hn(con: sqlite3.Connection, termo: str = "") -> list[dict]:
    palavras = [f"%{bases.normalizar(p)}%" for p in termo.split()]
    saida = []
    for hn in obras._linhas(con, "SELECT id, codigo, base, descricao, unidade, motivo, origem FROM composicao_hn "
                                 "WHERE excluido_em IS NULL ORDER BY codigo"):
        alvo = bases.normalizar(f"{hn['codigo']} {hn['descricao']}")
        if all(p.strip("%") in alvo for p in palavras):
            saida.append(hn | {"origem": json.loads(hn["origem"]) if hn["origem"] else None, "usos": len(_usos(con, hn["id"]))})
    return saida


def trocar_servico(con: sqlite3.Connection, con_bases: sqlite3.Connection, no_id: str, origem: dict) -> dict:
    """Troca o serviço de um item (outra composição oficial, um insumo ou uma composição HN), mantendo a quantidade."""
    no = obras._linha(con, """SELECT e.id, e.orcamento_id, e.descricao, i.id AS item_id, i.origem_tipo, i.codigo,
                                     i.composicao_hn_id, h.codigo AS hn_codigo
                              FROM item_eap e JOIN item_orcamento i ON i.item_eap_id=e.id AND i.excluido_em IS NULL
                              LEFT JOIN composicao_hn h ON h.id=i.composicao_hn_id
                              WHERE e.id=? AND e.excluido_em IS NULL""", no_id)
    orc = obras._orcamento(con, no["orcamento_id"])
    s = obras._servico(con, con_bases, orc, origem)
    novo = composicao_hn(con, s["composicao_hn_id"])["codigo"] if s["tipo"] == "HN" else f"{s['tipo'].lower()} {s['codigo']}"
    velho = no["hn_codigo"] if no["origem_tipo"] == "HN" else f"{no['origem_tipo'].lower()} {no['codigo']}"
    with con:
        _gravar_custos(con, no["item_id"], s["custos"], bool(s["preco_trocado"]), origem_tipo=s["tipo"], codigo=s["codigo"],
                       composicao_hn_id=s["composicao_hn_id"], unidade=s["unidade"], base=orc["base"], uf=orc["uf"],
                       mes=orc["mes"], regime=orc["regime"])
        obras._historico(con, orc["id"], "item", no_id, no["descricao"], "servico", velho, novo)
    return obras.montar(con, orc["id"])


def personalizar(con: sqlite3.Connection, con_bases: sqlite3.Connection, no_id: str, motivo: str,
                 justificativa: str = "") -> dict:
    """Copia a composição oficial do item para uma composição HN editável e passa o item a usá-la."""
    i = obras._linha(con, """SELECT i.*, e.orcamento_id FROM item_orcamento i JOIN item_eap e ON e.id=i.item_eap_id
                             WHERE e.id=? AND e.excluido_em IS NULL AND i.excluido_em IS NULL""", no_id)
    if i["origem_tipo"] != "COMPOSICAO":
        raise obras.Invalido("só uma composição oficial pode ser copiada para uma composição HN")
    if i["base"] == "SICRO":
        raise obras.Invalido("composição do SICRO não pode ser copiada para uma composição HN: o custo dela depende da "
                             "produção da equipe e do FIC, que a composição HN não guarda. Troque o preço dos insumos "
                             "na aba Mercado ou monte uma composição HN nova usando esta como item")
    orc = obras._orcamento(con, i["orcamento_id"])
    if orc["tipo"] == "venda" and _modo_da_obra(con, orc) == "licitacao" and not (justificativa or "").strip():
        raise obras.Invalido("modo licitação: informe a justificativa da composição própria")
    oficial = bases.servico(con_bases, i["base"], i["uf"], i["regime"], i["mes"], "COMPOSICAO", i["codigo"])
    arvore = Arvore(con_bases, i["base"], i["uf"], i["regime"], i["mes"])
    itens = [{"tipo": x.tipo, "codigo": x.codigo, "coeficiente": obras._texto(x.coeficiente)} for x in arvore.itens_de(i["codigo"])]
    origem = {"base": i["base"], "uf": i["uf"], "mes": i["mes"], "regime": i["regime"], "codigo": i["codigo"]}
    hn = criar_composicao_hn(con, con_bases, {"descricao": oficial["descricao"], "unidade": oficial["unidade"],
                                              "motivo": motivo, "justificativa": justificativa, "itens": itens},
                             orc["id"], origem)
    orcamento = trocar_servico(con, con_bases, no_id, {"tipo": "HN", "composicao_hn_id": hn["id"]})
    return {"composicao_hn_id": hn["id"], "orcamento": orcamento}


def separar_mao_de_obra(arvore: Arvore, codigo: int) -> tuple[list[dict], list[dict]]:
    """Itens de primeiro nível da composição oficial: (os que não são mão de obra, os de mão de obra).
    Mão de obra = insumo da classe mão de obra ou auxiliar que é mais da metade mão de obra (ex.: "pedreiro com
    encargos complementares"). Auxiliares quase todo material (ex.: preparo da argamassa) ficam como estão."""
    from hnobra.nucleo.base_hn import e_mao_de_obra

    itens, mao_obra = [], []
    for x in arvore.itens_de(codigo):
        if x.tipo == "INSUMO":
            dado = arvore.insumo(x.codigo)
            mao = bool(dado) and dado["classe"] == "mao_obra"
            descricao, unidade = (dado["descricao"], dado["unidade"]) if dado else (str(x.codigo), "")
        else:
            c = arvore.publicado("COMPOSICAO", x.codigo)
            mao = c is not None and e_mao_de_obra(c.material, c.mao_obra, c.equipamento)
            achado = bases.servico(arvore.con, arvore.base, arvore.uf, arvore.regime, arvore.mes, "COMPOSICAO", x.codigo)
            descricao, unidade = (achado["descricao"], achado["unidade"]) if achado else (str(x.codigo), "")
        linha = {"tipo": x.tipo, "codigo": x.codigo, "coeficiente": obras._texto(x.coeficiente)}
        if mao:
            mao_obra.append(linha | {"descricao": descricao, "unidade": unidade})
        else:
            itens.append(linha)
    return itens, mao_obra


def empreitada(con: sqlite3.Connection, con_bases: sqlite3.Connection, no_id: str, dados: dict) -> dict:
    """Mão de obra por empreitada: copia a composição oficial do item para uma composição HN, tira dela a mão de obra
    (insumos de mão de obra e auxiliares que são mais da metade mão de obra, como "pedreiro com encargos") e põe no
    lugar um item com o preço do empreiteiro por unidade do serviço. Material e equipamento continuam os da base.
    O item passa a usar a composição nova; o outro orçamento da obra não muda."""
    preco = obras._decimal(dados.get("preco"), "preço da empreitada")
    if preco <= 0:
        raise obras.Invalido("informe o preço do empreiteiro por unidade do serviço")
    fonte = str(dados.get("fonte") or "").strip()
    if not fonte:
        raise obras.Invalido("informe a fonte do preço: empreiteiro, proposta, data")
    i = obras._linha(con, """SELECT i.*, e.orcamento_id FROM item_orcamento i JOIN item_eap e ON e.id=i.item_eap_id
                             WHERE e.id=? AND e.excluido_em IS NULL AND i.excluido_em IS NULL""", no_id)
    if i["origem_tipo"] != "COMPOSICAO":
        raise obras.Invalido("a empreitada parte de uma composição oficial do item")
    if i["base"] == "SICRO":
        raise obras.Invalido("composição do SICRO não vira empreitada: o custo dela depende da produção da equipe")
    orc = obras._orcamento(con, i["orcamento_id"])
    justificativa = str(dados.get("justificativa") or "").strip()
    if orc["tipo"] == "venda" and _modo_da_obra(con, orc) == "licitacao" and not justificativa:
        raise obras.Invalido("modo licitação: informe a justificativa da composição própria")
    oficial = bases.servico(con_bases, i["base"], i["uf"], i["regime"], i["mes"], "COMPOSICAO", i["codigo"])
    arvore = Arvore(con_bases, i["base"], i["uf"], i["regime"], i["mes"])
    itens, retirados = separar_mao_de_obra(arvore, i["codigo"])
    retirados = [{k: r[k] for k in ("tipo", "codigo", "descricao", "coeficiente")} for r in retirados]
    if not retirados:
        raise obras.Invalido("a composição não tem mão de obra para trocar por empreitada")
    itens.append({"tipo": "LIVRE", "descricao": f"Mão de obra por empreitada ({fonte})"[:200], "unidade": oficial["unidade"],
                  "coeficiente": "1", "preco": obras._texto(preco), "classe": "mao_obra", "fonte": fonte})
    origem = {"base": i["base"], "uf": i["uf"], "mes": i["mes"], "regime": i["regime"], "codigo": i["codigo"],
              "empreitada": True}
    motivo = str(dados.get("motivo") or "").strip() or "mão de obra por empreitada"
    hn = criar_composicao_hn(con, con_bases, {"descricao": f"{oficial['descricao']} - MÃO DE OBRA POR EMPREITADA",
                                              "unidade": oficial["unidade"], "motivo": motivo,
                                              "justificativa": justificativa, "itens": itens}, orc["id"], origem)
    orcamento = trocar_servico(con, con_bases, no_id, {"tipo": "HN", "composicao_hn_id": hn["id"]})
    novo = next(l for l in orcamento["linhas"] if l["id"] == no_id)
    # mão de obra que ficou dentro de auxiliares que são quase todo material (ex.: preparo da argamassa)
    restante = max(Decimal(novo["custo_mao_obra"]) - preco, Decimal(0))
    return {"composicao_hn_id": hn["id"], "retirados": retirados, "mao_obra_restante": obras._texto(restante),
            "orcamento": orcamento}


def _composicao_produtiva(con: sqlite3.Connection, con_bases: sqlite3.Connection, arvore: Arvore, orc: dict,
                          codigo: int, prod: dict) -> str:
    """Composição HN = a oficial com a mão de obra dividida pela produtividade HN. Reusa a que já existe para a mesma
    composição, referência e produtividade (não enche a lista de composições HN de cópias)."""
    from hnobra.dados import base_hn
    from hnobra.nucleo.base_hn import coeficiente_produtivo

    pct = Decimal(prod["produtividade"])
    origem = {"base": arvore.base, "uf": arvore.uf, "mes": arvore.mes, "regime": arvore.regime, "codigo": codigo,
              "produtividade": obras._texto(pct.normalize())}
    for h in con.execute("SELECT id, origem FROM composicao_hn WHERE excluido_em IS NULL AND origem LIKE '%produtividade%'"):
        if json.loads(h[1] or "{}") == origem:
            return h[0]
    itens, mao = separar_mao_de_obra(arvore, codigo)
    itens += [{"tipo": m["tipo"], "codigo": m["codigo"],
               "coeficiente": obras._texto(coeficiente_produtivo(Decimal(m["coeficiente"]), pct))} for m in mao]
    oficial = bases.servico(con_bases, arvore.base, arvore.uf, arvore.regime, arvore.mes, "COMPOSICAO", codigo)
    rotulo = base_hn.ORIGENS_PRODUTIVIDADE.get(prod["origem"], prod["origem"])
    hn = criar_composicao_hn(con, con_bases, {
        "descricao": f"{oficial['descricao']} - PRODUTIVIDADE HN {obras._texto(pct.normalize())}%",
        "unidade": oficial["unidade"], "itens": itens,
        "motivo": f"produtividade da equipe HN {obras._texto(pct.normalize())}% da base ({rotulo}, {prod['data']})"},
        orc["id"], origem)
    return hn["id"]


def _horas(mao: list[dict], chave: str) -> Decimal:
    return sum((Decimal(m[chave]) for m in mao if str(m["unidade"]).strip().upper() == "H"), Decimal(0))


def aplicar_produtividade(con: sqlite3.Connection, con_bases: sqlite3.Connection, orc_id: str, aplicar: bool,
                          nos: list[str] | None = None) -> dict:
    """Produtividade da Base HN nos itens do orçamento: cada composição oficial com produtividade aprovada vira uma
    composição HN com a mão de obra dividida por ela. Custo e horas (cronograma e equipe) mudam juntos.
    Sem `aplicar`, só a prévia. Venda em licitação não muda (a referência é a composição oficial)."""
    from hnobra.dados import base_hn
    from hnobra.nucleo.base_hn import coeficiente_produtivo

    orc = obras._orcamento(con, orc_id)
    if orc["tipo"] == "venda" and _modo_da_obra(con, orc) == "licitacao":
        raise obras.Invalido("modo licitação: a venda usa a composição oficial como referência (art. 23, § 2º, da Lei "
                             "14.133/2021). Aplique a produtividade HN no orçamento meta")
    vigentes = base_hn.produtividades_vigentes(con, orc["base"]) if orc["base"] != "SICRO" else {}
    montado = obras.montar(con, orc_id)
    arvores = _Arvores(con_bases, orc["base"], trocas_do_orcamento(con, orc_id))
    modo = Modo(orc["arredondamento"])
    itens = []
    for l in montado["linhas"]:
        o = l.get("origem") or {}
        if l["tipo"] != "item" or o.get("tipo") != "COMPOSICAO" or o.get("codigo") not in vigentes or l["origem"].get("preco_hn"):
            continue
        if nos is not None and l["id"] not in nos:
            continue
        prod = vigentes[o["codigo"]]
        pct = Decimal(prod["produtividade"])
        arvore = arvores.de(o["uf"], o["regime"], o["mes"])
        resto, mao = separar_mao_de_obra(arvore, o["codigo"])
        for m in mao:
            m["coeficiente_hn"] = obras._texto(coeficiente_produtivo(Decimal(m["coeficiente"]), pct))
        novos = _para_arvore([{"tipo": x["tipo"], "codigo": x["codigo"], "coeficiente": x["coeficiente"], "preco": None,
                               "classe": None} for x in resto] +
                             [{"tipo": m["tipo"], "codigo": m["codigo"], "coeficiente": m["coeficiente_hn"], "preco": None,
                               "classe": None} for m in mao])
        custo, brutos = arvore.custo(novos)
        if not custo:
            continue
        c = repartir(custo, brutos)
        q = Decimal(l["quantidade"])
        itens.append({"no_id": l["id"], "descricao": l["descricao"], "codigo": o["codigo"], "unidade": l["unidade"],
                      "quantidade": l["quantidade"], "produtividade": prod["produtividade"],
                      "origem": base_hn.ORIGENS_PRODUTIVIDADE.get(prod["origem"], prod["origem"]), "data": prod["data"],
                      "custo_unitario_antes": l["custo_unitario"], "custo_unitario_depois": obras._texto(c.total),
                      "custo_antes": l["custo_total"], "custo_depois": obras._texto(arredondar(q * c.total, 2, modo)),
                      "horas_antes": obras._texto(arredondar(q * _horas(mao, "coeficiente"), 1, Modo.ARREDONDAR)),
                      "horas_depois": obras._texto(arredondar(q * _horas(mao, "coeficiente_hn"), 1, Modo.ARREDONDAR)),
                      "mao_obra": mao, "_arvore": arvore, "_prod": prod})
    totais = {"custo_antes": obras._texto(sum((Decimal(i["custo_antes"]) for i in itens), Decimal(0))),
              "custo_depois": obras._texto(sum((Decimal(i["custo_depois"]) for i in itens), Decimal(0))),
              "horas_antes": obras._texto(sum((Decimal(i["horas_antes"]) for i in itens), Decimal(0))),
              "horas_depois": obras._texto(sum((Decimal(i["horas_depois"]) for i in itens), Decimal(0)))}
    orcamento = None
    if aplicar and itens:
        for i in itens:
            hn_id = _composicao_produtiva(con, con_bases, i["_arvore"], orc, i["codigo"], i["_prod"])
            orcamento = trocar_servico(con, con_bases, i["no_id"], {"tipo": "HN", "composicao_hn_id": hn_id})
    for i in itens:
        del i["_arvore"], i["_prod"]
    return {"itens": itens, "totais": totais, "orcamento": orcamento or (obras.montar(con, orc_id) if aplicar else None)}


# ---------------------------------------------------------------- analítico, insumos e conferência

def _abrir(arvore: Arvore, itens: list[dict]) -> list[dict]:
    """Itens de uma composição HN com o preço de cada um na referência (e a marca de preço trocado)."""
    saida = []
    for i in itens:
        linha = {"tipo": i["tipo"], "codigo": i["codigo"], "descricao": i["descricao"], "unidade": i["unidade"],
                 "coeficiente": i["coeficiente"], "classe": i["classe"], "fonte": i["fonte"] or "", "atribuido_sp": 0,
                 "trocado": False}
        if i["tipo"] == "LIVRE":
            preco = Decimal(i["preco"])
        elif i["tipo"] == "INSUMO":
            preco, linha["classe"] = arvore.preco_de(i["codigo"])
            linha["trocado"] = i["codigo"] in arvore.trocas
        else:
            preco, linha["trocado"] = _custo_auxiliar(arvore, i["codigo"])
        saida.append(linha | {"preco": None if preco is None else obras._texto(preco)})
    return saida


def _custo_auxiliar(arvore: Arvore, codigo: int) -> tuple[Decimal | None, bool]:
    """Custo de uma composição auxiliar: o publicado, ou o recalculado se algum insumo dela teve o preço trocado."""
    if arvore.trocada(codigo):
        return arvore.custo_composicao(codigo)[0], True
    return bases.custo_unitario(arvore.con, arvore.base, arvore.uf, arvore.regime, arvore.mes, "COMPOSICAO", codigo), False


def sicro_aberta(arvore: Arvore, codigo: int) -> dict:
    """Composição do SICRO como o DNIT publica, com os preços usados no orçamento e a marca do que foi trocado."""
    aberta = bases.sicro_aberta(arvore.con, codigo, arvore.uf, arvore.regime, arvore.mes, arvore.preco_sicro)
    if aberta is None:
        raise obras.NaoEncontrado(f"composição {codigos.texto('SICRO', codigo)} não existe em SICRO {arvore.mes} {arvore.uf}")
    for l in aberta["linhas"]:
        l["trocado"] = False
        if l["tipo"] == "INSUMO":
            trocados = [c for c in (l["codigo"], l.get("codigo_improdutivo")) if c in arvore.trocas]
            if trocados:
                oficial = arvore.insumo(l["codigo"])["preco"]
                l |= {"trocado": True, "preco_oficial": None if oficial is None else obras._texto(oficial)}
        elif l["tipo"] == "COMPOSICAO" and arvore.trocada(l["codigo"]):
            oficial = bases.custo_unitario(arvore.con, arvore.base, arvore.uf, arvore.regime, arvore.mes, "COMPOSICAO", l["codigo"])
            l |= {"trocado": True, "preco_oficial": None if oficial is None else obras._texto(oficial)}
    return aberta


def analitico(con: sqlite3.Connection, con_bases: sqlite3.Connection, orc_id: str, tipo: str, codigo: int,
              hn_id: str | None, ref: tuple[str, str, str], unidade: str, custo: Decimal) -> list[dict]:
    """Primeiro nível da composição de um item, com os preços usados no orçamento."""
    orc = obras._orcamento(con, orc_id)
    arvore = Arvore(con_bases, orc["base"], *ref, trocas_do_orcamento(con, orc_id))
    if tipo == "HN":
        return _abrir(arvore, _itens_hn(con, hn_id or ""))
    if tipo == "INSUMO":
        return [{"tipo": "INSUMO", "codigo": codigo, "descricao": "(o próprio insumo)", "unidade": unidade,
                 "coeficiente": "1", "preco": obras._texto(custo), "atribuido_sp": 0, "trocado": codigo in arvore.trocas}]
    if orc["base"] == "SICRO":
        return sicro_aberta(arvore, codigo)["linhas"]
    linhas = bases.itens_composicao(con_bases, codigo, *ref)
    for l in linhas:
        l["trocado"] = False
        if l["tipo"] == "INSUMO" and l["codigo"] in arvore.trocas:
            l |= {"preco_oficial": l["preco"], "preco": obras._texto(arvore.trocas[l["codigo"]]), "trocado": True}
        elif l["tipo"] == "COMPOSICAO":
            preco, trocado = _custo_auxiliar(arvore, l["codigo"])
            if trocado and preco is not None:
                l |= {"preco_oficial": l["preco"], "preco": obras._texto(preco), "trocado": True}
    return linhas


def insumos_por_item(con: sqlite3.Connection, con_bases: sqlite3.Connection, orcamento: dict) -> dict[str, list[tuple]]:
    """Para cada item de um orçamento montado, os insumos que ele consome, abrindo as composições (oficiais e HN)
    até o fim: `[(chave, quantidade, dados)]`, com a quantidade já multiplicada pela do item e pelas etapas.

    `dados`: {codigo, descricao, unidade, classe, preco (o usado), preco_oficial, trocado, base}.
    """
    fator = obras._fatores(orcamento)
    arvores = _Arvores(con_bases, orcamento["base"], trocas_do_orcamento(con, orcamento["id"]))
    saida: dict[str, list[tuple]] = {}
    for l in orcamento["linhas"]:
        if l["tipo"] != "item":
            continue
        o = l["origem"]
        ref = (o["uf"], o["regime"], o["mes"])
        arvore = arvores.de(*ref)
        quantidade = Decimal(l["quantidade"]) * fator[l["id"]]
        coeficientes: dict[int, Decimal] = {}
        linhas = saida.setdefault(l["id"], [])

        def acumular(parcela: dict[int, Decimal], vezes: Decimal) -> None:
            for insumo, coef in parcela.items():
                coeficientes[insumo] = coeficientes.get(insumo, Decimal(0)) + coef * vezes

        if o["tipo"] == "INSUMO":
            acumular({o["codigo"]: Decimal(1)}, Decimal(1))
        elif o["tipo"] == "COMPOSICAO":
            acumular(arvore.explosao(o["codigo"]), Decimal(1))
        else:
            for i in _itens_hn(con, o.get("composicao_hn_id") or ""):
                coef = Decimal(i["coeficiente"])
                if i["tipo"] == "INSUMO":
                    acumular({i["codigo"]: Decimal(1)}, coef)
                elif i["tipo"] == "COMPOSICAO":
                    acumular(arvore.explosao(i["codigo"]), coef)
                else:
                    linhas.append((("livre", i["descricao"], i["unidade"], i["preco"]), coef * quantidade, {
                        "codigo": "HN", "descricao": i["descricao"], "unidade": i["unidade"], "classe": i["classe"] or "material",
                        "preco": Decimal(i["preco"]), "preco_oficial": None, "trocado": False, "base": orcamento["base"]}))
        for insumo, coef in coeficientes.items():
            dado = arvore.insumo(insumo)
            preco = arvore.preco_de(insumo)[0] if dado else None
            if preco is None:
                continue
            linhas.append(((*ref, insumo), coef * quantidade, {
                "codigo": insumo, "descricao": dado["descricao"], "unidade": dado["unidade"], "classe": dado["classe"],
                "preco": preco, "preco_oficial": dado["preco"], "trocado": insumo in arvore.trocas,
                "base": orcamento["base"]}))
    return saida


def insumos_do_orcamento(con: sqlite3.Connection, con_bases: sqlite3.Connection, orcamento: dict) -> dict[tuple, dict]:
    """Todos os insumos de um orçamento montado, abrindo as composições (oficiais e HN) até o fim.

    Chave -> {codigo, descricao, unidade, classe, preco (o usado), preco_oficial, trocado, quantidade, valor}.
    """
    saida: dict[tuple, dict] = {}
    for linhas in insumos_por_item(con, con_bases, orcamento).values():
        for chave, quantidade, dados in linhas:
            if chave not in saida:
                saida[chave] = dados | {"quantidade": Decimal(0), "valor": Decimal(0)}
            saida[chave]["quantidade"] += quantidade
            saida[chave]["valor"] += quantidade * saida[chave]["preco"]
    return saida


def nao_incluso(con: sqlite3.Connection, con_bases: sqlite3.Connection, orc_id: str) -> list[dict]:
    """Insumos que as composições do orçamento consomem mas a base não precifica (no SICRO, os ligantes betuminosos):
    entram como zero no custo e precisam ser orçados à parte. Quantidade total e os itens que os consomem."""
    orcamento = obras.montar(con, orc_id)
    if orcamento["base"] != "SICRO":
        return []
    fator = obras._fatores(orcamento)
    arvores = _Arvores(con_bases, orcamento["base"], {})
    saida: dict[int, dict] = {}
    for l in orcamento["linhas"]:
        if l["tipo"] != "item":
            continue
        o = l["origem"]
        arvore = arvores.de(o["uf"], o["regime"], o["mes"])
        consumo: dict[int, Decimal] = {}
        if o["tipo"] == "COMPOSICAO":
            consumo = dict(arvore.explosao(o["codigo"]))
        elif o["tipo"] == "HN":
            for i in _itens_hn(con, o.get("composicao_hn_id") or ""):
                parcela = {i["codigo"]: Decimal(1)} if i["tipo"] == "INSUMO" else arvore.explosao(i["codigo"]) if i["tipo"] == "COMPOSICAO" else {}
                for insumo, coef in parcela.items():
                    consumo[insumo] = consumo.get(insumo, Decimal(0)) + coef * Decimal(i["coeficiente"])
        quantidade = Decimal(l["quantidade"]) * fator[l["id"]]
        for insumo, coef in consumo.items():
            dado = arvore.insumo(insumo)
            if dado is None or dado["preco"] is not None or not quantidade:
                continue
            x = saida.setdefault(insumo, {"codigo": insumo, "descricao": dado["descricao"], "unidade": dado["unidade"],
                                          "quantidade": Decimal(0), "itens": []})
            x["quantidade"] += coef * quantidade
            x["itens"].append({"id": l["id"], "numero": l["numero"], "descricao": l["descricao"]})
    # aquisições já lançadas (itens cuja composição HN é a compra do material): abatem do que falta orçar
    adquirido: dict[int, Decimal] = {}
    aquisicoes = {l["id"]: l["aquisicao_insumo"] for l in obras._linhas(
        con, "SELECT id, aquisicao_insumo FROM composicao_hn WHERE aquisicao_insumo IS NOT NULL AND base=? AND excluido_em IS NULL",
        orcamento["base"])}
    for l in orcamento["linhas"]:
        insumo = aquisicoes.get(l["origem"].get("composicao_hn_id")) if l["tipo"] == "item" and l["origem"]["tipo"] == "HN" else None
        if insumo is not None:
            adquirido[insumo] = adquirido.get(insumo, Decimal(0)) + Decimal(l["quantidade"]) * fator[l["id"]]

    def texto(d: Decimal) -> str:
        return obras._texto(d.quantize(Decimal("0.0001")).normalize())

    return [x | {"quantidade": texto(x["quantidade"]), "adquirido": texto(adquirido.get(x["codigo"], Decimal(0))),
                 "falta": texto(max(x["quantidade"] - adquirido.get(x["codigo"], Decimal(0)), Decimal(0)))}
            for x in sorted(saida.values(), key=lambda x: x["descricao"])]


def lancar_aquisicao(con: sqlite3.Connection, con_bases: sqlite3.Connection, orc_id: str, dados: dict) -> dict:
    """Lança a aquisição de um material que a base não precifica (ligante betuminoso do SICRO) como item do orçamento.

    Cria uma composição HN de um item só (o material, com o preço e a fonte informados) e lança a quantidade que
    ainda falta orçar, na etapa do primeiro serviço que consome o material. A quantidade não muda sozinha depois.
    """
    orc = obras._orcamento(con, orc_id)
    codigo = int(obras._decimal(dados.get("insumo"), "insumo"))
    falta = next((x for x in nao_incluso(con, con_bases, orc_id) if x["codigo"] == codigo), None)
    rotulo = codigos.texto(orc["base"], codigo)
    if falta is None:
        raise obras.Invalido(f"o insumo {rotulo} não está entre os materiais sem preço deste orçamento")
    quantidade = Decimal(falta["falta"])
    if quantidade <= 0:
        raise obras.Invalido(f"a aquisição de {falta['descricao']} já está lançada para toda a quantidade")
    preco = obras._decimal(dados.get("preco"), "preço")
    fonte = str(dados.get("fonte") or "").strip()
    if preco <= 0:
        raise obras.Invalido("informe o preço de aquisição")
    if not fonte:
        raise obras.Invalido("informe a fonte do preço (por exemplo: ANP, preço médio de distribuição, UF e mês)")
    porque = "a base não publica preço deste material (no SICRO, aquisição de ligante betuminoso é orçada à parte)"
    hn = criar_composicao_hn(con, con_bases, {
        "descricao": f"Aquisição de {falta['descricao']}", "unidade": falta["unidade"], "motivo": porque,
        "justificativa": f"{porque}; preço de aquisição: {fonte}",
        "itens": [{"tipo": "LIVRE", "descricao": falta["descricao"], "unidade": falta["unidade"], "coeficiente": "1",
                   "preco": obras._texto(preco), "fonte": fonte, "classe": "material"}]}, orc_id)
    with con:
        obras._atualizar(con, "composicao_hn", hn["id"], aquisicao_insumo=codigo)
    pai = con.execute("SELECT pai_id FROM item_eap WHERE id=?", (falta["itens"][0]["id"],)).fetchone()[0]
    br = format(quantidade, "f").replace(".", ",")
    memoria = (f"Aquisição de material que a base não precifica. Consumo de {br} {falta['unidade']} nos itens "
               f"{', '.join(i['numero'] for i in falta['itens'])}. Preço: {fonte}. BDI diferenciado (fornecimento de material).")
    return obras.inserir_no(con, con_bases, orc_id, {"tipo": "item", "pai_id": pai, "quantidade": obras._texto(quantidade),
                                                     "memoria": memoria, "bdi_tipo": "diferenciado",
                                                     "origem": {"tipo": "HN", "composicao_hn_id": hn["id"]}})


_MOTIVOS = {"confere": "", "arredondamento": "diferença de até 1 centavo (arredondamento)",
            "sem_referencia": "o código não tem custo publicado nesta referência",
            "diverge": "custo diferente do publicado sem troca de preço registrada; confira o item ou atualize a data-base"}


def conferencia(con: sqlite3.Connection, con_bases: sqlite3.Connection, orc_id: str) -> dict:
    """Confere o custo unitário de cada item contra a base oficial e explica o que diverge e por quê."""
    orcamento = obras.montar(con, orc_id)
    trocas = trocas_do_orcamento(con, orc_id)
    oficiais = _Arvores(con_bases, orcamento["base"], {})
    linhas, resumo = [], {}
    for l in orcamento["linhas"]:
        if l["tipo"] != "item":
            continue
        o = l["origem"]
        oficial = oficiais.de(o["uf"], o["regime"], o["mes"])
        custo = Decimal(l["custo_unitario"])
        if o["tipo"] == "HN":
            hn = obter_composicao_hn(con, con_bases, o["composicao_hn_id"], orc_id)
            origem = hn["origem"]
            publicado = bases.custo_unitario(con_bases, origem["base"], origem["uf"], origem["regime"], origem["mes"],
                                             "COMPOSICAO", origem["codigo"]) if origem else None
            situacao = regra_conferencia.classificar(custo, publicado, propria=True)
            partes = [f"composição própria, cópia de {origem['base']} {codigos.texto(origem['base'], origem['codigo'])}" if origem
                      else "composição própria criada do zero", *hn["alteracoes"], f"motivo: {hn['motivo']}"]
            if hn["justificativa"]:
                partes.append(f"justificativa: {hn['justificativa']}")
            usados = _insumos_de(oficial, _para_arvore(_itens_hn(con, o["composicao_hn_id"]))) & set(trocas)
            partes += [f"insumo {codigos.texto(o['base'], c)} de {_numero(oficial.insumo(c)['preco'])} para {_numero(trocas[c])}"
                       for c in sorted(usados)]
            motivo = "; ".join(partes)
        else:
            publicado = bases.custo_unitario(con_bases, o["base"], o["uf"], o["regime"], o["mes"], o["tipo"], o["codigo"])
            situacao = regra_conferencia.classificar(custo, publicado, trocado=l["preco_trocado"])
            motivo = _MOTIVOS.get(situacao, "")
            if situacao == "preco_trocado":
                usados = {o["codigo"]} if o["tipo"] == "INSUMO" else set(oficial.explosao(o["codigo"]))
                motivo = "; ".join(f"insumo {codigos.texto(o['base'], c)} de {_numero(oficial.insumo(c)['preco'])} para {_numero(trocas[c])}"
                                   for c in sorted(usados & set(trocas)))
        resumo[situacao] = resumo.get(situacao, 0) + 1
        linhas.append({"id": l["id"], "numero": l["numero"], "codigo": o["codigo"], "descricao": l["descricao"],
                       "unidade": l["unidade"], "custo": obras._texto(custo),
                       "custo_oficial": None if publicado is None else obras._texto(publicado),
                       "diferenca": None if publicado is None else obras._texto(custo - publicado),
                       "situacao": situacao, "motivo": motivo})
    return {"orcamento_id": orc_id, "linhas": linhas, "resumo": resumo,
            "aprovado": not ({"diverge", "sem_referencia"} & set(resumo))}
