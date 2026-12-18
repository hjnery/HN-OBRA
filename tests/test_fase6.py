"""Fase 6 pela API: plano de suprimentos, avisos, backup, resumo semanal e pacote de troca.

Casa térrea (tests/test_fase5.py): alvenaria 103328, 142,60 m², de 04/08 a 11/09/2026 (30 dias de trabalho; sábado
rende meio dia; 07/09 feriado).

Bloco cerâmico (insumo 7271), coeficiente 27,0638 un/m² direto na composição:
  total 27,0638 × 142,60 = 3.859,2979 un · por dia cheio 3.859,2979 ÷ 30 = 128,643
  curva A (maior valor de material): prazo 5 + margem 2 + 5 de cotação = 12 dias antes; lote de 1.000 (milheiro)
  1º pedido: janela de 14 dias a partir de 04/08 (até 17/08) = 11 dias de trabalho → 1.415,07 → 2.000 un,
             na obra 04/08, pedir em 23/07
  os 2.000 duram 15,55 dias de trabalho: acabam em 24/08 (16,5º dia) → 2º pedido na obra 24/08, pedir em 12/08;
             janela até 06/09 = 11 dias → 1.415,07 − 6,03 de sobra = 1.409,04 → 2.000 un; cobre o resto (saldo 0)
Depois de registrar o 1º pedido (2.000): pedido 2.000, saldo 1.859,2979, falta 48,18%.

Pedra britada nº 1 (curva B, um pedido por etapa; lote de 1 m³): 2,9689 m³ → 3 m³ de uma vez, na obra em 03/08
(início da etapa Estrutura), pedir 1 + 2 = 3 dias antes: 31/07. A sobra do lote cobre a etapa da calçada.

Contratação: esquadria para a tarefa da rampa (18/09/2026), 10 dias de antecedência e 40 de fabricação → 30/07/2026.
"""

import io
import json
from datetime import date, timedelta
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from conftest import ok
from hnobra.dados import bases, obras, suprimentos
from hnobra.dados.banco import abrir
from test_fase3 import criar_meta
from test_fase4 import rua  # noqa: F401
from test_fase5 import gerar, tarefa

HOJE = date(2026, 7, 20)


@pytest.fixture
def obra_planejada(casa):
    cliente, obra, orc = casa
    criar_meta(cliente, obra)
    plano = ok(gerar(cliente, obra))
    return cliente, obra, orc, plano


def sup(cliente, obra):
    return ok(cliente.get(f"/api/obras/{obra['id']}/suprimentos"))


def insumo(plano, codigo):
    return next(i for i in plano["insumos"] if i["codigo"] == str(codigo))


def no_dia(tmp_path, obra, hoje=HOJE):
    """O plano como seria lido em `hoje` (a API usa a data do computador)."""
    con, con_bases = abrir(tmp_path, "obras"), abrir(tmp_path, "bases")
    try:
        obras.criar_esquema(con)
        bases.criar_esquema(con_bases)
        return suprimentos.plano(con, con_bases, obra["id"], hoje)
    finally:
        con.close()
        con_bases.close()


# ---------------------------------------------------------------- plano de suprimentos

def test_sem_meta_e_sem_cronograma_o_plano_explica_o_que_falta(casa):
    cliente, obra, _ = casa
    p = sup(cliente, obra)
    assert p["insumos"] == [] and p["avisos"][0]["tipo"] == "sem_meta"
    criar_meta(cliente, obra)
    p = sup(cliente, obra)
    assert p["avisos"][0]["tipo"] == "sem_cronograma"
    bloco = insumo(p, 7271)
    assert bloco["total"] == "3859.2979" and bloco["proximos"] == [] and bloco["sem_data"] == "3859.2979"


def test_total_do_insumo_e_coeficiente_vezes_quantidade(obra_planejada):
    cliente, obra, _, _ = obra_planejada
    itens = ok(cliente.get("/api/bases/composicao/103328", params={"uf": "PI", "regime": "SD", "mes": "2026-11"}))
    coef = next(Decimal(i["coeficiente"]) for i in itens if i["tipo"] == "INSUMO" and i["codigo"] == 7271)
    bloco = insumo(sup(cliente, obra), 7271)
    assert Decimal(bloco["total"]) == (coef * Decimal("142.60")).quantize(Decimal("0.0001"))
    assert bloco["familia"] == "blocos" and bloco["faixa"] == "A" and bloco["unidade"] == "UN"
    assert bloco["sem_data"] == "0"


