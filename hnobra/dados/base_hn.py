"""Base HN: banco de preços da HN, válido para todas as obras (obra particular).

Cada preço é de um insumo da base oficial (base + código, como manda o CLAUDE.md), numa UF, com a origem
(cotação, nota fiscal, compra, mediana de mercado ou mão de obra calculada), a data, a validade e a fonte.
O preço que vale é o aprovado mais recente (`hnobra.nucleo.base_hn.vigente`); os mais velhos ficam como histórico.
Proposto (sugerido pelo assistente) só vale depois de aprovado pelo usuário.

Nada muda nos orçamentos sozinho: a aba Mercado da obra mostra oficial × Base HN × mercado e a troca usa a
fonte "base_hn" (`hnobra.dados.precos.trocar`), com prévia, histórico e revisão pendente.
"""

import json
import sqlite3
from datetime import date
from decimal import Decimal

from hnobra.dados import bases, configuracao, obras
from hnobra.nucleo import base_hn as regra
from hnobra.nucleo import codigos

ORIGENS = {"cotacao": "cotação", "nota": "nota fiscal", "compra": "compra", "mercado": "mediana de mercado",
           "mao_obra": "mão de obra calculada", "obra_anterior": "obra anterior", "outro": "outro"}
SITUACOES = ("aprovado", "proposto")
_FONTE_TEXTO = ("fornecedor", "documento", "link", "observacao", "cidade")
PADROES = {"encargos": "70", "horas_dia": "8.8", "horas_mes": "220"}


def _data(texto, campo: str) -> str:
    try:
        return date.fromisoformat(str(texto)).isoformat()
    except ValueError:
        raise obras.Invalido(f"{campo}: use o formato AAAA-MM-DD") from None


def _arvore(con: sqlite3.Connection, con_bases: sqlite3.Connection, base: str, uf: str):
    """Referência mais recente da base na UF (preço oficial para comparar); sem ela, a mais recente da base."""
    from hnobra.dados import precos  # precos usa este módulo

    linha = con_bases.execute("""SELECT p.base, r.uf, r.regime, p.mes FROM referencia r JOIN pacote p ON p.id=r.pacote_id
                                 WHERE r.excluido_em IS NULL AND p.base=? AND r.uf=?
                                 ORDER BY p.mes DESC, CASE r.regime WHEN 'SD' THEN 0 WHEN 'CD' THEN 1 ELSE 2 END LIMIT 1""",
                              (base, uf)).fetchone()
    return precos.Arvore(con_bases, *linha) if linha else precos._referencia_padrao(con_bases, base)


def padroes(con: sqlite3.Connection) -> dict:
    """Encargos sociais da HN (%) e jornada, usados como sugestão no cálculo da mão de obra."""
    return PADROES | (configuracao.ler(con, "base_hn_padroes", {}) or {})


def salvar_padroes(con: sqlite3.Connection, dados: dict) -> dict:
    novo = padroes(con)
    for campo in PADROES:
        if campo in dados:
            valor = obras._decimal(dados[campo], campo)
            if campo != "encargos" and valor <= 0:
                raise obras.Invalido(f"{campo}: precisa ser maior que zero")
            novo[campo] = obras._texto(valor.normalize())
    configuracao.gravar(con, "base_hn_padroes", novo)
    return novo


def _saida(linha: dict, vigentes: set[str], hoje: date) -> dict:
    p = _preco(linha)
    return linha | {"fonte": json.loads(linha["fonte"]), "codigo": codigos.texto(linha["base"], linha["insumo"]),
                    "rotulo_origem": ORIGENS.get(linha["origem"], linha["origem"]),
                    "vigente": linha["id"] in vigentes, "vencido": regra.vencido(p, hoje)}


def _preco(linha: dict) -> regra.PrecoHN:
    return regra.PrecoHN(id=linha["id"], preco=Decimal(linha["preco"]), data=date.fromisoformat(linha["data"]),
                         situacao=linha["situacao"],
                         validade=date.fromisoformat(linha["validade"]) if linha["validade"] else None)


_CAMPOS = "id, base, insumo, descricao, unidade, uf, preco, origem, data, validade, fonte, situacao, criado_em"


