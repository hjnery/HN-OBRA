"""Pedir ao Claude (sem API): o programa guarda o pedido, o Claude (numa sessão do app) busca, lê e devolve o resultado."""

import copy
import io
from pathlib import Path

import pypdfium2 as pdfium
import pytest

from hnobra import desktop
from hnobra.ia import paginas
from conftest import ok
from test_ia import ANALISE, ITENS, _pdf


@pytest.fixture
def obra_com_projeto(casa, tmp_path):
    cliente, obra, venda_id = casa
    ok(cliente.post(f"/api/obras/{obra['id']}/anexos", files={"arquivo": ("arquitetura.pdf", _pdf(), "application/pdf")}))
    ok(cliente.put(f"/api/obras/{obra['id']}/contexto", json={"descricao": "Canil para a PAVCON", "fornecimento": "so_mao_de_obra"}))
    return cliente, obra, venda_id, tmp_path


def test_pedido_fica_aguardando_e_aparece_na_fila_com_tudo_que_o_claude_precisa(obra_com_projeto):
    cliente, obra, _, _ = obra_com_projeto
    p = ok(cliente.post(f"/api/obras/{obra['id']}/claude/analisar"))
    assert p["situacao"] == "aguardando" and p["modelo"] == "claude-app"
    # um pedido por vez na obra
    assert cliente.post(f"/api/obras/{obra['id']}/claude/orcar").status_code == 422
    fila = ok(cliente.get("/api/claude/pedidos"))
    assert [f["id"] for f in fila] == [p["id"]]
    f = fila[0]
    assert f["obra"]["nome"] == obra["nome"] and f["etapa"] == "analisar"
    assert f["data_base"] == {"base": "SINAPI", "uf": "PI", "mes": "2026-11", "regime": "SD"}
    assert Path(f["anexos"][0]["caminho"]).is_file() and f["anexos"][0]["paginas"] == 1
    assert f["arquivos"] == []
    assert "Canil para a PAVCON" in f["dados_da_obra"] and "so_mao_de_obra" in f["dados_da_obra"]
    assert "ANALISAR" in f["tarefa"] and f["regras"].startswith("Você é o engenheiro")
    assert f["esquema"]["required"] == list(ANALISE)


def test_fila_traz_as_planilhas_e_arquivos_da_obra(obra_com_projeto):
    cliente, obra, _, _ = obra_com_projeto
    ok(cliente.post(f"/api/obras/{obra['id']}/arquivos", files={"arquivo": ("licitada.csv", b"ITEM;DESCRICAO\n")}))
    ok(cliente.post(f"/api/obras/{obra['id']}/claude/orcar"))
    f = ok(cliente.get("/api/claude/pedidos"))[0]
    assert [a["nome"] for a in f["anexos"]] == ["arquitetura.pdf"]
    assert [a["nome"] for a in f["arquivos"]] == ["licitada.csv"] and Path(f["arquivos"][0]["caminho"]).is_file()


def test_pedido_sem_projeto_e_recusado(casa):
    cliente, obra, _ = casa
    r = cliente.post(f"/api/obras/{obra['id']}/claude/analisar")
    assert r.status_code == 422 and "PDF" in r.json()["detail"]


def test_claude_assume_e_devolve_a_analise(obra_com_projeto):
    cliente, obra, _, _ = obra_com_projeto
    p = ok(cliente.post(f"/api/obras/{obra['id']}/claude/analisar"))
    a = ok(cliente.post(f"/api/claude/pedidos/{p['id']}/assumir", json={"progresso": "lendo a prancha 1 de 8"}))
    assert a["situacao"] == "com_claude" and a["progresso"] == "lendo a prancha 1 de 8"
    assert ok(cliente.get("/api/claude/pedidos"))[0]["situacao"] == "com_claude"   # continua na fila até devolver
    feito = ok(cliente.post(f"/api/claude/pedidos/{p['id']}/resultado", json=ANALISE))
    assert feito["situacao"] == "concluida" and feito["resultado"]["analise"]["entendimento"].startswith("Baias")
    c = ok(cliente.get(f"/api/obras/{obra['id']}/contexto"))
    assert len(c["perguntas"]) == 2 and c["fornecimento"] == "so_mao_de_obra"   # escolha do engenheiro fica
    assert ok(cliente.get("/api/claude/pedidos")) == []
    # a lista da obra não trata pedido do app como leitura interrompida
    assert ok(cliente.get(f"/api/obras/{obra['id']}/leituras"))[0]["situacao"] == "concluida"