def test_pedidos_do_bloco_pela_janela_e_pelo_milheiro(obra_planejada, tmp_path):
    _, obra, _, _ = obra_planejada
    bloco = insumo(no_dia(tmp_path, obra), 7271)
    assert bloco["parametros"] == {"prazo": 5, "margem": 7, "janela": 14, "lote": "1000", "proprios": [], "familia_propria": False}
    assert [(q["pedir_em"], q["na_obra"], q["quantidade"], q["saldo"]) for q in bloco["proximos"]] == [
        ("2026-07-23", "2026-08-04", "2000", "1859.2979"), ("2026-08-12", "2026-08-24", "2000", "0")]
    assert [q["prazo"] for q in bloco["proximos"]] == ["7dias", "adiante"]     # hoje = 20/07/2026
    assert bloco["proximos"][0]["percentual"] == "51.82"                       # 2.000 ÷ 3.859,2979
    # consumo por semana soma o total previsto
    assert sum(Decimal(s["quantidade"]) for s in bloco["semanas"]).quantize(Decimal("0.01")) == Decimal("3859.30")


def test_registrar_pedido_abate_do_saldo_e_some_da_lista_do_que_falta(obra_planejada, tmp_path):
    cliente, obra, _, _ = obra_planejada
    pedido = {"base": "SINAPI", "insumo": "7271", "descricao": "Bloco cerâmico", "unidade": "UN", "data": "2026-07-23",
              "quantidade": "2000", "fornecedor": "Cerâmica Teste"}
    p = ok(cliente.post(f"/api/obras/{obra['id']}/suprimentos/pedidos", json=pedido))
    bloco = insumo(p, 7271)
    assert (bloco["pedido"], bloco["saldo"], bloco["pct_pedido"], bloco["pct_falta"]) == ("2000", "1859.2979", "51.82", "48.18")
    assert [(q["na_obra"], q["quantidade"], q["saldo"]) for q in bloco["proximos"]] == [("2026-08-24", "2000", "0")]
    assert bloco["feitos"][0]["fornecedor"] == "Cerâmica Teste"
    assert p["resumo"]["valor_pedido"] != "0.00"
    # segundo pedido: nada mais a pedir; o saldo não fica negativo
    p = ok(cliente.post(f"/api/obras/{obra['id']}/suprimentos/pedidos", json=pedido | {"data": "2026-08-12"}))
    bloco = insumo(p, 7271)
    assert (bloco["pedido"], bloco["saldo"], bloco["pct_falta"], bloco["proximos"]) == ("4000", "0", "0.00", [])
    # excluir devolve o saldo
    p = ok(cliente.delete(f"/api/pedidos/{bloco['feitos'][1]['id']}"))
    assert insumo(p, 7271)["saldo"] == "1859.2979"
    for errado, trecho in (({"quantidade": "0"}, "quantidade"), ({"data": "23/07/2026"}, "AAAA-MM-DD"), ({"insumo": ""}, "insumo")):
        r = cliente.post(f"/api/obras/{obra['id']}/suprimentos/pedidos", json=pedido | errado)
        assert r.status_code == 422 and trecho in r.json()["detail"]


def test_curva_b_um_pedido_por_etapa(obra_planejada, tmp_path):
    _, obra, _, _ = obra_planejada
    brita = insumo(no_dia(tmp_path, obra), 4721)
    assert brita["faixa"] == "B" and brita["total"] == "2.9689" and brita["familia"] == "areia_brita"
    assert [(q["pedir_em"], q["na_obra"], q["quantidade"]) for q in brita["proximos"]] == [("2026-07-31", "2026-08-03", "3")]


