"""Contexto da obra para o orçamento: questionário, descrição livre, perguntas do assistente e projetos anexados.

O contexto é o que o engenheiro conta da obra antes de orçar (tipo de serviço, quem fornece o material, padrão,
prazo...). Fica aberto para edição: mudar o contexto não muda o orçamento sozinho; a leitura com IA é refeita e a
proposta passa pela prévia do pacote de troca.

Os PDFs anexados ficam em `<pasta de dados>/projetos/<obra>/<anexo>.pdf` (entram no backup junto com os bancos).
Planilhas e outros arquivos (tipo "arquivo") ficam na mesma pasta, com a extensão original; não contam como projeto.
"""

import json
import sqlite3
from pathlib import Path

from hnobra.dados import obras
from hnobra.dados.obras import Invalido, NaoEncontrado, _atualizar, _excluir, _inserir, _linha, _linhas

OPCOES = {
    "servico": ("construcao_nova", "reforma", "ampliacao", "reforma_e_ampliacao", "pavimentacao", "manutencao", "outro"),
    "fornecimento": ("material_e_mao_de_obra", "so_mao_de_obra", "mao_de_obra_e_parte_do_material"),
    "padrao": ("popular", "normal", "alto"),
    "contratante": ("privado", "publico"),
}
TEXTOS = ("prazo_desejado", "inicio_previsto", "descricao", "restricoes", "exclusoes", "entendimento")
VAZIO = {c: "" for c in (*OPCOES, *TEXTOS)} | {"perguntas": []}
PASTA_PROJETOS = "projetos"
TAMANHO_MAXIMO = 200 * 1024 * 1024


def _gravado(con: sqlite3.Connection, obra_id: str) -> dict | None:
    linhas = _linhas(con, "SELECT id, dados, alterado_em FROM contexto_obra WHERE obra_id=? AND excluido_em IS NULL", obra_id)
    return linhas[0] if linhas else None


def obter(con: sqlite3.Connection, obra_id: str) -> dict:
    obras.obter_obra(con, obra_id)  # 404 se a obra não existe
    g = _gravado(con, obra_id)
    dados = VAZIO | (json.loads(g["dados"]) if g else {})
    return dados | {"obra_id": obra_id, "alterado_em": g["alterado_em"] if g else None}


def _perguntas(lista) -> list[dict]:
    if not isinstance(lista, list):
        raise Invalido("perguntas: mande uma lista")
    saida = []
    for i, p in enumerate(lista, 1):
        if not isinstance(p, dict) or not str(p.get("pergunta") or "").strip():
            raise Invalido(f"pergunta {i}: falta o texto da pergunta")
        saida.append({"id": str(p.get("id") or f"p{i}"), "pergunta": str(p["pergunta"]).strip(),
                      "motivo": str(p.get("motivo") or "").strip(), "resposta": str(p.get("resposta") or "").strip()})
    return saida


def salvar(con: sqlite3.Connection, obra_id: str, dados: dict) -> dict:
    """Só os campos enviados mudam. `respostas`: {id da pergunta: resposta}."""
    atual = obter(con, obra_id)
    conhecidos = set(VAZIO) | {"respostas"}
    estranhos = sorted(set(dados) - conhecidos)
    if estranhos:
        raise Invalido(f"campo desconhecido no contexto: {', '.join(estranhos)}")
    novo = {k: atual[k] for k in VAZIO}
    for campo, opcoes in OPCOES.items():
        if campo in dados:
            valor = str(dados[campo] or "")
            if valor and valor not in opcoes:
                raise Invalido(f"{campo}: use um de {', '.join(opcoes)}")
            novo[campo] = valor
    for campo in TEXTOS:
        if campo in dados:
            novo[campo] = str(dados[campo] or "").strip()
    if "perguntas" in dados:
        novo["perguntas"] = _perguntas(dados["perguntas"])
    if "respostas" in dados:
        por_id = {p["id"]: p for p in novo["perguntas"]}
        for pid, resposta in (dados["respostas"] or {}).items():
            if pid not in por_id:
                raise Invalido(f"não existe a pergunta {pid}")
            por_id[pid]["resposta"] = str(resposta or "").strip()
    texto = json.dumps(novo, ensure_ascii=False)
    g = _gravado(con, obra_id)
    with con:
        if g:
            _atualizar(con, "contexto_obra", g["id"], dados=texto)
        else:
            _inserir(con, "contexto_obra", obra_id=obra_id, dados=texto)
    return obter(con, obra_id)


# ---------------------------------------------------------------- projetos anexados

def _contar_paginas(caminho: Path) -> int:
    import pypdfium2 as pdfium

    try:
        doc = pdfium.PdfDocument(str(caminho))
    except pdfium.PdfiumError as erro:
        raise Invalido("o arquivo não abriu como PDF (pode estar corrompido ou protegido por senha)") from erro
    try:
        return len(doc)
    finally:
        doc.close()


