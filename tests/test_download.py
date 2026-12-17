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


def test_url_do_sicro_segue_regiao_estado_e_trimestre():
    from hnobra.importadores.download import url_sicro

    assert url_sicro("PI", "2026-07").endswith("/relatorios-sicro/nordeste/piaui/2026/julho/pi-07-2026.7z")
    assert url_sicro("MS", "2026-01").endswith("/centro-oeste/mato-grosso-do-sul/2026/janeiro/ms-01-2026.7z")


def test_sicro_verifica_os_trimestres_pendentes():
    from hnobra.importadores.download import url_sicro, verificar_sicro

    publicados = {url_sicro("PI", "2026-07")}
    r = verificar_sicro("PI", "2026-04", hoje=date(2026, 12, 17), existe=lambda u: u in publicados)
    assert [(v.base, v.uf, v.mes, v.situacao) for v in r] == [("SICRO", "PI", "2026-07", "disponivel"),
                                                              ("SICRO", "PI", "2026-10", "nao_publicado")]
    # sem nada importado: procura do trimestre atual para trás, até achar o último publicado (publica com atraso)
    r = verificar_sicro("PI", None, hoje=date(2026, 12, 17), existe=lambda u: u in publicados)
    assert [(v.mes, v.situacao) for v in r] == [("2026-07", "disponivel")]
    assert verificar_sicro("PI", "2026-10", hoje=date(2026, 12, 17), existe=lambda u: True) == []
