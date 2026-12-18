from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from hnobra.api.app import criar_app

AMOSTRA = Path(__file__).parent / "amostras" / "sinapi_2026_11_amostra.zip"

BDI_REFERENCIA = {"adm_central": "4.00", "seguro_garantia": "0.80", "risco": "1.27", "despesas_financeiras": "1.23",
                  "lucro": "7.40", "pis": "0.65", "cofins": "3.00", "iss": "2.00", "cprb": "0"}

# (etapa, [(código SINAPI, quantidade)]) — a casa térrea de tests/test_orcamento.py
CASA_TERREA = [("Estrutura", [(94971, "4.35")]),
               ("Alvenaria e revestimento", [(103328, "142.60"), (87878, "285.20")]),
               ("Calçada e acessibilidade", [(104658, "3.75"), (105002, "1")])]


@pytest.fixture
def cliente(tmp_path):
    """API com o SINAPI-PI 11/2026 (amostra) já importado."""
    c = TestClient(criar_app(pasta_dados=tmp_path, pasta_interface=tmp_path / "x"))
    with open(AMOSTRA, "rb") as f:
        r = c.post("/api/bases/importar", files={"arquivo": ("SINAPI-2026-11-formato-xlsx.zip", f)}, data={"ufs": "PI"})
    assert r.status_code == 200, r.text
    return c


def ok(resposta):
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


@pytest.fixture
def casa(cliente):
    """Obra da casa térrea com o orçamento de venda montado. Devolve (cliente, obra, id do orçamento)."""
    obra = ok(cliente.post("/api/obras", json={
        "nome": "Casa térrea de teste", "cliente": "HN Engenharia", "municipio": "Teresina", "uf": "PI",
        "tipologia": "residencial", "modo": "privado", "area": "60", "base": "SINAPI", "mes": "2026-11",
        "regime": "SD"}))
    orc = obra["orcamentos"][0]["id"]
    ok(cliente.put(f"/api/orcamentos/{orc}/bdi", json={"geral": BDI_REFERENCIA}))
    for etapa, itens in CASA_TERREA:
        r = ok(cliente.post(f"/api/orcamentos/{orc}/nos", json={"tipo": "grupo", "descricao": etapa}))
        for codigo, qtd in itens:
            ok(cliente.post(f"/api/orcamentos/{orc}/nos", json={
                "tipo": "item", "pai_id": r["novo_id"], "quantidade": qtd,
                "origem": {"tipo": "COMPOSICAO", "codigo": codigo}}))
    return cliente, obra, orc
