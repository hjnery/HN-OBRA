"""Leitura dos projetos com IA, rodando no computador do usuário pela API da Anthropic (Messages API).

Duas etapas:
- `analisar`: entende a obra e devolve entendimento, documentos, faltas, premissas e perguntas. O entendimento e as
  perguntas vão para o contexto da obra; escolhas já feitas pelo engenheiro e respostas já dadas não são trocadas.
- `orcar`: levanta quantitativos e escolhe composições com a ferramenta `buscar_na_base` (que consulta as bases
  importadas, na data-base do orçamento de venda). O resultado é um pacote `itens_orcamento`, que só entra no
  orçamento pela prévia do pacote de troca, com aprovação do engenheiro.

A leitura roda em segundo plano; a situação, o progresso, os tokens e o custo ficam na tabela `leitura_ia`.
"""

import json
import sqlite3
import threading
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from hnobra.dados import bases, contexto, obras
from hnobra.dados.banco import abrir
from hnobra.dados.obras import Invalido, NaoEncontrado, _atualizar, _inserir, _linha, _linhas
from hnobra.ia import chave, instrucoes, paginas
from hnobra.nucleo import pacote as regra
from hnobra.nucleo.dinheiro import Modo, arredondar

MODELO = "claude-opus-5-5"
ETAPAS = ("analisar", "orcar", "cotar")  # "cotar": só pelo Pedir ao Claude (pesquisa na internet)
MAX_TOKENS = {"analisar": 16000, "orcar": 64000}
MAX_VOLTAS = 60
# US$ por milhão de tokens (Claude Opus 5.5): entrada, gravação no cache, leitura do cache, saída
PRECO = {"entrada": Decimal("4"), "cache_gravacao": Decimal("5"), "cache_leitura": Decimal("0.20"), "saida": Decimal("20")}

_ATIVAS: set[str] = set()
_CANCELAR: set[str] = set()
_TRAVA = threading.Lock()


class Cancelada(Exception):
    pass


class ErroLeitura(Exception):
    pass


# ---------------------------------------------------------------- esquemas da resposta

_TEXTO = {"type": "string"}
_LISTA_TEXTO = {"type": "array", "items": _TEXTO}


def _objeto(propriedades: dict) -> dict:
    return {"type": "object", "properties": propriedades, "required": list(propriedades), "additionalProperties": False}


def _opcao(campo: str) -> dict:
    return {"type": "string", "enum": ["", *contexto.OPCOES[campo]]}


ESQUEMA_ANALISE = _objeto({
    "entendimento": _TEXTO,
    "servico": _opcao("servico"), "fornecimento": _opcao("fornecimento"), "padrao": _opcao("padrao"),
    "contratante": _opcao("contratante"),
    "documentos": {"type": "array", "items": _objeto({"disciplina": _TEXTO, "situacao": _TEXTO, "observacao": _TEXTO})},
    "faltando": _LISTA_TEXTO, "incompatibilidades": _LISTA_TEXTO, "premissas": _LISTA_TEXTO,
    "perguntas": {"type": "array", "items": _objeto({"pergunta": _TEXTO, "motivo": _TEXTO})},
})

ESQUEMA_ITENS = _objeto({
    "itens": {"type": "array", "items": _objeto({
        "etapa": _TEXTO, "subetapa": _TEXTO, "local": _TEXTO, "descricao": _TEXTO, "unidade": _TEXTO,
        "quantidade": _TEXTO, "memoria": _TEXTO, "base": _TEXTO, "codigo": _TEXTO,
        "confianca": {"type": "string", "enum": list(regra.CONFIANCAS)}, "observacoes": _TEXTO})},
    "premissas": _LISTA_TEXTO, "pendencias": _LISTA_TEXTO,
})

ESQUEMA_COTACAO = _objeto({
    "precos": {"type": "array", "items": _objeto({
        "codigo": _TEXTO, "descricao": _TEXTO, "unidade": _TEXTO, "preco": _TEXTO, "fornecedor": _TEXTO,
        "cidade": _TEXTO, "link": _TEXTO, "data": _TEXTO, "observacao": _TEXTO})},
    "observacoes": _LISTA_TEXTO,
})