def test_ajuste_do_insumo_na_obra_e_parametros_da_familia(obra_planejada):
    cliente, obra, _, _ = obra_planejada
    url = f"/api/obras/{obra['id']}/suprimentos/insumo"
    p = ok(cliente.put(url, json={"base": "SINAPI", "insumo": "7271", "lote": "500", "prazo": "8"}))
    bloco = insumo(p, 7271)
    assert bloco["parametros"]["lote"] == "500" and bloco["parametros"]["prazo"] == 8
    assert bloco["parametros"]["proprios"] == ["lote", "prazo"]
    assert bloco["proximos"][0]["quantidade"] == "1500" and bloco["proximos"][0]["pedir_em"] == "2026-07-20"   # 04/08 − 8 − 7
    # limpar os campos volta a valer a família
    p = ok(cliente.put(url, json={"base": "SINAPI", "insumo": "7271"}))
    assert insumo(p, 7271)["parametros"]["lote"] == "1000"
    # trocar a família do insumo
    p = ok(cliente.put(url, json={"base": "SINAPI", "insumo": "1106", "familia": "cimento"}))
    assert insumo(p, 1106)["familia"] == "cimento" and insumo(p, 1106)["parametros"]["familia_propria"] is True

    familias = ok(cliente.get("/api/suprimentos/familias"))
    blocos = next(f for f in familias if f["familia"] == "blocos")
    assert (blocos["prazo"], blocos["lotes"], blocos["origem"]) == (5, {"UN": "1000", "MIL": "1"}, "padrao")
    familias = ok(cliente.put("/api/suprimentos/familias/blocos", json={"prazo": 7, "lotes": {"un": "500"}, "perda": "5"}))
    blocos = next(f for f in familias if f["familia"] == "blocos")
    assert (blocos["prazo"], blocos["lotes"], blocos["perda"], blocos["origem"]) == (7, {"UN": "500"}, "5", "editado")
    bloco = insumo(sup(cliente, obra), 7271)
    assert bloco["total"] == "4052.2628"                         # 3.859,2979 × 1,05 de perda
    assert bloco["parametros"]["prazo"] == 7 and bloco["parametros"]["lote"] == "500"
    familias = ok(cliente.put("/api/suprimentos/familias/blocos", json={"padrao": True}))
    assert next(f for f in familias if f["familia"] == "blocos")["origem"] == "padrao"
    assert cliente.put("/api/suprimentos/familias/castelo", json={}).status_code == 422
    assert cliente.put("/api/suprimentos/familias/blocos", json={"prazo": "muito"}).status_code == 422


def test_contratacao_data_de_contratar(obra_planejada, tmp_path):
    cliente, obra, _, plano = obra_planejada
    rampa = tarefa(plano, "rampa")
    url = f"/api/obras/{obra['id']}/suprimentos/contratacoes"
    p = ok(cliente.post(url, json={"servico": "Esquadria sob medida", "tarefa_id": rampa["id"], "antecedencia": 10, "prazo": 40}))
    c = p["contratacoes"][0]
    assert (c["inicio"], c["contratar_em"], c["situacao"]) == ("2026-09-18", "2026-07-30", "a_contratar")
    agenda = no_dia(tmp_path, obra)["agenda"]
    assert [a["data"] for a in agenda] == sorted(a["data"] for a in agenda)
    assert next(a for a in agenda if a["tipo"] == "contratacao")["prazo"] == "14dias"       # 30/07 visto de 20/07
    # contratado sai da agenda
    p = ok(cliente.patch(f"/api/contratacoes/{c['id']}", json={"situacao": "contratado", "fornecedor": "Serralheria X",
                                                              "contratado_em": "2026-07-28"}))
    assert p["contratacoes"][0]["situacao"] == "contratado" and not any(a["tipo"] == "contratacao" for a in p["agenda"])
    for errado, trecho in (({"servico": ""}, "serviço"), ({"tarefa_id": "nao-existe"}, "tarefa"), ({"prazo": -1}, "prazo")):
        r = cliente.post(url, json={"servico": "x", "tarefa_id": rampa["id"], "antecedencia": 1, "prazo": 1} | errado)
        assert r.status_code == 422 and trecho in r.json()["detail"]
    # a tarefa saiu do cronograma: a contratação avisa
    ok(cliente.delete(f"/api/tarefas/{rampa['id']}"))
    p = sup(cliente, obra)
    assert p["contratacoes"][0]["tarefa"] is None and any(a["tipo"] == "contratacao_sem_tarefa" for a in p["avisos"])
    assert ok(cliente.delete(f"/api/contratacoes/{c['id']}"))["contratacoes"] == []


def test_relatorios_de_suprimentos_abrem(obra_planejada):
    cliente, obra, _, _ = obra_planejada
    r = cliente.get(f"/api/obras/{obra['id']}/excel/suprimentos")
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Insumos", "Pedidos a fazer", "Pedidos feitos", "Contratações"]
    ws = wb["Insumos"]
    linha = next(r for r in range(1, ws.max_row + 1) if ws.cell(r, 2).value == "7271")
    assert ws.cell(linha, 8).value == f"=MAX(F{linha}-G{linha},0)" and float(ws.cell(linha, 6).value) == pytest.approx(3859.2979)
    r = cliente.get(f"/api/obras/{obra['id']}/pdf/suprimentos")
    assert r.status_code == 200 and r.content[:4] == b"%PDF"


