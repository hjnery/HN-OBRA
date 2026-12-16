from datetime import date
from urllib.error import URLError

from hnobra.importadores.download import proximo_mes, url_do_mes, verificar_novos_meses


def test_proximo_mes_vira_o_ano():
    assert proximo_mes("2026-11") == "2026-12"
    assert proximo_mes("2026-12") == "2027-01"


def test_url_do_mes():
    assert url_do_mes("2026-11").endswith("SINAPI-2026-11-formato-xlsx.zip")


def test_verifica_meses_pendentes_sem_importar():
    publicados = {url_do_mes("2026-12")}
    r = verificar_novos_meses("2026-11", hoje=date(2027, 1, 5), existe=lambda u: u in publicados)
    assert [(v.mes, v.situacao) for v in r] == [("2026-12", "disponivel"), ("2027-01", "nao_publicado")]


def test_nada_pendente_quando_em_dia():
    assert verificar_novos_meses("2026-12", hoje=date(2026, 12, 20), existe=lambda u: True) == []


def test_erro_de_rede_vira_situacao_erro():
    def falha(url):
        raise URLError("sem internet")

    r = verificar_novos_meses("2026-11", hoje=date(2026, 12, 1), existe=falha)
    assert r[0].situacao == "erro" and "sem internet" in r[0].detalhe
