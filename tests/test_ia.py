"""Leitura com IA dos projetos: chave, páginas, análise (perguntas) e orçamento (pacote com prévia).

Tudo com um cliente falso: nenhum teste chama a API de verdade.
"""

import io
import json
import zipfile
from datetime import datetime
from types import SimpleNamespace

import pypdfium2 as pdfium
import pytest

from hnobra.dados import backup
from hnobra.ia import chave, leitura, paginas
from tests.conftest import ok


# ---------------------------------------------------------------- apoio

def _pdf(tamanhos=((595, 842),), texto="PLANTA BAIXA - SALA 3,50 x 3,10") -> bytes:
    doc = pdfium.PdfDocument.new()
    for largura, altura in tamanhos:
        doc.new_page(largura, altura)
    saida = io.BytesIO()
    doc.save(saida)
    return saida.getvalue()


def _uso(entrada=1000, saida=500, cache=0):
    return SimpleNamespace(input_tokens=entrada, output_tokens=saida, cache_read_input_tokens=cache,
                           cache_creation_input_tokens=0)


def _texto(dados, parada="end_turn"):
    return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(dados, ensure_ascii=False))],
                           stop_reason=parada, usage=_uso())


def _ferramenta(termos, tipo="composicao", ident="t1"):
    return SimpleNamespace(content=[SimpleNamespace(type="tool_use", id=ident, name="buscar_na_base",
                                                    input={"termos": termos, "tipo": tipo})],
                           stop_reason="tool_use", usage=_uso(cache=800))


class _Fluxo:
    def __init__(self, msg):
        self.msg = msg

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def get_final_message(self):
        return self.msg


class ClienteFalso:
    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.pedidos = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))

    def _stream(self, **kw):
        self.pedidos.append(kw | {"messages": list(kw["messages"])})
        return _Fluxo(self.respostas.pop(0))


ANALISE = {
    "entendimento": "Baias de canil e salas administrativas, construção nova em alvenaria.",
    "servico": "construcao_nova", "fornecimento": "", "padrao": "normal", "contratante": "",
    "documentos": [{"disciplina": "arquitetura", "situacao": "recebido", "observacao": "1 prancha"}],
    "faltando": ["projeto estrutural"], "incompatibilidades": ["área da sala diverge das cotas"],
    "premissas": ["fundação rasa"],
    "perguntas": [{"pergunta": "A HN fornece o material?", "motivo": "muda o custo pela metade"},
                  {"pergunta": "Qual o prazo desejado?", "motivo": "define equipes"}],
}

ITENS = {
    "itens": [
        {"etapa": "Alvenaria", "subetapa": "", "local": "", "descricao": "Alvenaria de vedação 14 cm",
         "unidade": "m2", "quantidade": "120.50", "memoria": "perímetro 40,17 m × 3,00 m", "base": "SINAPI",
         "codigo": "103328", "confianca": "media", "observacoes": ""},
        {"etapa": "Serviços preliminares", "subetapa": "", "local": "", "descricao": "Placa de obra",
         "unidade": "m2", "quantidade": "6", "memoria": "3,00 × 2,00", "base": "", "codigo": "",
         "confianca": "baixa", "observacoes": "sem composição certa"},
    ],
    "premissas": ["pé-direito 3,00 m"], "pendencias": ["confirmar fundação"],
}


@pytest.fixture
def obra_com_projeto(casa, tmp_path):
    cliente, obra, venda_id = casa
    ok(cliente.post(f"/api/obras/{obra['id']}/anexos",
                    files={"arquivo": ("arquitetura.pdf", _pdf(), "application/pdf")}))
    return cliente, obra, venda_id, tmp_path


# ---------------------------------------------------------------- chave