FERRAMENTA = {
    "name": "buscar_na_base",
    "description": ("Busca composições ou insumos na base oficial da data-base desta obra (base, UF, mês e regime do "
                    "orçamento). Use palavras da descrição do serviço (todas precisam aparecer, em qualquer ordem) ou um "
                    "código. Devolve até 15 resultados com base, código, unidade, custo unitário e descrição. Use antes "
                    "de sugerir qualquer código."),
    "input_schema": {"type": "object", "properties": {
        "termos": {"type": "string", "description": "Palavras da descrição (ex.: \"alvenaria vedacao 9x19x19\") ou código."},
        "tipo": {"type": "string", "enum": ["composicao", "insumo"]}},
        "required": ["termos", "tipo"], "additionalProperties": False},
    "eager_input_streaming": True,
}


# ---------------------------------------------------------------- registro

def _publico(linha: dict) -> dict:
    saida = {k: linha[k] for k in ("id", "obra_id", "etapa", "situacao", "modelo", "erro", "progresso", "tokens_entrada",
                                   "tokens_saida", "tokens_cache", "custo_usd", "criado_em", "alterado_em")}
    saida["resultado"] = json.loads(linha["resultado"]) if linha["resultado"] else None
    return saida


def obter(con: sqlite3.Connection, leitura_id: str) -> dict:
    try:
        return _publico(_linha(con, "SELECT * FROM leitura_ia WHERE id=? AND excluido_em IS NULL", leitura_id))
    except NaoEncontrado:
        raise NaoEncontrado("leitura não encontrada") from None


def listar(con: sqlite3.Connection, obra_id: str) -> list[dict]:
    """Da mais nova para a mais antiga. Leitura que ficou 'rodando' com o programa fechado vira 'interrompida'."""
    obras.obter_obra(con, obra_id)
    linhas = _linhas(con, "SELECT * FROM leitura_ia WHERE obra_id=? AND excluido_em IS NULL ORDER BY criado_em DESC", obra_id)
    for l in linhas:
        if l["situacao"] == "rodando" and l["id"] not in _ATIVAS:
            with con:
                _atualizar(con, "leitura_ia", l["id"], situacao="interrompida",
                           erro="o programa foi fechado durante a leitura; rode de novo")
            l |= {"situacao": "interrompida", "erro": "o programa foi fechado durante a leitura; rode de novo"}
    return [_publico(l) for l in linhas]


def cancelar(con: sqlite3.Connection, leitura_id: str) -> dict:
    atual = obter(con, leitura_id)
    if atual["situacao"] == "rodando":
        _CANCELAR.add(leitura_id)
    elif atual["situacao"] in ("aguardando", "com_claude"):   # pedido ao Claude do app: cancela na hora
        with con:
            _atualizar(con, "leitura_ia", leitura_id, situacao="cancelada", progresso="Cancelado pelo usuário")
        atual = obter(con, leitura_id)
    return atual


def ocupada(con: sqlite3.Connection, obra_id: str) -> bool:
    """Há leitura pela API rodando ou pedido ao Claude do app em aberto nesta obra."""
    return any((l["situacao"] == "rodando" and l["id"] in _ATIVAS) or l["situacao"] in ("aguardando", "com_claude")
               for l in listar(con, obra_id))


def conferir_pedido(con: sqlite3.Connection, obra_id: str, etapa: str) -> dict:
    """O que precisa existir antes de ler (pela API ou pelo Claude do app). Devolve a obra."""
    if etapa not in ETAPAS:
        raise Invalido(f"etapa desconhecida: {etapa} (use {', '.join(ETAPAS)})")
    obra = obras.obter_obra(con, obra_id)
    if etapa == "cotar":
        if not any(o["tipo"] in ("venda", "meta") for o in obra["orcamentos"]):
            raise Invalido("a obra ainda não tem orçamento com insumos para cotar")
    elif not contexto.listar_anexos(con, obra_id):
        raise Invalido("anexe pelo menos um PDF de projeto antes de pedir a leitura")
    if etapa == "orcar" and not any(o["tipo"] == "venda" for o in obra["orcamentos"]):
        raise Invalido("a obra não tem orçamento de venda para receber os itens")
    if ocupada(con, obra_id):
        raise Invalido("já há uma leitura ou um pedido ao Claude em aberto nesta obra; espere terminar ou cancele")
    return obra