def test_resultado_fora_do_formato_e_recusado_inteiro(obra_com_projeto):
    cliente, obra, _, _ = obra_com_projeto
    p = ok(cliente.post(f"/api/obras/{obra['id']}/claude/analisar"))
    ruim = copy.deepcopy(ANALISE)
    del ruim["perguntas"]
    ruim["cor"] = "azul"
    ruim["servico"] = "castelo"
    r = cliente.post(f"/api/claude/pedidos/{p['id']}/resultado", json=ruim)
    assert r.status_code == 422
    texto = r.json()["detail"]
    assert "perguntas" in texto and "cor" in texto and "servico" in texto
    assert ok(cliente.get(f"/api/leituras/{p['id']}"))["situacao"] == "aguardando"
    assert ok(cliente.get(f"/api/obras/{obra['id']}/contexto"))["perguntas"] == []


def test_claude_devolve_itens_que_passam_pela_previa(obra_com_projeto):
    cliente, obra, _, _ = obra_com_projeto
    p = ok(cliente.post(f"/api/obras/{obra['id']}/claude/orcar"))
    feito = ok(cliente.post(f"/api/claude/pedidos/{p['id']}/resultado", json=ITENS))
    assert feito["resultado"]["pacote"]["conteudo"][0]["composicao_sugerida"] == {"base": "SINAPI", "codigo": "103328"}
    previa = ok(cliente.post(f"/api/leituras/{p['id']}/previa", json={}))
    assert previa["linhas"][0]["situacao"] == "entra" and previa["aplicado"] is False


def test_item_com_quantidade_invalida_volta_com_o_motivo(obra_com_projeto):
    cliente, obra, _, _ = obra_com_projeto
    p = ok(cliente.post(f"/api/obras/{obra['id']}/claude/orcar"))
    ruim = copy.deepcopy(ITENS)
    ruim["itens"][0]["quantidade"] = "cento e vinte"
    r = cliente.post(f"/api/claude/pedidos/{p['id']}/resultado", json=ruim)
    assert r.status_code == 422 and "quantidade" in r.json()["detail"]
    assert ok(cliente.get(f"/api/leituras/{p['id']}"))["situacao"] == "aguardando"


def test_cancelar_pedido_e_resultado_depois_do_cancelamento(obra_com_projeto):
    cliente, obra, _, _ = obra_com_projeto
    p = ok(cliente.post(f"/api/obras/{obra['id']}/claude/analisar"))
    assert ok(cliente.post(f"/api/leituras/{p['id']}/cancelar"))["situacao"] == "cancelada"
    assert cliente.post(f"/api/claude/pedidos/{p['id']}/resultado", json=ANALISE).status_code == 409
    assert ok(cliente.get("/api/claude/pedidos")) == []
    # cancelado, dá para pedir de novo
    assert ok(cliente.post(f"/api/obras/{obra['id']}/claude/analisar"))["situacao"] == "aguardando"


def test_paginas_viram_png_para_o_claude_ler(tmp_path):
    arq = tmp_path / "p.pdf"
    arq.write_bytes(_pdf(((595, 842), (2384, 1684))))
    saida = paginas.exportar_png(arq, tmp_path / "png")
    nomes = [Path(s["arquivo"]).name for s in saida]
    assert nomes[0] == "p01.png" and "p02.png" in nomes and any(n.startswith("p02-r") for n in nomes)
    assert all(Path(s["arquivo"]).is_file() for s in saida)


def test_janela_grava_o_endereco_para_o_claude_achar_o_programa(tmp_path):
    desktop.gravar_endereco(tmp_path, "http://127.0.0.1:5555")
    assert (tmp_path / "endereco.txt").read_text(encoding="utf-8") == "http://127.0.0.1:5555"
    desktop.apagar_endereco(tmp_path)
    assert not (tmp_path / "endereco.txt").exists()