def test_chave_fica_num_arquivo_fora_do_banco_e_do_backup(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert chave.situacao(tmp_path)["origem"] == "nenhuma"
    chave.gravar(tmp_path, "  sk-ant-api03-abcdefghijklmnopWXYZ  ")
    s = chave.situacao(tmp_path)
    assert s == {"configurada": True, "origem": "arquivo", "final": "WXYZ"}
    assert chave.ler(tmp_path) == "sk-ant-api03-abcdefghijklmnopWXYZ"
    drive = tmp_path / "drive"
    drive.mkdir()
    copia = backup.fazer(tmp_path, drive, "manual", datetime(2026, 12, 18, 9, 0))
    with zipfile.ZipFile(drive / copia["arquivo"]) as z:
        assert not any("chave" in n for n in z.namelist())
    chave.apagar(tmp_path)
    assert chave.situacao(tmp_path)["origem"] == "nenhuma"


def test_chave_recusa_texto_que_nao_parece_chave(tmp_path):
    with pytest.raises(ValueError):
        chave.gravar(tmp_path, "minha senha")


def test_chave_do_ambiente(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-xyz-1234")
    assert chave.situacao(tmp_path) == {"configurada": True, "origem": "ambiente", "final": "1234"}


# ---------------------------------------------------------------- páginas

def test_pagina_pequena_vira_uma_imagem_e_prancha_grande_ganha_recortes(tmp_path):
    arq = tmp_path / "p.pdf"
    arq.write_bytes(_pdf(((595, 842), (2384, 1684))))   # A4 e A1
    lidas = paginas.preparar([("arquitetura.pdf", arq)])
    a4, a1 = lidas["paginas"]
    assert a4["recortes"] == 0 and a1["recortes"] >= 4
    imagens = [b for b in lidas["blocos"] if b["type"] == "image"]
    assert len(imagens) == 1 + 1 + a1["recortes"]
    assert all(b["source"]["media_type"] == "image/jpeg" for b in imagens)


def test_limite_de_imagens_tira_os_recortes_antes_das_visoes_gerais(tmp_path):
    arq = tmp_path / "p.pdf"
    arq.write_bytes(_pdf(((2384, 1684),) * 12))
    lidas = paginas.preparar([("a.pdf", arq)], limite_imagens=20)
    imagens = [b for b in lidas["blocos"] if b["type"] == "image"]
    assert len(imagens) <= 20 and len(lidas["paginas"]) == 12
    assert lidas["aviso"]


# ---------------------------------------------------------------- análise

def test_analisar_grava_entendimento_e_perguntas_no_contexto(obra_com_projeto):
    cliente, obra, _, pasta = obra_com_projeto
    ok(cliente.put(f"/api/obras/{obra['id']}/contexto", json={"descricao": "Canil para a PAVCON", "padrao": "alto"}))
    falso = ClienteFalso([_texto(ANALISE)])
    r = leitura.iniciar(pasta, obra["id"], "analisar", cliente=falso, em_segundo_plano=False)
    assert r["situacao"] == "concluida", r["erro"]
    assert r["custo_usd"] and r["tokens_entrada"] == 1000
    c = ok(cliente.get(f"/api/obras/{obra['id']}/contexto"))
    assert c["entendimento"].startswith("Baias") and len(c["perguntas"]) == 2
    assert c["padrao"] == "alto"            # escolha do engenheiro não é trocada pela IA
    assert c["servico"] == "construcao_nova"  # campo vazio recebe a sugestão
    pedido = falso.pedidos[0]
    assert pedido["model"] == "claude-opus-5-5" and pedido["fallbacks"] == "default"
    assert pedido["output_config"]["format"]["type"] == "json_schema"
    conteudo = pedido["messages"][0]["content"]
    assert any(b["type"] == "image" for b in conteudo)
    assert any("Canil para a PAVCON" in b.get("text", "") for b in conteudo)


def test_nova_analise_guarda_as_respostas_ja_dadas(obra_com_projeto):
    cliente, obra, _, pasta = obra_com_projeto
    leitura.iniciar(pasta, obra["id"], "analisar", cliente=ClienteFalso([_texto(ANALISE)]), em_segundo_plano=False)
    c = ok(cliente.get(f"/api/obras/{obra['id']}/contexto"))
    pid = c["perguntas"][0]["id"]
    ok(cliente.put(f"/api/obras/{obra['id']}/contexto", json={"respostas": {pid: "Sim, material e mão de obra"}}))
    falso = ClienteFalso([_texto(ANALISE)])
    leitura.iniciar(pasta, obra["id"], "analisar", cliente=falso, em_segundo_plano=False)
    c = ok(cliente.get(f"/api/obras/{obra['id']}/contexto"))
    respondida = [p for p in c["perguntas"] if p["resposta"]]
    assert len(respondida) == 1 and respondida[0]["resposta"] == "Sim, material e mão de obra"
    assert len(c["perguntas"]) == 2   # a mesma pergunta não se repete
    # a resposta vai para a IA na segunda leitura
    assert any("Sim, material e mão de obra" in b.get("text", "") for b in falso.pedidos[0]["messages"][0]["content"])


def test_sem_projeto_anexado_nao_chama_a_ia(casa, tmp_path):
    _, obra, _ = casa
    with pytest.raises(leitura.Invalido):
        leitura.iniciar(tmp_path, obra["id"], "analisar", cliente=ClienteFalso([]), em_segundo_plano=False)


def test_recusa_e_resposta_cortada_viram_erro_claro(obra_com_projeto):
    _, obra, _, pasta = obra_com_projeto
    r = leitura.iniciar(pasta, obra["id"], "analisar", cliente=ClienteFalso([_texto({}, "refusal")]),
                        em_segundo_plano=False)
    assert r["situacao"] == "erro" and "recus" in r["erro"]
    r = leitura.iniciar(pasta, obra["id"], "analisar", cliente=ClienteFalso([_texto({}, "max_tokens")]),
                        em_segundo_plano=False)
    assert r["situacao"] == "erro" and "cortada" in r["erro"]


def test_erro_da_api_nao_derruba_o_programa(obra_com_projeto):
    _, obra, _, pasta = obra_com_projeto

    class Quebrado(ClienteFalso):
        def _stream(self, **kw):
            raise RuntimeError("sem internet")

    r = leitura.iniciar(pasta, obra["id"], "analisar", cliente=Quebrado([]), em_segundo_plano=False)
    assert r["situacao"] == "erro" and "sem internet" in r["erro"]


# ---------------------------------------------------------------- orçamento

def test_orcar_busca_na_base_e_entrega_pacote_para_a_previa(obra_com_projeto):
    cliente, obra, _, pasta = obra_com_projeto
    falso = ClienteFalso([_ferramenta("alvenaria vedacao"), _texto(ITENS)])
    r = leitura.iniciar(pasta, obra["id"], "orcar", cliente=falso, em_segundo_plano=False)
    assert r["situacao"] == "concluida", r["erro"]
    # a ferramenta respondeu com composições da base da data-base do orçamento
    segunda = falso.pedidos[1]["messages"]
    resultado = segunda[-1]["content"][0]
    assert resultado["type"] == "tool_result" and resultado["tool_use_id"] == "t1"
    assert "SINAPI" in resultado["content"]
    pacote = r["resultado"]["pacote"]
    assert pacote["formato"] == "hnobra-pacote" and pacote["tipo"] == "itens_orcamento"
    assert pacote["conteudo"][0]["composicao_sugerida"] == {"base": "SINAPI", "codigo": "103328"}
    assert pacote["conteudo"][1]["composicao_sugerida"] is None
    assert r["resultado"]["pendencias"] == ["confirmar fundação"]
    # prévia pela API, sem gravar
    previa = ok(cliente.post(f"/api/leituras/{r['id']}/previa", json={"orcamento": "venda"}))
    assert previa["aplicado"] is False and len(previa["linhas"]) == 2


def test_ferramenta_com_entrada_invalida_devolve_erro_para_a_ia(obra_com_projeto):
    _, obra, _, pasta = obra_com_projeto
    ruim = SimpleNamespace(content=[SimpleNamespace(type="tool_use", id="t9", name="buscar_na_base", input={"tipo": "x"})],
                           stop_reason="tool_use", usage=_uso())
    falso = ClienteFalso([ruim, _texto(ITENS)])
    r = leitura.iniciar(pasta, obra["id"], "orcar", cliente=falso, em_segundo_plano=False)
    assert r["situacao"] == "concluida"
    bloco = falso.pedidos[1]["messages"][-1]["content"][0]
    assert bloco["is_error"] is True


def test_api_lista_leituras_e_mostra_situacao_da_chave(obra_com_projeto, monkeypatch):
    cliente, obra, _, pasta = obra_com_projeto
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert ok(cliente.get("/api/ia/chave"))["origem"] in ("nenhuma", "perfil")
    ok(cliente.put("/api/ia/chave", json={"chave": "sk-ant-api03-teste-0000"}))
    assert ok(cliente.get("/api/ia/chave"))["final"] == "0000"
    leitura.iniciar(pasta, obra["id"], "analisar", cliente=ClienteFalso([_texto(ANALISE)]), em_segundo_plano=False)
    lista = ok(cliente.get(f"/api/obras/{obra['id']}/leituras"))
    assert lista[0]["etapa"] == "analisar" and lista[0]["situacao"] == "concluida"


def test_aplicar_a_proposta_poe_os_itens_no_orcamento(obra_com_projeto):
    cliente, obra, venda_id, pasta = obra_com_projeto
    antes = ok(cliente.get(f"/api/orcamentos/{venda_id}"))
    r = leitura.iniciar(pasta, obra["id"], "orcar", cliente=ClienteFalso([_texto(ITENS)]), em_segundo_plano=False)
    previa = ok(cliente.post(f"/api/leituras/{r['id']}/previa", json={}))
    alvenaria = previa["linhas"][0]
    assert alvenaria["situacao"] == "entra", alvenaria
    feito = ok(cliente.post(f"/api/leituras/{r['id']}/aplicar", json={}))
    assert feito["aplicado"] is True
    depois = ok(cliente.get(f"/api/orcamentos/{venda_id}"))
    novos = [l for l in depois["linhas"] if l["tipo"] == "item"]
    assert len(novos) > len([l for l in antes["linhas"] if l["tipo"] == "item"])
    assert any("120.5" in str(l["quantidade"]) for l in novos)