# ---------------------------------------------------------------- início

def iniciar(pasta_dados, obra_id: str, etapa: str, cliente=None, em_segundo_plano: bool = True) -> dict:
    """Confere o que precisa, registra a leitura e roda (em segundo plano, no programa)."""
    con = abrir(Path(pasta_dados), "obras")
    try:
        obras.criar_esquema(con)
        if etapa == "cotar":
            raise Invalido("a cotação na internet é feita pelo Pedir ao Claude (botão Pedir cotação ao Claude)")
        with _TRAVA:
            conferir_pedido(con, obra_id, etapa)
            with con:
                leitura_id = _inserir(con, "leitura_ia", obra_id=obra_id, etapa=etapa, situacao="rodando", modelo=MODELO,
                                      progresso="Preparando as pranchas", tokens_entrada=0, tokens_saida=0,
                                      tokens_cache=0, custo_usd="0")
            _ATIVAS.add(leitura_id)
    finally:
        con.close()
    if em_segundo_plano:
        threading.Thread(target=_rodar, args=(Path(pasta_dados), leitura_id, cliente), daemon=True,
                         name=f"leitura-ia-{leitura_id[:8]}").start()
    else:
        _rodar(Path(pasta_dados), leitura_id, cliente)
    con = abrir(Path(pasta_dados), "obras")
    try:
        return obter(con, leitura_id)
    finally:
        con.close()


def _mensagem_de_erro(erro: Exception) -> str:
    try:
        import anthropic
    except ImportError:  # pragma: no cover
        return str(erro)
    if isinstance(erro, anthropic.AuthenticationError):
        return "a chave da API foi recusada: confira em Configurações › Leitura com IA"
    if isinstance(erro, anthropic.PermissionDeniedError):
        return "a conta da API não tem acesso a este modelo ou está sem crédito (console.anthropic.com)"
    if isinstance(erro, anthropic.RateLimitError):
        return "limite de uso da API atingido; espere alguns minutos e rode de novo"
    if isinstance(erro, anthropic.APIConnectionError):
        return "sem conexão com a API da Anthropic (internet ou firewall)"
    if isinstance(erro, anthropic.APIStatusError):
        return f"a API respondeu com erro {erro.status_code}: {erro.message}"
    if "api_key" in str(erro).lower() or "auth" in type(erro).__name__.lower():
        return "nenhuma chave da API configurada: informe em Configurações › Leitura com IA"
    return str(erro) or type(erro).__name__


def _rodar(pasta_dados: Path, leitura_id: str, cliente) -> None:
    con, con_bases = abrir(pasta_dados, "obras"), abrir(pasta_dados, "bases")
    try:
        bases.criar_esquema(con_bases)
        try:
            if cliente is None:
                cliente = chave.criar_cliente(pasta_dados)
            resultado = executar(con, con_bases, pasta_dados, leitura_id, cliente)
            with con:
                _atualizar(con, "leitura_ia", leitura_id, situacao="concluida", progresso="Concluída",
                           resultado=json.dumps(resultado, ensure_ascii=False))
        except Cancelada:
            with con:
                _atualizar(con, "leitura_ia", leitura_id, situacao="cancelada", progresso="Cancelada pelo usuário")
        except Exception as erro:  # a leitura nunca derruba o programa: o erro fica registrado
            with con:
                _atualizar(con, "leitura_ia", leitura_id, situacao="erro", erro=_mensagem_de_erro(erro))
    finally:
        _ATIVAS.discard(leitura_id)
        _CANCELAR.discard(leitura_id)
        con.close()
        con_bases.close()