# ---------------------------------------------------------------- avisos, backup e resumo semanal

def test_avisos_da_tela_inicial(obra_planejada, tmp_path):
    cliente, obra, orc, _ = obra_planejada
    avisos = ok(cliente.get("/api/avisos"))
    tipos = {a["tipo"] for a in avisos}
    assert {"backup", "revisao", "pedido_atrasado"} <= tipos          # a obra de teste começa em 03/08/2026
    assert avisos[0]["gravidade"] == "alto" and [a["gravidade"] for a in avisos] == sorted(
        (a["gravidade"] for a in avisos), key=["alto", "medio", "baixo"].index)
    # visto: some até a situação mudar
    chave = next(a["chave"] for a in avisos if a["tipo"] == "pedido_atrasado")
    assert chave not in {a["chave"] for a in ok(cliente.post("/api/avisos/visto", json={"chave": chave}))}
    assert chave in {a["chave"] for a in ok(cliente.get("/api/avisos", params={"vistos": True}))}
    ok(cliente.post(f"/api/obras/{obra['id']}/suprimentos/pedidos", json={
        "base": "SINAPI", "insumo": "7271", "descricao": "Bloco", "unidade": "UN", "data": "2026-07-23", "quantidade": "4000"}))
    novo = next(a for a in ok(cliente.get("/api/avisos")) if a["tipo"] == "pedido_atrasado")
    assert novo["chave"] != chave                                       # mudou a quantidade de pedidos: volta a aparecer
    # emitir a revisão resolve o aviso de revisão
    ok(cliente.post(f"/api/orcamentos/{orc}/revisoes", json={"motivo": "emissão inicial"}))
    assert "revisao" not in {a["tipo"] for a in ok(cliente.get("/api/avisos"))}


def test_aviso_de_licitacao_sem_conferencia(casa):
    cliente, obra, orc = casa
    ok(cliente.patch(f"/api/obras/{obra['id']}", json={"modo": "licitacao"}))
    assert "conferencia" in {a["tipo"] for a in ok(cliente.get("/api/avisos"))}
    ok(cliente.get(f"/api/orcamentos/{orc}/conferencia"))
    assert "conferencia" not in {a["tipo"] for a in ok(cliente.get("/api/avisos"))}


def test_rotina_faz_a_copia_do_dia_e_o_resumo_semanal(obra_planejada, tmp_path):
    cliente, obra, orc, _ = obra_planejada
    assert ok(cliente.post("/api/rotina"))["backup"] == "sem_pasta"
    r = cliente.put("/api/backup/pasta", json={"pasta": str(tmp_path / "nao-existe")})
    assert r.status_code == 422 and "não existe" in r.json()["detail"]
    drive = tmp_path / "drive"
    drive.mkdir()
    assert ok(cliente.put("/api/backup/pasta", json={"pasta": str(drive)}))["pasta_ok"] is True
    r = ok(cliente.post("/api/rotina"))
    assert r["backup"] == "feito" and r["copia"]["motivo"] == "diario"
    assert ok(cliente.post("/api/rotina"))["backup"] == "em_dia"
    resumo = (drive / "resumo-semanal.md").read_text(encoding="utf-8")
    assert "Casa térrea de teste" in resumo and "BLOCO CERAMICO" in resumo and "ATRASADO" in resumo
    assert "backup" not in {a["tipo"] for a in ok(cliente.get("/api/avisos"))}
    # cópia extra antes de emitir revisão e antes de importar base
    ok(cliente.post(f"/api/orcamentos/{orc}/revisoes", json={"motivo": "emissão inicial"}))
    motivos = [c["motivo"] for c in ok(cliente.get("/api/backup"))["copias"]]
    assert "antes-de-emitir-revisao" in motivos and "diario" in motivos