EXTENSOES_PLANILHA = (".xlsx", ".xlsm", ".csv")


def _publico(a: dict) -> dict:
    saida = {k: a[k] for k in ("id", "obra_id", "nome", "tamanho", "paginas", "criado_em")}
    tipo = a["tipo"] if "tipo" in a.keys() else "projeto"
    return saida | {"tipo": tipo, "planilha": Path(a["nome"]).suffix.lower() in EXTENSOES_PLANILHA}


def listar_anexos(con: sqlite3.Connection, obra_id: str, tipo: str = "projeto") -> list[dict]:
    obras.obter_obra(con, obra_id)
    return [_publico(a) for a in _linhas(con, "SELECT * FROM anexo WHERE obra_id=? AND tipo=? AND excluido_em IS NULL "
                                              "ORDER BY criado_em, nome", obra_id, tipo)]


def anexar_arquivo(con: sqlite3.Connection, pasta_dados: Path, obra_id: str, nome: str, conteudo: bytes) -> dict:
    """Planilha, memorial, orçamento anterior, qualquer arquivo que ajude a orçar. Guarda como veio."""
    obras.obter_obra(con, obra_id)
    if not conteudo:
        raise Invalido("o arquivo está vazio")
    if len(conteudo) > TAMANHO_MAXIMO:
        raise Invalido("arquivo maior que 200 MB")
    nome = Path(nome or "arquivo").name
    extensao = "".join(c for c in Path(nome).suffix.lower() if c.isalnum() or c == ".")[:10]
    pasta = Path(pasta_dados) / PASTA_PROJETOS / obra_id
    pasta.mkdir(parents=True, exist_ok=True)
    with con:
        anexo_id = _inserir(con, "anexo", obra_id=obra_id, nome=nome, arquivo="", tamanho=len(conteudo), paginas=0,
                            tipo="arquivo")
        relativo = f"{PASTA_PROJETOS}/{obra_id}/{anexo_id}{extensao}"
        (Path(pasta_dados) / relativo).write_bytes(conteudo)
        _atualizar(con, "anexo", anexo_id, arquivo=relativo)
    return _publico(_anexo(con, anexo_id))


def anexar(con: sqlite3.Connection, pasta_dados: Path, obra_id: str, nome: str, conteudo: bytes) -> dict:
    obras.obter_obra(con, obra_id)
    if not conteudo.startswith(b"%PDF"):
        raise Invalido("anexe o projeto em PDF (DWG e imagens ainda não são lidos: exporte as pranchas para PDF)")
    if len(conteudo) > TAMANHO_MAXIMO:
        raise Invalido("PDF maior que 200 MB: divida o arquivo por disciplina")
    pasta = Path(pasta_dados) / PASTA_PROJETOS / obra_id
    pasta.mkdir(parents=True, exist_ok=True)
    temporario = pasta / ".novo.pdf"
    temporario.write_bytes(conteudo)
    try:
        paginas = _contar_paginas(temporario)
    except Invalido:
        temporario.unlink(missing_ok=True)
        raise
    with con:
        anexo_id = _inserir(con, "anexo", obra_id=obra_id, nome=Path(nome or "projeto.pdf").name, arquivo="",
                            tamanho=len(conteudo), paginas=paginas)
        relativo = f"{PASTA_PROJETOS}/{obra_id}/{anexo_id}.pdf"
        temporario.replace(Path(pasta_dados) / relativo)
        _atualizar(con, "anexo", anexo_id, arquivo=relativo)
    return _publico(_anexo(con, anexo_id))


def _anexo(con: sqlite3.Connection, anexo_id: str) -> dict:
    try:
        return _linha(con, "SELECT * FROM anexo WHERE id=? AND excluido_em IS NULL", anexo_id)
    except NaoEncontrado:
        raise NaoEncontrado("anexo não encontrado") from None


def caminho(con: sqlite3.Connection, pasta_dados: Path, anexo_id: str) -> tuple[dict, Path]:
    a = _anexo(con, anexo_id)
    arquivo = Path(pasta_dados) / a["arquivo"]
    if not arquivo.is_file():
        raise NaoEncontrado(f"o arquivo de “{a['nome']}” sumiu da pasta de dados")
    return _publico(a), arquivo


def excluir_anexo(con: sqlite3.Connection, anexo_id: str) -> None:
    """Exclusão lógica: o PDF fica na pasta (restaurável pelo backup)."""
    _anexo(con, anexo_id)
    with con:
        _excluir(con, "anexo", "id=?", anexo_id)


def anexos_com_caminho(con: sqlite3.Connection, pasta_dados: Path, obra_id: str,
                       tipo: str = "projeto") -> list[tuple[dict, Path]]:
    return [caminho(con, pasta_dados, a["id"]) for a in listar_anexos(con, obra_id, tipo)]
