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
