"""Contexto da obra (questionário, descrição, perguntas) e projetos anexados."""

import io

import pypdfium2 as pdfium

from tests.conftest import ok


def _pdf(paginas: int = 2) -> bytes:
    doc = pdfium.PdfDocument.new()
    for _ in range(paginas):
        doc.new_page(595, 842)
    saida = io.BytesIO()
    doc.save(saida)
    return saida.getvalue()


def test_contexto_comeca_vazio_e_guarda_o_questionario(casa):
    cliente, obra, _ = casa
    c = ok(cliente.get(f"/api/obras/{obra['id']}/contexto"))
    assert c["servico"] == "" and c["perguntas"] == [] and c["descricao"] == ""
    c = ok(cliente.put(f"/api/obras/{obra['id']}/contexto", json={
        "servico": "reforma_e_ampliacao", "fornecimento": "so_mao_de_obra", "padrao": "normal", "contratante": "privado",
        "prazo_desejado": "4 meses", "descricao": "Baias para canil e salas administrativas."}))
    assert c["fornecimento"] == "so_mao_de_obra" and c["descricao"].startswith("Baias")
    # só o que vier muda
    c = ok(cliente.put(f"/api/obras/{obra['id']}/contexto", json={"padrao": "alto"}))
    assert (c["padrao"], c["servico"]) == ("alto", "reforma_e_ampliacao")


def test_contexto_recusa_opcao_e_campo_desconhecidos(casa):
    cliente, obra, _ = casa
    assert cliente.put(f"/api/obras/{obra['id']}/contexto", json={"padrao": "luxo"}).status_code == 422
    assert cliente.put(f"/api/obras/{obra['id']}/contexto", json={"cor": "azul"}).status_code == 422


def test_respostas_das_perguntas(casa):
    cliente, obra, _ = casa
    perguntas = [{"id": "p1", "pergunta": "Qual o prazo?", "motivo": "define equipes", "resposta": ""}]
    ok(cliente.put(f"/api/obras/{obra['id']}/contexto", json={"perguntas": perguntas}))
    c = ok(cliente.put(f"/api/obras/{obra['id']}/contexto", json={"respostas": {"p1": "120 dias"}}))
    assert c["perguntas"][0]["resposta"] == "120 dias"
    assert cliente.put(f"/api/obras/{obra['id']}/contexto", json={"respostas": {"p9": "x"}}).status_code == 422


def test_anexar_listar_baixar_e_excluir_projeto(casa):
    cliente, obra, _ = casa
    pdf = _pdf(3)
    a = ok(cliente.post(f"/api/obras/{obra['id']}/anexos", files={"arquivo": ("Arquitetura.pdf", pdf, "application/pdf")}))
    assert (a["nome"], a["paginas"], a["tamanho"]) == ("Arquitetura.pdf", 3, len(pdf))
    assert [x["id"] for x in ok(cliente.get(f"/api/obras/{obra['id']}/anexos"))] == [a["id"]]
    r = cliente.get(f"/api/anexos/{a['id']}/arquivo")
    assert r.status_code == 200 and r.content == pdf
    assert cliente.delete(f"/api/anexos/{a['id']}").status_code == 200
    assert ok(cliente.get(f"/api/obras/{obra['id']}/anexos")) == []


def test_anexo_que_nao_e_pdf_e_recusado(casa):
    cliente, obra, _ = casa
    r = cliente.post(f"/api/obras/{obra['id']}/anexos", files={"arquivo": ("planta.dwg", b"AC1027 xxx", "application/acad")})
    assert r.status_code == 422 and "PDF" in r.text
