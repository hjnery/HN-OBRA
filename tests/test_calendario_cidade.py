"""Calendário pela cidade da obra: feriados estaduais e municipais e período chuvoso da região."""
from datetime import date

from conftest import ok
from hnobra.nucleo.calendario import feriados, periodo_chuvoso


def _dias(ano, uf, municipio):
    return {d: (nome, ambito) for d, nome, ambito in feriados(ano, uf, municipio)}


def test_feriados_de_outras_capitais():
    sp = _dias(2027, "SP", "São Paulo")
    assert sp[date(2027, 1, 25)][1] == "municipal" and sp[date(2027, 7, 9)][1] == "estadual"
    assert _dias(2027, "RS", "Porto Alegre")[date(2027, 9, 20)][1] == "estadual"
    assert _dias(2027, "BA", "Salvador")[date(2027, 7, 2)][1] == "estadual"
    # sem acento e com caixa diferente dá o mesmo resultado
    assert date(2027, 1, 25) in _dias(2027, "sp", " sao paulo ")


def test_cidade_sem_feriado_cadastrado_fica_com_nacionais_e_estaduais():
    dias = _dias(2027, "SP", "Campinas")
    assert date(2027, 7, 9) in dias and date(2027, 1, 25) not in dias
    assert all(ambito != "municipal" for _, ambito in dias.values())


def test_periodo_chuvoso_pela_regiao():
    assert periodo_chuvoso("PI", "Teresina")[0] == (1, 2, 3, 4, 5)
    assert periodo_chuvoso("SP", "São Paulo")[0] == (1, 2, 3, 11, 12)
    assert periodo_chuvoso("PE", "Recife")[0] == (4, 5, 6, 7)
    assert periodo_chuvoso("BA", "Salvador")[0] == (4, 5, 6, 7)
    assert periodo_chuvoso("BA", "Barreiras")[0] == (1, 2, 3, 11, 12)
    assert periodo_chuvoso("RR", "Boa Vista")[0] == (5, 6, 7, 8)
    meses, texto = periodo_chuvoso("RS", "Porto Alegre")
    assert meses == () and "ano todo" in texto


def _obra(cliente, uf, municipio):
    return ok(cliente.post("/api/obras", json={"nome": "Obra", "municipio": municipio, "uf": uf, "tipologia": "residencial",
                                               "modo": "privado", "base": "SINAPI", "mes": "2026-11", "regime": "SD"}))


def test_calendario_da_obra_nova_segue_a_cidade(cliente):
    # a amostra só tem PI; a regra da chuva vem da UF/cidade da obra, então basta trocar a cidade dentro do PI
    obra = _obra(cliente, "PI", "Parnaíba")
    plano = ok(cliente.put(f"/api/obras/{obra["id"]}/planejamento/calendario", json={"inicio": "2027-01-04"}))
    assert plano["calendario"]["chuva_meses"] == [1, 2, 3, 4, 5]
    assert "Aniversário de Teresina" not in {f["nome"] for f in plano["calendario"]["feriados"]}


def test_consulta_do_calendario_da_cidade(cliente):
    r = ok(cliente.get("/api/calendario/cidade", params={"uf": "PI", "municipio": "teresina"}))
    assert r["chuva_meses"] == [1, 2, 3, 4, 5] and "jan" in r["chuva_texto"].lower()
    assert any(f["nome"] == "Aniversário de Teresina" for f in r["feriados"])
    assert "Teresina" in r["cidades"]


def test_calendario_sugere_a_chuva_da_cidade_quando_difere(cliente):
    obra = _obra(cliente, "PI", "Teresina")
    ok(cliente.put(f"/api/obras/{obra["id"]}/planejamento/calendario", json={"inicio": "2027-01-04", "chuva_meses": [3]}))
    plano = ok(cliente.get(f"/api/obras/{obra['id']}/planejamento"))
    assert plano["calendario"]["chuva_sugerida"]["meses"] == [1, 2, 3, 4, 5]
