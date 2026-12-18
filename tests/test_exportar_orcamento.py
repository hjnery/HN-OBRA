"""Opções de exportação do orçamento (PDF e Excel), para mandar ao cliente o nível de detalhe que se quer:

- completo: quantidade, preço unitário e total de cada item (como sempre foi);
- item_total: os itens aparecem só com a descrição e o total (sem quantidade nem unitário);
- item_descricao: os itens aparecem só com a descrição; o valor fica na etapa (ex.: "Estrutura de concreto
  armado" com o total, e fôrma, armação e concreto listados sem valores);
- etapas: só as etapas com os totais, sem os itens.

Mais: esconder o código/fonte e esconder custo direto e BDI (fica só o preço).
"""

import io

import pypdfium2 as pdfium
import pytest
from openpyxl import load_workbook

from conftest import ok
from hnobra.relatorios import apresentacao


def _orc(cliente, orc):
    return ok(cliente.get(f"/api/orcamentos/{orc}"))


def _texto_pdf(conteudo: bytes) -> str:
    doc = pdfium.PdfDocument(conteudo)
    return "\n".join(doc[i].get_textpage().get_text_range() for i in range(len(doc)))


def _valores_excel(conteudo: bytes) -> list[list]:
    ws = load_workbook(io.BytesIO(conteudo)).active
    return [[c for c in linha] for linha in ws.iter_rows(values_only=True)]


def test_completo_mostra_tudo(casa):
    cliente, _, orc = casa
    o = _orc(cliente, orc)
    linhas = apresentacao.linhas(o, {})
    item = next(l for l in linhas if l["tipo"] == "item")
    assert item["quantidade"] and item["unitario"] and item["total"]
    assert [c["chave"] for c in apresentacao.colunas(o, {})] == ["numero", "codigo", "descricao", "unidade", "quantidade",
                                                                 "unitario", "total"]


def test_item_so_com_total(casa):
    cliente, _, orc = casa
    o = _orc(cliente, orc)
    op = {"detalhe": "item_total"}
    item = next(l for l in apresentacao.linhas(o, op) if l["tipo"] == "item")
    assert item["total"] and not item["quantidade"] and not item["unitario"]
    assert [c["chave"] for c in apresentacao.colunas(o, op)] == ["numero", "codigo", "descricao", "total"]


def test_item_so_descricao_e_o_valor_fica_na_etapa(casa):
    cliente, _, orc = casa
    o = _orc(cliente, orc)
    linhas = apresentacao.linhas(o, {"detalhe": "item_descricao", "codigo": False})
    item = next(l for l in linhas if l["tipo"] == "item")
    etapa = next(l for l in linhas if l["tipo"] == "grupo")
    assert item["descricao"] and not item["total"] and not item["quantidade"]
    assert etapa["total"]
    assert "codigo" not in [c["chave"] for c in apresentacao.colunas(o, {"detalhe": "item_descricao", "codigo": False})]


def test_so_etapas_tira_os_itens_e_o_total_bate(casa):
    cliente, _, orc = casa
    o = _orc(cliente, orc)
    linhas = apresentacao.linhas(o, {"detalhe": "etapas"})
    assert all(l["tipo"] != "item" for l in linhas)
    assert linhas[-1]["tipo"] == "total" and linhas[-1]["total"] == apresentacao.moeda(o["totais"]["preco_total"])


def test_opcao_invalida_e_recusada(casa):
    cliente, _, orc = casa
    with pytest.raises(ValueError):
        apresentacao.opcoes({"detalhe": "qualquer"})
    assert cliente.get(f"/api/orcamentos/{orc}/pdf/sintetico?detalhe=qualquer").status_code == 422


def test_pdf_sem_unitario_sem_codigo_e_sem_bdi(casa):
    cliente, _, orc = casa
    o = _orc(cliente, orc)
    item = next(l for l in o["linhas"] if l["tipo"] == "item")
    unitario = apresentacao.moeda(item["preco_unitario"])
    completo = _texto_pdf(cliente.get(f"/api/orcamentos/{orc}/pdf/sintetico").content)
    assert unitario in completo and "BDI" in completo
    r = cliente.get(f"/api/orcamentos/{orc}/pdf/sintetico?detalhe=item_total&codigo=false&bdi=false")
    assert r.status_code == 200
    texto = _texto_pdf(r.content)
    assert unitario not in texto
    assert apresentacao.moeda(item["preco_total"]) in texto
    assert "BDI" not in texto and "Custo direto" not in texto
    assert str(item["origem"]["codigo"]) not in texto


def test_excel_para_o_cliente_so_com_as_etapas(casa):
    cliente, _, orc = casa
    o = _orc(cliente, orc)
    r = cliente.get(f"/api/orcamentos/{orc}/excel/sintetico?detalhe=etapas")
    assert r.status_code == 200
    valores = _valores_excel(r.content)
    texto = " ".join(str(c) for linha in valores for c in linha if c is not None)
    assert "Estrutura" in texto and "CONCRETO FCK" not in texto.upper()
    totais = [linha for linha in valores if linha and "Total do orçamento" in [str(c) for c in linha]]
    assert totais