def _todos(con: sqlite3.Connection, base: str | None = None, uf: str | None = None,
           insumo: int | None = None) -> list[dict]:
    filtros, params = ["excluido_em IS NULL"], []
    for campo, valor in (("base", base), ("uf", uf), ("insumo", insumo)):
        if valor is not None:
            filtros.append(f"{campo}=?")
            params.append(valor)
    return obras._linhas(con, f"SELECT {_CAMPOS} FROM preco_hn WHERE {' AND '.join(filtros)} "
                              "ORDER BY descricao, data DESC, criado_em DESC", *params)


def _ids_vigentes(linhas: list[dict]) -> set[str]:
    grupos: dict[tuple, list[dict]] = {}
    for l in linhas:
        grupos.setdefault((l["base"], l["insumo"], l["uf"]), []).append(l)
    ids = set()
    for grupo in grupos.values():
        # mesma data: vale o registrado por último
        escolhido = regra.vigente([_preco(l) for l in sorted(grupo, key=lambda l: l["criado_em"], reverse=True)])
        if escolhido:
            ids.add(escolhido.id)
    return ids


def listar(con: sqlite3.Connection, termo: str = "", base: str | None = None, uf: str | None = None,
           hoje: date | None = None) -> list[dict]:
    hoje = hoje or date.today()
    linhas = _todos(con, base, uf)
    vigentes = _ids_vigentes(linhas)
    palavras = [p for p in termo.lower().split() if p]
    return [_saida(l, vigentes, hoje) for l in linhas
            if all(p in f"{l['insumo']} {l['descricao']} {l['uf']}".lower() for p in palavras)]


def vigentes(con: sqlite3.Connection, base: str, uf: str, hoje: date | None = None) -> dict[int, dict]:
    """Insumo -> preço HN que vale na UF."""
    hoje = hoje or date.today()
    linhas = _todos(con, base, uf)
    ids = _ids_vigentes(linhas)
    return {l["insumo"]: _saida(l, ids, hoje) for l in linhas if l["id"] in ids}


def salvar(con: sqlite3.Connection, con_bases: sqlite3.Connection, dados: dict, hoje: date | None = None) -> dict:
    """Grava um preço na Base HN. Exige a fonte (fornecedor, documento, link ou observação)."""
    hoje = hoje or date.today()
    base = str(dados.get("base") or "SINAPI").upper()
    uf = str(dados.get("uf") or "").strip().upper()
    if len(uf) != 2:
        raise obras.Invalido("informe a UF do preço (o preço de material muda de um estado para outro)")
    insumo = int(obras._decimal(dados.get("insumo"), "código do insumo"))
    origem = obras._escolha(str(dados.get("origem") or ""), tuple(ORIGENS), "origem do preço")
    situacao = obras._escolha(str(dados.get("situacao") or "aprovado"), SITUACOES, "situação")
    preco = obras._decimal(dados.get("preco"), "preço")
    if preco <= 0:
        raise obras.Invalido("informe o preço, maior que zero")
    data = _data(dados.get("data") or hoje.isoformat(), "data do preço")
    validade = _data(dados["validade"], "validade") if dados.get("validade") else None
    if validade and validade < data:
        raise obras.Invalido("a validade não pode ser antes da data do preço")
    fonte_dada = dados.get("fonte") or {}
    fonte = {c: str(fonte_dada.get(c) or "").strip() for c in _FONTE_TEXTO} | {
        k: v for k, v in fonte_dada.items() if k not in _FONTE_TEXTO}
    if not any(fonte[c] for c in ("fornecedor", "documento", "link", "observacao")) and not fonte.get("calculo") \
            and not fonte.get("fontes"):
        raise obras.Invalido("diga de onde vem o preço: fornecedor, documento, link ou uma observação")
    dado = _arvore(con, con_bases, base, uf).insumo(insumo)
    if dado is None:
        raise obras.NaoEncontrado(f"insumo {codigos.texto(base, insumo)} não existe no {base} importado")
    with con:
        id = obras._inserir(con, "preco_hn", base=base, insumo=insumo, descricao=dado["descricao"], unidade=dado["unidade"],
                            uf=uf, preco=obras._texto(preco), origem=origem, data=data, validade=validade,
                            fonte=json.dumps(fonte, ensure_ascii=False), situacao=situacao)
    return next(l for l in listar(con, base=base, uf=uf, hoje=hoje) if l["id"] == id)