# ---------------------------------------------------------------- execução

def _campo(bloco, nome: str, padrao=None):
    return bloco.get(nome, padrao) if isinstance(bloco, dict) else getattr(bloco, nome, padrao)


class _Contador:
    def __init__(self, con: sqlite3.Connection, leitura_id: str):
        self.con, self.id = con, leitura_id
        self.entrada = self.gravacao = self.leitura = self.saida = 0

    def somar(self, uso) -> None:
        self.entrada += _campo(uso, "input_tokens", 0) or 0
        self.gravacao += _campo(uso, "cache_creation_input_tokens", 0) or 0
        self.leitura += _campo(uso, "cache_read_input_tokens", 0) or 0
        self.saida += _campo(uso, "output_tokens", 0) or 0

    def custo(self) -> Decimal:
        total = (self.entrada * PRECO["entrada"] + self.gravacao * PRECO["cache_gravacao"]
                 + self.leitura * PRECO["cache_leitura"] + self.saida * PRECO["saida"]) / Decimal(1_000_000)
        return arredondar(total, 4, Modo.ARREDONDAR)

    def gravar(self, progresso: str) -> None:
        if self.id in _CANCELAR:
            raise Cancelada()
        with self.con:
            _atualizar(self.con, "leitura_ia", self.id, progresso=progresso, tokens_entrada=self.entrada + self.gravacao,
                       tokens_cache=self.leitura, tokens_saida=self.saida, custo_usd=str(self.custo()))


def _dados_da_obra(con: sqlite3.Connection, obra: dict, etapa: str) -> str:
    ctx = contexto.obter(con, obra["id"])
    linhas = ["DADOS DA OBRA (cadastro no HN OBRA):"]
    for campo in ("nome", "cliente", "endereco", "municipio", "uf", "tipologia", "modo", "area", "pavimentos", "unidades"):
        if obra.get(campo) not in (None, ""):
            linhas.append(f"- {campo}: {obra[campo]}")
    venda = next((o for o in obra["orcamentos"] if o["tipo"] == "venda"), None)
    if venda:
        linhas.append(f"- data-base do orçamento: {venda['base']} {venda['uf']} {venda['mes']} regime {venda['regime']}")
    linhas.append("\nCONTEXTO CONTADO PELO ENGENHEIRO:")
    for campo in (*contexto.OPCOES, *contexto.TEXTOS):
        if campo != "entendimento" and ctx.get(campo):
            linhas.append(f"- {campo}: {ctx[campo]}")
    respondidas = [p for p in ctx["perguntas"] if p["resposta"]]
    if respondidas:
        linhas.append("\nPERGUNTAS JÁ RESPONDIDAS PELO ENGENHEIRO:")
        linhas += [f"- {p['pergunta']} → {p['resposta']}" for p in respondidas]
    if etapa == "orcar":
        if ctx.get("entendimento"):
            linhas.append(f"\nSEU ENTENDIMENTO DA OBRA (análise anterior):\n{ctx['entendimento']}")
        if venda:
            orc = obras.montar(con, venda["id"])
            itens = [l for l in orc["linhas"] if l["tipo"] == "item"]
            linhas.append(f"\nITENS QUE JÁ ESTÃO NO ORÇAMENTO DE VENDA ({len(itens)}):")
            linhas += [f"- {l['numero']} {l['descricao'][:90]} | {l['unidade']} | {l['quantidade']}" for l in itens[:400]]
    return "\n".join(linhas)


def _chamar(cliente, contador: _Contador, **pedido):
    with cliente.beta.messages.stream(**pedido) as fluxo:
        resposta = fluxo.get_final_message()
    contador.somar(_campo(resposta, "usage"))
    parada = _campo(resposta, "stop_reason")
    if parada == "refusal":
        raise ErroLeitura("a IA recusou o pedido (filtro de segurança); revise os anexos e rode de novo")
    if parada == "max_tokens":
        raise ErroLeitura("a resposta da IA foi cortada por tamanho; anexe menos pranchas por vez ou rode de novo")
    return resposta, parada