def test_restaurar_pela_api_volta_a_obra(obra_planejada, tmp_path):
    cliente, obra, _, _ = obra_planejada
    drive = tmp_path / "drive"
    drive.mkdir()
    ok(cliente.put("/api/backup/pasta", json={"pasta": str(drive)}))
    copia = ok(cliente.post("/api/backup"))["copias"][0]
    assert copia["motivo"] == "manual"
    ok(cliente.delete(f"/api/obras/{obra['id']}"))
    assert ok(cliente.get("/api/obras")) == []
    r = ok(cliente.post("/api/backup/restaurar", json={"arquivo": copia["arquivo"]}))
    assert r["restauracao"]["copia_anterior"]["motivo"] == "antes-de-restaurar"
    assert [o["nome"] for o in ok(cliente.get("/api/obras"))] == ["Casa térrea de teste"]
    assert insumo(sup(cliente, obra), 7271)["total"] == "3859.2979"
    r = cliente.post("/api/backup/restaurar", json={"arquivo": "hnobra-backup-20000101-000000-manual.zip"})
    assert r.status_code == 422 and "não encontrada" in r.json()["detail"]


def test_calendario_padrao_das_obras_novas(casa):
    cliente, obra, _ = casa
    padrao = ok(cliente.get("/api/configuracoes/calendario"))
    assert padrao["jornada"][5] == "4" and padrao["chuva_fator"] == "0.7"
    novo = ok(cliente.put("/api/configuracoes/calendario", json={"jornada": ["8", "8", "8", "8", "8", "0", "0"]}))
    assert novo["jornada"][5] == "0"
    assert ok(cliente.get(f"/api/obras/{obra['id']}/planejamento"))["calendario"]["jornada"][5] == "0"
    r = cliente.put("/api/configuracoes/calendario", json={"jornada": ["0"] * 7})
    assert r.status_code == 422 and "dia de trabalho" in r.json()["detail"]


# ---------------------------------------------------------------- pacote de troca

ENVELOPE = {"formato": "hnobra-pacote", "versao": 1, "gerado_por": "assistente", "gerado_em": "2026-12-17T10:00:00-03:00",
            "obra": {"id": None, "nome": "Casa térrea"}}


def enviar(cliente, pacote, **campos):
    arquivo = pacote if isinstance(pacote, bytes) else json.dumps(pacote).encode()
    return cliente.post("/api/pacote", files={"arquivo": ("pacote.hnobra.json", arquivo)},
                        data={k: json.dumps(v) if isinstance(v, dict) else str(v) for k, v in campos.items()})


def item(**campos):
    return {"etapa": "02 Alvenaria e revestimento", "descricao": "Chapisco interno", "unidade": "m2", "quantidade": "50",
            "memoria": "paredes do anexo", "composicao_sugerida": {"base": "SINAPI", "codigo": "87878"},
            "confianca": "alta"} | campos


def test_pacote_invalido_e_recusado_inteiro_com_mensagem_clara(casa):
    cliente, obra, orc = casa
    antes = ok(cliente.get(f"/api/orcamentos/{orc}"))["totais"]
    r = enviar(cliente, b"isto nao e json", obra_id=obra["id"])
    assert r.status_code == 422 and "não é um JSON válido" in r.json()["detail"]
    r = enviar(cliente, ENVELOPE | {"tipo": "itens_orcamento", "conteudo": [item(), item(quantidade="12,5")]},
               obra_id=obra["id"], aplicar=True)
    assert r.status_code == 422
    assert "nada foi importado" in r.json()["detail"] and "item 2: quantidade" in r.json()["detail"]
    assert ok(cliente.get(f"/api/orcamentos/{orc}"))["totais"] == antes
    r = enviar(cliente, ENVELOPE | {"tipo": "itens_orcamento", "conteudo": [item()]})
    assert r.status_code == 422 and "escolha a obra" in r.json()["detail"]


