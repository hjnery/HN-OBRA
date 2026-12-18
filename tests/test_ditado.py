"""Botão de ditado: abre o ditado do Windows (Windows + H) pela API local."""

import pytest

from hnobra import ditado


def test_abre_o_ditado_do_windows_com_o_atalho():
    apertado = []
    assert ditado.abrir(lambda: apertado.append("win+h"), plataforma="win32", espera=0) == {"aberto": True}
    assert apertado == ["win+h"]


def test_fora_do_windows_explica_que_nao_ha_ditado():
    with pytest.raises(ditado.SemDitado, match="Windows"):
        ditado.abrir(lambda: None, plataforma="linux", espera=0)


def test_rota_do_ditado_fora_do_windows_responde_409(cliente, monkeypatch):
    monkeypatch.setattr(ditado.sys, "platform", "linux")  # no Windows a rota apertaria Windows + H de verdade
    r = cliente.post("/api/ditado")
    assert r.status_code == 409 and "Windows" in r.json()["detail"]
