"""Pacote de troca com o assistente: arquivo inválido é recusado com mensagem clara."""

import copy

import pytest

from hnobra.nucleo.pacote import PacoteInvalido, validar

ENVELOPE = {"formato": "hnobra-pacote", "versao": 1, "tipo": "itens_orcamento", "gerado_por": "assistente",
            "gerado_em": "2026-12-17T10:00:00-03:00", "obra": {"id": None, "nome": "Casa térrea"}}
ITEM = {"etapa": "03 Estrutura", "local": "Térreo", "descricao": "Concreto fck 25 MPa", "unidade": "m3",
        "quantidade": "4.35", "memoria": "sapatas e vigas baldrame",
        "composicao_sugerida": {"base": "SINAPI", "uf": "PI", "mes": "2026-11", "codigo": "94971"},
        "confianca": "alta", "observacoes": ""}
PRECO = {"base": "SINAPI", "codigo": "1379", "descricao": "Cimento CP II-32", "unidade": "kg", "preco": "0.72",
         "fonte": "web", "link": "https://exemplo.com.br/cimento", "data": "2026-12-10", "cidade": "Teresina"}
MODELO = {"tipologia": "residencial", "nome": "Casa térrea padrão",
          "atividades": [{"nome": "Fundação"}, {"nome": "Estrutura"}, {"nome": "Alvenaria"}],
          "dependencias": [{"de": "Fundação", "para": "Estrutura"},
                           {"de": "Estrutura", "para": "Alvenaria", "tipo": "II", "defasagem": 5}]}


def pacote(tipo="itens_orcamento", conteudo=None, **envelope):
    padrao = {"itens_orcamento": [ITEM], "precos_mercado": [PRECO], "modelo_sequencia": MODELO}
    return copy.deepcopy(ENVELOPE | {"tipo": tipo, "conteudo": padrao.get(tipo, []) if conteudo is None else conteudo}
                         | envelope)


def erros(dados) -> str:
    with pytest.raises(PacoteInvalido) as e:
        validar(dados)
    assert e.value.erros and str(e.value)
    return " | ".join(e.value.erros)


def test_pacotes_validos():
    p = validar(pacote())
    assert p["tipo"] == "itens_orcamento" and p["conteudo"][0]["quantidade"] == "4.35"
    assert p["conteudo"][0]["composicao_sugerida"] == {"base": "SINAPI", "codigo": 94971}
    assert p["conteudo"][0]["etapa"] == "Estrutura"          # o número da etapa é do app, não do pacote
    p = validar(pacote("precos_mercado"))
    assert p["conteudo"][0]["codigo"] == 1379 and p["conteudo"][0]["fonte"] == "web"
    p = validar(pacote("modelo_sequencia"))
    assert p["conteudo"]["dependencias"][0] == {"de": "Fundação", "para": "Estrutura", "tipo": "TI", "defasagem": 0}
    # item sem composição sugerida é válido: fica para escolha manual
    assert validar(pacote(conteudo=[ITEM | {"composicao_sugerida": None}]))["conteudo"][0]["composicao_sugerida"] is None


def test_nao_e_pacote():
    assert "não é um pacote" in erros([1, 2])
    assert "formato" in erros(pacote(formato="outro"))
    assert "versão 2" in erros(pacote(versao=2))
    assert "tipo" in erros(pacote(tipo="qualquer"))
    assert "conteudo" in erros({k: v for k, v in pacote().items() if k != "conteudo"})
    assert "vazio" in erros(pacote(conteudo=[]))
    assert "lista" in erros(pacote(conteudo={"a": 1}))


def test_tipos_que_o_app_nao_importa():
    assert "v2" in erros(pacote("nota_fiscal", conteudo=[{}]))
    assert "gerado pelo app" in erros(pacote("contexto_obra", conteudo={"x": 1}, gerado_por="app"))


def test_item_de_orcamento_com_erro_diz_qual_item_e_qual_campo():
    texto = erros(pacote(conteudo=[ITEM, ITEM | {"quantidade": "4,35"}, ITEM | {"descricao": " ", "unidade": ""}]))
    assert "item 2: quantidade" in texto and "ponto" in texto
    assert "item 3: descricao" in texto and "item 3: unidade" in texto
    assert "item 1" not in texto
    assert "texto" in erros(pacote(conteudo=[ITEM | {"quantidade": 4.35}]))       # número quebrado perde precisão
    assert "negativ" in erros(pacote(conteudo=[ITEM | {"quantidade": "-1"}]))
    assert "confianca" in erros(pacote(conteudo=[ITEM | {"confianca": "total"}]))
    assert "etapa" in erros(pacote(conteudo=[{k: v for k, v in ITEM.items() if k != "etapa"}]))
    assert "codigo" in erros(pacote(conteudo=[ITEM | {"composicao_sugerida": {"base": "SINAPI", "codigo": "abc"}}]))
    assert "base" in erros(pacote(conteudo=[ITEM | {"composicao_sugerida": {"base": "ORSE", "codigo": "1"}}]))
    assert "campo desconhecido" in erros(pacote(conteudo=[ITEM | {"preco": "10"}]))


def test_preco_de_mercado_com_erro():
    assert "preco" in erros(pacote("precos_mercado", conteudo=[PRECO | {"preco": "0"}]))
    assert "data" in erros(pacote("precos_mercado", conteudo=[PRECO | {"data": "10/12/2026"}]))
    assert "link" in erros(pacote("precos_mercado", conteudo=[PRECO | {"link": ""}]))       # pesquisa web exige o link
    assert "fonte" in erros(pacote("precos_mercado", conteudo=[PRECO | {"fonte": "boato"}]))
    assert "futuro" in erros(pacote("precos_mercado", conteudo=[PRECO | {"data": "2999-01-01"}]))
    # cotação não precisa de link, mas precisa de fornecedor
    assert validar(pacote("precos_mercado", conteudo=[PRECO | {"fonte": "cotacao", "link": "", "fornecedor": "Depósito X"}]))
    assert "fornecedor" in erros(pacote("precos_mercado", conteudo=[PRECO | {"fonte": "cotacao", "link": ""}]))


def test_modelo_de_sequencia_com_erro():
    assert "atividade" in erros(pacote("modelo_sequencia", conteudo=MODELO | {"atividades": []}))
    assert "Cobertura" in erros(pacote("modelo_sequencia", conteudo=MODELO | {
        "dependencias": [{"de": "Alvenaria", "para": "Cobertura"}]}))
    assert "repetida" in erros(pacote("modelo_sequencia", conteudo=MODELO | {
        "atividades": [{"nome": "Fundação"}, {"nome": "fundação"}]}))
    assert "circular" in erros(pacote("modelo_sequencia", conteudo=MODELO | {
        "dependencias": MODELO["dependencias"] + [{"de": "Alvenaria", "para": "Fundação"}]}))
    assert "tipo" in erros(pacote("modelo_sequencia", conteudo=MODELO | {
        "dependencias": [{"de": "Fundação", "para": "Estrutura", "tipo": "XX"}]}))
    assert "tipologia" in erros(pacote("modelo_sequencia", conteudo=MODELO | {"tipologia": "castelo"}))