def test_pacote_de_itens_previa_antes_de_aplicar(casa):
    cliente, obra, orc = casa
    pacote = ENVELOPE | {"tipo": "itens_orcamento", "conteudo": [
        item(),                                                                              # entra em etapa que existe
        item(etapa="09 Pintura", subetapa="Paredes", composicao_sugerida={"base": "SINAPI", "codigo": "87878"}),  # cria etapa
        item(descricao="Serviço sem composição", composicao_sugerida=None),                  # escolha manual
        item(descricao="Composição que não existe", composicao_sugerida={"base": "SINAPI", "codigo": "999999"}),
        item(descricao="Do SICRO", composicao_sugerida={"base": "SICRO", "codigo": "4011209"}),
        item(quantidade="285.20", unidade="m3")]}                                            # já existe; unidade diferente
    antes = ok(cliente.get(f"/api/orcamentos/{orc}"))
    p = ok(enviar(cliente, pacote, obra_id=obra["id"]))
    assert p["aplicado"] is False and p["tipo"] == "itens_orcamento"
    assert [l["situacao"] for l in p["linhas"]] == ["entra", "entra", "manual", "manual", "manual", "ja_existe"]
    assert p["resumo"] == {"entra": 2, "muda": 0, "ja_existe": 1, "manual": 3, "erro": 0}
    assert p["novas_etapas"] == ["Pintura", "Paredes"] and "cria a etapa Pintura › Paredes" in p["linhas"][1]["notas"]
    assert "999999" in p["linhas"][3]["detalhe"] and "SICRO" in p["linhas"][4]["detalhe"]
    assert any("unidade" in n for n in p["linhas"][5]["notas"])
    assert ok(cliente.get(f"/api/orcamentos/{orc}"))["totais"] == antes["totais"]            # a prévia não grava

    # aplica, escolhendo à mão a composição do item 3
    p = ok(enviar(cliente, pacote, obra_id=obra["id"], aplicar=True, escolhas={"3": "104658"}))
    assert p["aplicado"] is True and p["resumo"]["entra"] == 3 and p["resumo"]["manual"] == 2
    depois = ok(cliente.get(f"/api/orcamentos/{orc}"))
    novos = [l for l in depois["linhas"] if l["tipo"] == "item" and "pacote do assistente" in (l.get("memoria") or "")]
    assert len(novos) == 3 and len(depois["linhas"]) == len(antes["linhas"]) + 5             # 3 itens + etapa + subetapa
    pintura = next(l for l in depois["linhas"] if l["descricao"] == "Pintura")
    assert pintura["numero"] == "4" and "Chapisco interno — paredes do anexo" in novos[0]["memoria"]
    # custo do chapisco novo: mesmo custo unitário do chapisco que já estava no orçamento
    velho = next(l for l in antes["linhas"] if l["tipo"] == "item" and l["origem"]["codigo"] == 87878)
    assert novos[0]["custo_unitario"] == velho["custo_unitario"] and novos[0]["quantidade"] == "50"
    # reimportar o mesmo pacote não duplica
    p = ok(enviar(cliente, pacote, obra_id=obra["id"], aplicar=True, escolhas={"3": "104658"}))
    assert p["resumo"]["entra"] == 0 and p["resumo"]["ja_existe"] == 4
    assert len(ok(cliente.get(f"/api/orcamentos/{orc}"))["linhas"]) == len(depois["linhas"])


def test_pacote_de_precos_de_mercado(casa):
    cliente, _, _ = casa
    preco = {"base": "SINAPI", "codigo": "1379", "descricao": "Cimento CP II-32", "unidade": "KG", "preco": "0.72",
             "fonte": "web", "link": "https://exemplo.com.br/cimento", "data": "2026-12-10", "cidade": "Teresina"}
    pacote = ENVELOPE | {"tipo": "precos_mercado", "conteudo": [
        preco, preco | {"codigo": "987654321"}, preco | {"codigo": None, "descricao": "Telha colonial", "unidade": "mil"}]}
    p = ok(enviar(cliente, pacote))
    assert [l["situacao"] for l in p["linhas"]] == ["entra", "erro", "entra"]
    assert "pesquisa na internet" in " ".join(p["linhas"][0]["notas"]) and "987654321" in p["linhas"][1]["detalhe"]
    assert ok(cliente.get("/api/mercado/precos")) == []
    ok(enviar(cliente, pacote, aplicar=True))
    precos = ok(cliente.get("/api/mercado/precos"))
    assert sorted((x["descricao"], x["fonte_tipo"], x["preco"]) for x in precos) == [
        ("Cimento CP II-32", "web", "0.72"), ("Telha colonial", "web", "0.72")]
    assert ok(enviar(cliente, pacote, aplicar=True))["resumo"]["ja_existe"] == 2
    assert len(ok(cliente.get("/api/mercado/precos"))) == 2