def aprovar(con: sqlite3.Connection, id: str) -> dict:
    linha = obras._linha(con, "SELECT id, base, uf FROM preco_hn WHERE id=? AND excluido_em IS NULL", id)
    with con:
        obras._atualizar(con, "preco_hn", id, situacao="aprovado")
    return next(l for l in listar(con, base=linha["base"], uf=linha["uf"]) if l["id"] == id)


def excluir(con: sqlite3.Connection, id: str) -> None:
    obras._linha(con, "SELECT id FROM preco_hn WHERE id=? AND excluido_em IS NULL", id)
    with con:
        obras._excluir(con, "preco_hn", "id=?", id)


# ---------------------------------------------------------------- mão de obra

def mao_obra(con: sqlite3.Connection, con_bases: sqlite3.Connection, dados: dict, hoje: date | None = None) -> dict:
    """Custo do insumo de mão de obra (H ou MES) pela diária, hora ou salário que a HN paga, mais os encargos dela.

    Com `gravar` falso só calcula (a tela mostra antes); com `gravar`, grava na Base HN com a memória do cálculo.
    """
    base = str(dados.get("base") or "SINAPI").upper()
    uf = str(dados.get("uf") or "").strip().upper()
    insumo = int(obras._decimal(dados.get("insumo"), "código do insumo"))
    dado = _arvore(con, con_bases, base, uf).insumo(insumo)
    if dado is None:
        raise obras.NaoEncontrado(f"insumo {codigos.texto(base, insumo)} não existe no {base} importado")
    from hnobra.dados import bases

    classificacao = con_bases.execute("SELECT classificacao FROM insumo i JOIN referencia r ON r.pacote_id=i.pacote_id "
                                      "JOIN pacote p ON p.id=r.pacote_id WHERE p.base=? AND i.codigo=? LIMIT 1",
                                      (base, insumo)).fetchone()
    if dado["classe"] != "mao_obra" or not bases.normalizar((classificacao or [""])[0] or "").startswith("mao de obra"):
        raise obras.Invalido(f"{dado['descricao']} não é uma função de mão de obra; use um preço de cotação ou nota")
    p = padroes(con)
    calculo = {"forma": str(dados.get("forma") or ""),
               "valor": obras._texto(obras._decimal(dados.get("valor"), "valor pago").normalize()),
               "encargos": obras._texto(obras._decimal(dados.get("encargos", p["encargos"]), "encargos").normalize()),
               "horas_dia": obras._texto(obras._decimal(dados.get("horas_dia") or p["horas_dia"], "horas por dia").normalize()),
               "horas_mes": obras._texto(obras._decimal(dados.get("horas_mes") or p["horas_mes"], "horas por mês").normalize())}
    try:
        preco = regra.custo_mao_obra(calculo["forma"], Decimal(calculo["valor"]), Decimal(calculo["encargos"]),
                                     dado["unidade"], Decimal(calculo["horas_dia"]), Decimal(calculo["horas_mes"]))
    except ValueError as erro:
        raise obras.Invalido(str(erro)) from None
    oficial = None if dado["preco"] is None else obras._texto(dado["preco"])
    if not dados.get("gravar"):
        return {"id": None, "insumo": insumo, "descricao": dado["descricao"], "unidade": dado["unidade"],
                "preco": obras._texto(preco), "preco_oficial": oficial, "fonte": {"calculo": calculo}}
    salvo = salvar(con, con_bases, {"base": base, "uf": uf, "insumo": insumo, "preco": preco, "origem": "mao_obra",
                                    "data": dados.get("data"), "validade": dados.get("validade"),
                                    "fonte": {"calculo": calculo, "observacao": dados.get("observacao") or ""}}, hoje)
    return salvo | {"preco_oficial": oficial}