def _json_final(resposta) -> dict:
    texto = "".join(_campo(b, "text", "") or "" for b in _campo(resposta, "content", []) if _campo(b, "type") == "text")
    try:
        return json.loads(texto)
    except ValueError:
        raise ErroLeitura("a resposta da IA veio fora do formato esperado; rode de novo") from None


def _buscar(con_bases: sqlite3.Connection, venda: dict, entrada) -> tuple[str, bool]:
    if not isinstance(entrada, dict):
        return "entrada inválida: mande {\"termos\": \"...\", \"tipo\": \"composicao\"}", True
    termos, tipo = entrada.get("termos"), entrada.get("tipo")
    if not isinstance(termos, str) or not termos.strip() or len(termos) > 200:
        return "termos: escreva de 1 a 200 caracteres", True
    if tipo not in ("composicao", "insumo"):
        return "tipo: use \"composicao\" ou \"insumo\"", True
    achados = bases.buscar(con_bases, termos.strip(), tipo, venda["uf"], venda["regime"], venda["mes"], limite=15,
                           base=venda["base"])
    if not achados:
        return ("nenhum resultado na base para essas palavras; tente menos palavras, sinônimos ou a forma usada nas "
                "bases (ex.: \"pintura latex acrilica\", \"contrapiso\", \"alvenaria vedacao\")"), False
    return "\n".join(f"{a['base']} {a['codigo']} | {a['unidade']} | {a['valor'] if a['valor'] is not None else 'sem custo'} | "
                     f"{a['descricao']}" for a in achados), False


def _aplicar_analise(con: sqlite3.Connection, obra_id: str, analise: dict) -> None:
    atual = contexto.obter(con, obra_id)
    partes = [str(analise.get("entendimento") or "").strip()]
    for titulo, chave_ in (("Falta", "faltando"), ("Incompatibilidades", "incompatibilidades"), ("Premissas", "premissas")):
        itens = [str(x).strip() for x in analise.get(chave_) or [] if str(x).strip()]
        if itens:
            partes.append(f"{titulo}:\n" + "\n".join(f"- {x}" for x in itens))
    mudar: dict = {"entendimento": "\n\n".join(p for p in partes if p)}
    for campo, opcoes in contexto.OPCOES.items():
        if not atual[campo] and analise.get(campo) in opcoes:
            mudar[campo] = analise[campo]
    respondidas = [p for p in atual["perguntas"] if p["resposta"]]
    ja = {regra.chave(p["pergunta"]) for p in respondidas}
    usados = {p["id"] for p in respondidas}
    novas, n = [], 1
    for q in analise.get("perguntas") or []:
        texto = str(q.get("pergunta") or "").strip()
        if not texto or regra.chave(texto) in ja:
            continue
        while f"p{n}" in usados:
            n += 1
        usados.add(f"p{n}")
        ja.add(regra.chave(texto))
        novas.append({"id": f"p{n}", "pergunta": texto, "motivo": str(q.get("motivo") or ""), "resposta": ""})
    mudar["perguntas"] = respondidas + novas
    contexto.salvar(con, obra_id, mudar)


def _pacote(obra: dict, dados: dict) -> dict:
    itens = []
    for i in dados.get("itens") or []:
        base, codigo = str(i.get("base") or "").strip(), str(i.get("codigo") or "").strip()
        itens.append({
            "etapa": i.get("etapa", ""), "subetapa": i.get("subetapa", ""), "local": i.get("local", ""),
            "descricao": i.get("descricao", ""), "unidade": i.get("unidade", ""), "quantidade": str(i.get("quantidade", "")),
            "memoria": i.get("memoria", ""), "composicao_sugerida": {"base": base, "codigo": codigo} if base and codigo else None,
            "confianca": i.get("confianca") or "media", "observacoes": i.get("observacoes", "")})
    pacote = {"formato": regra.FORMATO, "versao": regra.VERSAO, "tipo": "itens_orcamento", "gerado_por": "assistente",
              "gerado_em": datetime.now().astimezone().isoformat(timespec="seconds"),
              "obra": {"id": obra["id"], "nome": obra["nome"]}, "conteudo": itens}
    try:
        regra.validar(pacote)
    except regra.PacoteInvalido as erro:
        raise ErroLeitura("a proposta da IA tem itens inválidos: " + " · ".join(erro.erros[:5])) from erro
    return pacote