def test_modelo_de_sequencia_chega_pelo_pacote_e_liga_as_etapas(casa):
    cliente, obra, _ = casa
    criar_meta(cliente, obra)
    modelo = {"tipologia": "residencial", "nome": "Casa térrea", "atividades": [
        {"nome": "Estrutura"}, {"nome": "Alvenaria e revestimento"}, {"nome": "Calçada e acessibilidade"}, {"nome": "Cobertura"}],
        "dependencias": [{"de": "Estrutura", "para": "Alvenaria e revestimento"},
                         {"de": "Estrutura", "para": "Calçada e acessibilidade", "tipo": "TI", "defasagem": 2},
                         {"de": "Alvenaria e revestimento", "para": "Cobertura"}]}
    pacote = ENVELOPE | {"tipo": "modelo_sequencia", "conteudo": modelo}
    assert ok(enviar(cliente, pacote))["linhas"][0]["situacao"] == "entra"
    assert ok(cliente.get("/api/modelos-sequencia")) == []
    ok(enviar(cliente, pacote, aplicar=True))
    assert ok(enviar(cliente, pacote))["linhas"][0]["situacao"] == "muda"
    modelos = ok(cliente.get("/api/modelos-sequencia"))
    assert len(modelos) == 1 and modelos[0]["nome"] == "Casa térrea"

    r = gerar(cliente, obra, sequencia="modelo")
    assert r.status_code == 422 and "modelo" in r.json()["detail"]
    p = ok(gerar(cliente, obra, sequencia="modelo", modelo_id=modelos[0]["id"]))
    assert "Cobertura" in p["avisos"][0]["texto"]
    # concreto 03/08; alvenaria logo depois (04/08) e chapisco em série; a calçada começa 2 dias úteis depois do concreto
    assert tarefa(p, "alvenaria de")["inicio"] == "2026-08-04" and tarefa(p, "chapisco")["predecessoras"] == "2.1"
    assert tarefa(p, "piso")["predecessoras"] == "1.1TI+2" and tarefa(p, "piso")["inicio"] == "2026-08-06"
    assert tarefa(p, "rampa")["predecessoras"] == "3.1"
    assert ok(cliente.delete(f"/api/modelos-sequencia/{modelos[0]['id']}")) == []


def test_contexto_da_obra_para_o_assistente(obra_planejada):
    cliente, obra, _, _ = obra_planejada
    r = cliente.get(f"/api/obras/{obra['id']}/pacote/contexto")
    assert r.status_code == 200 and ".hnobra.json" in r.headers["content-disposition"]
    pacote = r.json()
    assert (pacote["formato"], pacote["tipo"], pacote["gerado_por"]) == ("hnobra-pacote", "contexto_obra", "app")
    c = pacote["conteudo"]
    assert c["orcamento_venda"]["totais"]["preco_total"] == "26315.99" and c["orcamento_meta"]["totais"]["custo_total"] == "21530.21"
    assert c["cronograma"]["prazo"]["termino"] == "2026-09-18" and len(c["cronograma"]["tarefas"]) == 8
    assert next(i for i in c["suprimentos"]["insumos"] if i["codigo"] == "7271")["total"] == "3859.2979"
    # o app não importa o próprio contexto
    r = enviar(cliente, pacote)
    assert r.status_code == 422 and "gerado pelo app" in r.json()["detail"]
    r = cliente.get(f"/api/obras/{obra['id']}/pacote/contexto", params={"formato": "xlsx"})
    assert r.status_code == 200
    assert load_workbook(io.BytesIO(r.content)).sheetnames == ["Obra", "Orçamento venda", "Orçamento meta", "Cronograma", "Suprimentos"]


# ---------------------------------------------------------------- obra de pavimentação (SICRO)

def test_plano_de_suprimentos_de_obra_no_sicro(rua):  # noqa: F811
    cliente, obra, _ = rua
    criar_meta(cliente, obra)
    ok(cliente.post(f"/api/obras/{obra['id']}/planejamento/gerar", json={"inicio": "2026-08-03", "agrupamento": "item"}))
    p = ok(cliente.get(f"/api/obras/{obra['id']}/suprimentos"))
    assert p["insumos"] and all(i["base"] == "SICRO" for i in p["insumos"])
    assert all(i["proximos"] or i["sem_data"] for i in p["insumos"] if Decimal(i["saldo"]) > 0)
    # o que se pede soma o que falta comprar (ou mais, pelo arredondamento do lote)
    for i in p["insumos"]:
        if not i["sem_data"]:
            assert sum(Decimal(q["quantidade"]) for q in i["proximos"]) >= Decimal(i["saldo"])
    assert cliente.get(f"/api/obras/{obra['id']}/pdf/suprimentos").status_code == 200