def funcoes(con: sqlite3.Connection, con_bases: sqlite3.Connection, uf: str, termo: str = "", base: str = "SINAPI",
            hoje: date | None = None) -> dict:
    """Insumos de mão de obra da base (pedreiro, servente…) com o preço oficial e o da Base HN na UF."""
    uf = uf.strip().upper()
    arvore = _arvore(con, con_bases, base, uf)
    if not arvore.ref:
        return {"funcoes": [], "padroes": padroes(con), "referencia": None}
    hn = vigentes(con, base, uf, hoje)
    linhas = con_bases.execute("""SELECT i.codigo, i.descricao, i.unidade, i.classificacao, ip.preco FROM insumo i
                                  LEFT JOIN insumo_preco ip ON ip.codigo=i.codigo AND ip.referencia_id=?
                                  WHERE i.pacote_id=? ORDER BY i.descricao""", arvore.ref).fetchall()
    from hnobra.dados import bases

    palavras = [p for p in bases.normalizar(termo).split() if p]
    saida = []
    for codigo, descricao, unidade, classificacao, preco in linhas:
        # só as funções (pedreiro, servente…); EPI, alimentação e transporte são encargos complementares
        if not bases.normalizar(classificacao or "").startswith("mao de obra") or unidade.strip().upper() not in ("H", "MES"):
            continue
        if not all(p in bases.normalizar(f"{codigo} {descricao}") for p in palavras):
            continue
        saida.append({"codigo": codigo, "descricao": descricao, "unidade": unidade, "preco_oficial": preco,
                      "hn": hn.get(codigo)})
    saida.sort(key=lambda f: (f["hn"] is None, f["descricao"]))
    return {"funcoes": saida[:400], "padroes": padroes(con),
            "referencia": {"base": arvore.base, "uf": arvore.uf, "regime": arvore.regime, "mes": arvore.mes}}


# ---------------------------------------------------------------- da base de mercado

def de_mercado(con: sqlite3.Connection, con_bases: sqlite3.Connection, dados: dict, hoje: date | None = None) -> dict:
    """Grava a mediana dos preços de mercado registrados (notas e cotações; sem elas, a internet) como preço HN."""
    from hnobra.dados import mercado

    hoje = hoje or date.today()
    base = str(dados.get("base") or "SINAPI").upper()
    insumo = int(obras._decimal(dados.get("insumo"), "código do insumo"))
    comp, fontes = mercado.comparacao(con, insumo, None, hoje, base=base)
    if comp.mediana is None:
        raise obras.Invalido(f"insumo {codigos.texto(base, insumo)}: não há preço de mercado registrado")
    usadas = [f for f in fontes if f["tipo"] != "web"] or fontes
    return salvar(con, con_bases, {"base": base, "uf": dados.get("uf"), "insumo": insumo, "preco": comp.mediana,
                                   "origem": "mercado", "data": comp.mais_recente.isoformat(),
                                   "validade": dados.get("validade"),
                                   "fonte": {"fontes": usadas, "observacao": f"mediana de {len(usadas)} preço(s)"}}, hoje)


# ---------------------------------------------------------------- produtividade da equipe HN (por serviço)

ORIGENS_PRODUTIVIDADE = {"medicao": "medição em obra", "experiencia": "experiência da equipe",
                         "empreiteiro": "empreiteiro", "outro": "outro"}
_CAMPOS_P = "id, base, codigo, descricao, unidade, produtividade, origem, data, fonte, situacao, criado_em"


def _todas_produtividades(con: sqlite3.Connection, base: str | None = None) -> list[dict]:
    filtro, params = ("AND base=?", (base,)) if base else ("", ())
    return obras._linhas(con, f"SELECT {_CAMPOS_P} FROM produtividade_hn WHERE excluido_em IS NULL {filtro} "
                              "ORDER BY descricao, data DESC, criado_em DESC", *params)


def _ids_produtividade_vigente(linhas: list[dict]) -> set[str]:
    """Vale a aprovada mais recente de cada serviço (mesma data: a registrada por último)."""
    grupos: dict[tuple, list[dict]] = {}
    for l in linhas:
        grupos.setdefault((l["base"], l["codigo"]), []).append(l)
    ids = set()
    for grupo in grupos.values():
        aprovadas = [l for l in grupo if l["situacao"] == "aprovado"]
        if aprovadas:
            ids.add(max(aprovadas, key=lambda l: (l["data"], l["criado_em"]))["id"])
    return ids


def _mao_obra_hn(con_bases: sqlite3.Connection, base: str, codigo: int, produtividade: Decimal) -> list[dict]:
    from hnobra.dados import precos

    arvore = precos._referencia_padrao(con_bases, base)
    _, mao = precos.separar_mao_de_obra(arvore, codigo)
    return [m | {"coeficiente_hn": obras._texto(regra.coeficiente_produtivo(Decimal(m["coeficiente"]), produtividade))}
            for m in mao]


