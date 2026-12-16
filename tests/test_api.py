from fastapi.testclient import TestClient

from hnobra.api.app import criar_app


def test_saude(tmp_path):
    cliente = TestClient(criar_app(pasta_dados=tmp_path))
    resposta = cliente.get("/api/saude")
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["programa"] == "HN OBRA"
    assert corpo["bancos"] == {"bases": True, "obras": True}


def test_raiz_sem_interface_construida_explica(tmp_path):
    cliente = TestClient(criar_app(pasta_dados=tmp_path, pasta_interface=tmp_path / "nao-existe"))
    resposta = cliente.get("/")
    assert resposta.status_code == 200
    assert "npm --prefix interface run build" in resposta.text


def test_importa_busca_e_abre_composicao_pela_api(tmp_path):
    from pathlib import Path

    amostra = Path(__file__).parent / "amostras" / "sinapi_2026_11_amostra.zip"
    cliente = TestClient(criar_app(pasta_dados=tmp_path, pasta_interface=tmp_path / "x"))
    with open(amostra, "rb") as f:
        r = cliente.post("/api/bases/importar", files={"arquivo": ("SINAPI-2026-11-formato-xlsx.zip", f)},
                         data={"ufs": "PI"})
    assert r.status_code == 200, r.text
    assert all(c["divergentes"] == 0 for c in r.json()["conferencias"])

    refs = cliente.get("/api/bases/referencias").json()
    assert {x["regime"] for x in refs} == {"SD", "CD", "SE"}

    achados = cliente.get("/api/bases/busca", params={"q": "podotatil alerta"}).json()
    assert achados[0]["codigo"] == 104658

    itens = cliente.get("/api/bases/composicao/104658", params={"uf": "PI", "regime": "SD", "mes": "2026-11"}).json()
    assert len(itens) > 0

    r = cliente.post("/api/bases/importar-uf", json={"mes": "2026-11", "uf": "CE"})
    assert r.status_code == 200, r.text

    r = cliente.post("/api/bases/importar-uf", json={"mes": "2026-11", "uf": "CE"})
    assert r.status_code == 409


def test_dicas_da_tela_mais_gerais_e_do_assistente(tmp_path):
    import json

    (tmp_path / "dicas.json").write_text(json.dumps({"dicas": [{"tela": "bases", "titulo": "Nova", "texto": "x"}]}),
                                        encoding="utf-8")
    cliente = TestClient(criar_app(pasta_dados=tmp_path, pasta_interface=tmp_path / "x"))
    dicas = cliente.get("/api/dicas", params={"tela": "bases"}).json()
    telas = {d["tela"] for d in dicas}
    assert telas == {"bases", "geral"}
    assert any(d["titulo"] == "Nova" for d in dicas)
