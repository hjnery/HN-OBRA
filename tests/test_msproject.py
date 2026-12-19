"""MS Project: exportar o cronograma em XML (MSPDI) e importar de volta, sem importação parcial."""
import xml.etree.ElementTree as ET

import pytest

from conftest import ok
from test_fase5 import criar_meta, folhas, gerar

NS = {"p": "http://schemas.microsoft.com/project"}


@pytest.fixture
def planejada(casa):
    cliente, obra, _ = casa
    criar_meta(cliente, obra)
    p = ok(gerar(cliente, obra, sequencia="construtiva"))
    return cliente, obra, p


def _xml(cliente, obra):
    r = cliente.get(f"/api/obras/{obra['id']}/msproject")
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"] and ".xml" in r.headers["content-disposition"]
    return r.content


def test_exporta_tarefas_hierarquia_e_ligacoes(planejada):
    cliente, obra, p = planejada
    raiz = ET.fromstring(_xml(cliente, obra))
    assert raiz.tag == "{http://schemas.microsoft.com/project}Project"
    tarefas = raiz.findall("p:Tasks/p:Task", NS)
    nomes = [t.findtext("p:Name", namespaces=NS) for t in tarefas]
    for t in p["tarefas"]:
        assert t["nome"] in nomes
    resumos = [t for t in tarefas if t.findtext("p:Summary", namespaces=NS) == "1"]
    assert resumos, "etapas viram tarefas-resumo"
    links = raiz.findall("p:Tasks/p:Task/p:PredecessorLink", NS)
    assert len(links) == len(p["dependencias"])
    assert {l.findtext("p:Type", namespaces=NS) for l in links} <= {"0", "1", "2", "3"}
    uma = next(t for t in tarefas if t.findtext("p:Name", namespaces=NS) == folhas(p)[0]["nome"])
    assert uma.findtext("p:Start", namespaces=NS).startswith(folhas(p)[0]["inicio"])


def test_ida_e_volta_mantem_duracoes_e_ligacoes(planejada, cliente):
    cliente_, obra, p = planejada
    conteudo = _xml(cliente_, obra)
    # outra obra, sem cronograma, recebe o arquivo
    nova = ok(cliente_.post("/api/obras", json={"nome": "Cópia", "cliente": "X", "municipio": "Teresina", "uf": "PI",
                                                "tipologia": "residencial", "modo": "privado", "area": "60",
                                                "base": "SINAPI", "mes": "2026-11", "regime": "SD"}))
    q = ok(cliente_.post(f"/api/obras/{nova['id']}/msproject", files={"arquivo": ("cronograma.xml", conteudo)}))
    assert [(t["nome"], t["tipo"], t["duracao"]) for t in q["tarefas"]] == [(t["nome"], t["tipo"], t["duracao"]) for t in p["tarefas"]]
    tipos = sorted((d["tipo"], d["defasagem"]) for d in q["dependencias"])
    assert tipos == sorted((d["tipo"], d["defasagem"]) for d in p["dependencias"])
    assert q["prazo"]["inicio"] == p["prazo"]["inicio"]


def test_importa_ligando_os_itens_do_orcamento_pelo_nome(planejada):
    cliente, obra, p = planejada
    conteudo = _xml(cliente, obra)
    r = cliente.post(f"/api/obras/{obra['id']}/msproject", files={"arquivo": ("c.xml", conteudo)})
    assert r.status_code == 422 and "já tem cronograma" in r.json()["detail"]
    q = ok(cliente.post(f"/api/obras/{obra['id']}/msproject", data={"substituir": "true"},
                        files={"arquivo": ("c.xml", conteudo)}))
    assert q["nao_programado"]["itens"] == 0, "itens casados pelo nome voltam às tarefas"
    assert q["totais"]["venda"] == p["totais"]["venda"]


def test_arquivo_estranho_e_recusado_sem_gravar(planejada):
    cliente, obra, p = planejada
    for ruim in (b"isto nao e xml", b"<Outra/>",
                 b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><Project xmlns="http://schemas.microsoft.com/project"/>',
                 b'<Project xmlns="http://schemas.microsoft.com/project"><Tasks/></Project>'):
        r = cliente.post(f"/api/obras/{obra['id']}/msproject", data={"substituir": "true"},
                         files={"arquivo": ("c.xml", ruim)})
        assert r.status_code == 422, ruim
    depois = ok(cliente.get(f"/api/obras/{obra['id']}/planejamento"))
    assert [t["id"] for t in depois["tarefas"]] == [t["id"] for t in p["tarefas"]]