def produtividades(con: sqlite3.Connection, con_bases: sqlite3.Connection, termo: str = "",
                   base: str | None = None) -> list[dict]:
    linhas = _todas_produtividades(con, base)
    ids = _ids_produtividade_vigente(linhas)
    palavras = [p for p in termo.lower().split() if p]
    return [l | {"fonte": json.loads(l["fonte"]), "codigo_texto": codigos.texto(l["base"], l["codigo"]),
                 "rotulo_origem": ORIGENS_PRODUTIVIDADE.get(l["origem"], l["origem"]), "vigente": l["id"] in ids,
                 "mao_obra": _mao_obra_hn(con_bases, l["base"], l["codigo"], Decimal(l["produtividade"]))}
            for l in linhas if all(p in f"{l['codigo']} {l['descricao']}".lower() for p in palavras)]


def produtividades_vigentes(con: sqlite3.Connection, base: str) -> dict[int, dict]:
    """Código da composição -> produtividade HN que vale (aprovada mais recente)."""
    linhas = _todas_produtividades(con, base)
    ids = _ids_produtividade_vigente(linhas)
    return {l["codigo"]: l for l in linhas if l["id"] in ids}


def salvar_produtividade(con: sqlite3.Connection, con_bases: sqlite3.Connection, dados: dict,
                         hoje: date | None = None) -> dict:
    """Produtividade da equipe HN num serviço da base, em % (100 = igual à base). Exige a fonte."""
    from hnobra.dados import precos

    hoje = hoje or date.today()
    base = str(dados.get("base") or "SINAPI").upper()
    if base == "SICRO":
        raise obras.Invalido("no SICRO a produtividade é a da equipe da composição: não se ajusta por aqui")
    codigo = int(obras._decimal(dados.get("codigo"), "código da composição"))
    produtividade = obras._decimal(dados.get("produtividade"), "produtividade")
    try:
        regra.coeficiente_produtivo(Decimal(1), produtividade)
    except ValueError as e:
        raise obras.Invalido(str(e)) from None
    origem = obras._escolha(str(dados.get("origem") or ""), tuple(ORIGENS_PRODUTIVIDADE), "origem da produtividade")
    situacao = obras._escolha(str(dados.get("situacao") or "aprovado"), SITUACOES, "situação")
    data = _data(dados.get("data") or hoje.isoformat(), "data")
    fonte_dada = dados.get("fonte") or {}
    fonte = {c: str(fonte_dada.get(c) or "").strip() for c in ("obra", "documento", "observacao")}
    if not any(fonte.values()):
        raise obras.Invalido("diga de onde vem a produtividade: obra medida, documento ou uma observação")
    arvore = precos._referencia_padrao(con_bases, base)
    servico = bases.servico(con_bases, arvore.base, arvore.uf, arvore.regime, arvore.mes, "COMPOSICAO", codigo)
    if servico is None:
        raise obras.NaoEncontrado(f"composição {codigos.texto(base, codigo)} não existe no {base} importado")
    if not precos.separar_mao_de_obra(arvore, codigo)[1]:
        raise obras.Invalido("essa composição não tem mão de obra: a produtividade não muda nada nela")
    with con:
        id = obras._inserir(con, "produtividade_hn", base=base, codigo=codigo, descricao=servico["descricao"],
                            unidade=servico["unidade"], produtividade=obras._texto(produtividade.normalize()),
                            origem=origem, data=data, fonte=json.dumps(fonte, ensure_ascii=False), situacao=situacao)
    return next(l for l in produtividades(con, con_bases, base=base) if l["id"] == id)


def aprovar_produtividade(con: sqlite3.Connection, con_bases: sqlite3.Connection, id: str) -> dict:
    linha = obras._linha(con, "SELECT id, base FROM produtividade_hn WHERE id=? AND excluido_em IS NULL", id)
    with con:
        obras._atualizar(con, "produtividade_hn", id, situacao="aprovado")
    return next(l for l in produtividades(con, con_bases, base=linha["base"]) if l["id"] == id)


def excluir_produtividade(con: sqlite3.Connection, id: str) -> None:
    obras._linha(con, "SELECT id FROM produtividade_hn WHERE id=? AND excluido_em IS NULL", id)
    with con:
        obras._excluir(con, "produtividade_hn", "id=?", id)