def executar(con: sqlite3.Connection, con_bases: sqlite3.Connection, pasta_dados: Path, leitura_id: str, cliente) -> dict:
    leitura = obter(con, leitura_id)
    etapa, obra = leitura["etapa"], obras.obter_obra(con, leitura["obra_id"])
    contador = _Contador(con, leitura_id)
    anexos = contexto.anexos_com_caminho(con, pasta_dados, obra["id"])
    lidas = paginas.preparar([(a["nome"], caminho) for a, caminho in anexos])
    contador.gravar(f"Lendo {len(lidas['paginas'])} página(s) de projeto")

    tarefa = instrucoes.ANALISAR if etapa == "analisar" else instrucoes.ORCAR
    conteudo = [{"type": "text", "text": "PROJETOS DA OBRA (pranchas):"}, *lidas["blocos"],
                {"type": "text", "text": _dados_da_obra(con, obra, etapa)},
                {"type": "text", "text": tarefa}]
    mensagens: list = [{"role": "user", "content": conteudo}]
    pedido = {"model": MODELO, "max_tokens": MAX_TOKENS[etapa], "system": instrucoes.SISTEMA, "messages": mensagens,
              "thinking": {"type": "adaptive"}, "cache_control": {"type": "ephemeral"},
              "output_config": {"effort": "high", "format": {"type": "json_schema",
                                                             "schema": ESQUEMA_ANALISE if etapa == "analisar" else ESQUEMA_ITENS}},
              "betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}

    if etapa == "analisar":
        contador.gravar("A IA está lendo os projetos")
        resposta, _ = _chamar(cliente, contador, **pedido)
        analise = _json_final(resposta)
        _aplicar_analise(con, obra["id"], analise)
        contador.gravar("Análise pronta")
        return {"analise": analise, "paginas": lidas["paginas"], "aviso": lidas["aviso"]}

    venda = next(o for o in obra["orcamentos"] if o["tipo"] == "venda")
    pedido["tools"] = [FERRAMENTA]
    buscas = 0
    for _ in range(MAX_VOLTAS):
        contador.gravar(f"Levantando quantitativos ({buscas} consulta(s) à base)")
        resposta, parada = _chamar(cliente, contador, **pedido)
        if parada != "tool_use":
            dados = _json_final(resposta)
            pacote = _pacote(obra, dados)
            contador.gravar(f"Proposta pronta: {len(pacote['conteudo'])} itens")
            return {"pacote": pacote, "premissas": dados.get("premissas") or [], "pendencias": dados.get("pendencias") or [],
                    "paginas": lidas["paginas"], "aviso": lidas["aviso"]}
        mensagens.append({"role": "assistant", "content": _campo(resposta, "content")})
        resultados = []
        for bloco in _campo(resposta, "content", []):
            if _campo(bloco, "type") != "tool_use":
                continue
            if _campo(bloco, "name") == "buscar_na_base":
                texto, falhou = _buscar(con_bases, venda, _campo(bloco, "input"))
                buscas += 1
            else:
                texto, falhou = f"ferramenta desconhecida: {_campo(bloco, 'name')}", True
            resultados.append({"type": "tool_result", "tool_use_id": _campo(bloco, "id"), "content": texto,
                               **({"is_error": True} if falhou else {})})
        mensagens.append({"role": "user", "content": resultados})
    raise ErroLeitura(f"a IA passou de {MAX_VOLTAS} rodadas de consulta sem terminar; rode de novo")
