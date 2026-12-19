"""Fotos da obra: guardadas com data e legenda, reduzidas, e levadas ao relatório de andamento do cliente."""
import io

from PIL import Image

from conftest import ok
from test_acompanhamento import obra_em_andamento  # noqa: F401  (fixture)


def _jpeg(largura=3000, altura=2000):
    b = io.BytesIO()
    Image.new("RGB", (largura, altura), (120, 140, 160)).save(b, "JPEG")
    return b.getvalue()


def test_foto_guardada_reduzida_com_data_e_legenda(obra_em_andamento):
    cliente, obra, p = obra_em_andamento
    f = ok(cliente.post(f"/api/obras/{obra['id']}/fotos", files={"arquivo": ("IMG_001.jpg", _jpeg(), "image/jpeg")},
                        data={"data": "2026-12-10", "legenda": "Fundação concretada"}))
    assert f["data"] == "2026-12-10" and f["legenda"] == "Fundação concretada"
    img = Image.open(io.BytesIO(cliente.get(f"/api/fotos/{f['id']}").content))
    assert max(img.size) <= 1600
    lista = ok(cliente.get(f"/api/obras/{obra['id']}/fotos"))
    assert [x["id"] for x in lista] == [f["id"]]
    f = ok(cliente.patch(f"/api/fotos/{f['id']}", json={"legenda": "Sapatas concretadas"}))
    assert f["legenda"] == "Sapatas concretadas"
    # as fotos não se misturam com os projetos nem com os outros arquivos
    assert ok(cliente.get(f"/api/obras/{obra['id']}/anexos")) == [] and ok(cliente.get(f"/api/obras/{obra['id']}/arquivos")) == []


def test_arquivo_que_nao_e_imagem_e_recusado(obra_em_andamento):
    cliente, obra, _ = obra_em_andamento
    r = cliente.post(f"/api/obras/{obra['id']}/fotos", files={"arquivo": ("x.jpg", b"nao sou foto", "image/jpeg")})
    assert r.status_code == 422
    assert ok(cliente.get(f"/api/obras/{obra['id']}/fotos")) == []


def test_relatorio_de_andamento_leva_as_fotos_do_periodo(obra_em_andamento):
    cliente, obra, _ = obra_em_andamento
    sem = cliente.get(f"/api/obras/{obra['id']}/pdf/andamento", params={"corte": "2026-12-20"}).content
    for dia in ("2026-12-10", "2026-12-15"):
        ok(cliente.post(f"/api/obras/{obra['id']}/fotos", files={"arquivo": ("f.jpg", _jpeg(800, 600), "image/jpeg")},
                        data={"data": dia, "legenda": f"Obra em {dia}"}))
    ok(cliente.post(f"/api/obras/{obra['id']}/fotos", files={"arquivo": ("velha.jpg", _jpeg(800, 600), "image/jpeg")},
                    data={"data": "2026-06-01", "legenda": "Antes da obra"}))
    com = cliente.get(f"/api/obras/{obra['id']}/pdf/andamento", params={"corte": "2026-12-20"}).content
    assert com.startswith(b"%PDF") and len(com) > len(sem)
    assert com.count(b"/Subtype /Image") == sem.count(b"/Subtype /Image") + 2  # só as do mês até o corte
