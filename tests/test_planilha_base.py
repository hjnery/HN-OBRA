"""Fase 5 da Base HN: outras bases (ORSE, SEINFRA, SETOP, SBC, TCPO…) pela planilha no modelo HN.

Layout diferente = erro claro; nada é gravado pela metade (CLAUDE.md, regra 6)."""

import io
from decimal import Decimal as D

import openpyxl
import pytest

from conftest import ok
from hnobra.importadores import planilha
from hnobra.importadores.planilha import LayoutDesconhecido

BASE = [("Base", "ORSE"), ("Mês", "2026-10"), ("UF", "SE"), ("Regime", "SD")]
INSUMOS = [("I0001", "CIMENTO PORTLAND CP II-32", "KG", "Material", "0.80"),
           ("I0002", "AREIA MEDIA", "M3", "Material", "110.00"),
           ("I0010", "PEDREIRO", "H", "Mão de obra", "25.00"),
           ("I0011", "SERVENTE", "H", "Mão de obra", "18.00"),
           ("I0020", "BETONEIRA 400 L", "H", "Equipamento", "3.10")]
COMPOSICOES = [("C0100", "ARGAMASSA TRACO 1:4", "M3", "Argamassas", ""),
               ("C0200", "REBOCO EM ARGAMASSA 1:4, E=2 CM", "M2", "Revestimentos", "")]
ITENS = [("C0100", "Insumo", "I0001", "360"), ("C0100", "Insumo", "I0002", "1.1"), ("C0100", "Insumo", "I0011", "8"),
         ("C0100", "Insumo", "I0020", "0.5"),
         ("C0200", "Composição", "C0100", "0.024"), ("C0200", "Insumo", "I0010", "0.6"), ("C0200", "Insumo", "I0011", "0.3")]


def _planilha(base=BASE, insumos=INSUMOS, composicoes=COMPOSICOES, itens=ITENS, cabecalhos=None) -> bytes:
    cab = cabecalhos or planilha.CABECALHOS
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Base"
    for linha in base:
        ws.append(list(linha))
    for nome, linhas in (("Insumos", insumos), ("Composições", composicoes), ("Itens", itens)):
        ws = wb.create_sheet(nome)
        ws.append(list(cab[nome]))
        for l in linhas:
            ws.append(list(l))
    saida = io.BytesIO()
    wb.save(saida)
    return saida.getvalue()


def test_le_a_planilha_e_calcula_o_custo_das_composicoes():
    p = planilha.ler(_planilha())
    assert (p.base, p.mes, p.uf, p.regime) == ("ORSE", "2026-10", "SE", "SD")
    assert p.insumos[1] == ("MATERIAL", "CIMENTO PORTLAND CP II-32", "KG")
    assert p.insumos[10][0] == "MAO DE OBRA"
    # argamassa: 360×0,80 + 1,1×110 + 8×18 + 0,5×3,10 = 288 + 121 + 144 + 1,55
    assert p.custos[100] == D("554.55")
    # reboco: 0,024×554,55 (13,30 truncado) + 0,6×25 + 0,3×18
    assert p.custos[200] == D("13.30") + D("15.00") + D("5.40")


@pytest.mark.parametrize("mexer, trecho", [
    (dict(base=[("Base", "ORSE"), ("Mês", "2026-10"), ("UF", "SE")]), "Regime"),
    (dict(base=[("Base", "SINAPI"), ("Mês", "2026-10"), ("UF", "SE"), ("Regime", "SD")]), "SINAPI"),
    (dict(cabecalhos=planilha.CABECALHOS | {"Insumos": ("Cod", "Descrição", "Unidade", "Classe", "Preço")}), "Insumos"),
    (dict(insumos=INSUMOS + [("I0099", "TINTA", "L", "Tinta", "10")]), "Classe"),
    (dict(itens=ITENS + [("C0200", "Insumo", "I0999", "1")]), "I0999"),
    (dict(itens=ITENS + [("C0100", "Composição", "C0200", "1")]), "dela mesma"),
    (dict(insumos=INSUMOS + [("X-0001", "DUPLICADO", "UN", "Material", "1")]), "repetido"),
    (dict(itens=ITENS + [("C0200", "Insumo", "I0001", "-1")]), "coeficiente"),
])
def test_layout_ou_dado_errado_da_erro_claro(mexer, trecho):
    with pytest.raises(LayoutDesconhecido) as e:
        planilha.ler(_planilha(**mexer))
    assert trecho in str(e.value)


def test_custo_publicado_diferente_do_calculado_e_recusado():
    comps = [("C0100", "ARGAMASSA TRACO 1:4", "M3", "Argamassas", "600.00"), COMPOSICOES[1]]
    with pytest.raises(LayoutDesconhecido) as e:
        planilha.ler(_planilha(composicoes=comps))
    assert "C0100" in str(e.value) and "554,55" in str(e.value)


def test_modelo_para_baixar_e_lido_sem_erro():
    p = planilha.ler(planilha.modelo())
    assert p.base == "ORSE" and p.composicoes


def test_importar_pela_api_e_usar_numa_obra(cliente):
    r = ok(cliente.post("/api/bases/importar-planilha",
                        files={"arquivo": ("orse.xlsx", _planilha(), "application/octet-stream")}))
    assert (r["base"], r["mes"], r["ufs"]) == ("ORSE", "2026-10", ["SE"])
    refs = ok(cliente.get("/api/bases/referencias"))
    assert any(x["base"] == "ORSE" and x["uf"] == "SE" for x in refs)
    # mesma planilha de novo: recusada, nada duplicado
    assert cliente.post("/api/bases/importar-planilha",
                        files={"arquivo": ("orse.xlsx", _planilha(), "application/octet-stream")}).status_code == 409
    obra = ok(cliente.post("/api/obras", json={"nome": "Reforma", "municipio": "Aracaju", "uf": "SE", "tipologia": "reforma",
                                               "modo": "privado", "base": "ORSE", "mes": "2026-10", "regime": "SD"}))
    orc = obra["orcamentos"][0]["id"]
    etapa = ok(cliente.post(f"/api/orcamentos/{orc}/nos", json={"tipo": "grupo", "descricao": "Revestimentos"}))["novo_id"]
    o = ok(cliente.post(f"/api/orcamentos/{orc}/nos", json={"tipo": "item", "pai_id": etapa, "quantidade": "10",
                                                             "origem": {"tipo": "COMPOSICAO", "codigo": 200}}))
    item = next(l for l in o["orcamento"]["linhas"] if l["tipo"] == "item") if "orcamento" in o else \
        next(l for l in ok(cliente.get(f"/api/orcamentos/{orc}"))["linhas"] if l["tipo"] == "item")
    assert D(item["custo_unitario"]) == D("33.70")
    assert D(item["custo_mao_obra"]) > 0


def test_modelo_pela_api(cliente):
    r = cliente.get("/api/bases/modelo-planilha")
    assert r.status_code == 200 and r.content[:2] == b"PK"
