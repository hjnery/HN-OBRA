"""Fase 4 pela API: base SICRO e orçamento-teste de pavimentação, conferido contra contas feitas à mão.

Rua de 1 km × 7 m (7.000 m²), SICRO-PI 07/2026 sem desoneração. Custos unitários publicados pelo DNIT:
  4011209 regularização do subleito       7.000 m²   ×   1,90 =  13.300,00
  4011227 sub-base estabilizada (20 cm)   1.400 m³   ×  16,34 =  22.876,00
  4011276 base de brita graduada (15 cm)  1.050 m³   × 285,99 = 300.289,50
  4011351 imprimação                      7.000 m²   ×   0,56 =   3.920,00
  4011353 pintura de ligação              7.000 m²   ×   0,42 =   2.940,00
  4011463 concreto asfáltico faixa C      840 t      × 233,07 = 195.778,80   (5 cm × 2,4 t/m³)
  5914389 transporte da massa, pavimentada 25.200 tkm ×  0,91 =  22.932,00   (840 t × 30 km)
                                                        custo = 562.036,30
BDI de referência 22,23%: preço unitário = custo × 1,2223 em 2 casas
  2,32 · 19,97 · 349,57 · 0,68 · 0,51 · 284,88 · 1,11 → preço total 686.847,70

Com desoneração (custos calculados pelo programa com a regra do SICRO): 1,88 · 16,19 · 285,74 · 0,55 · 0,41 ·
232,73 · 0,91 → custo 560.998,20.

Brita 1 (M0191) trocada de 191,8006 para 180,00, pela regra do SICRO (parcelas em 4 casas):
  usinagem 6416040: material 249,8281 − 56,1611 + 0,29281 × 180 (52,7058) = 246,3728
                    11,7405 + 0,6327 + 246,3728 + 4,4440 = 263,1900 → 263,19 (era 266,65)
  base 4011276:     10,3470 + 0,4382 + 263,19 + 8,5580 = 282,5332 → 282,53 (era 285,99)
  usinagem 6416078: material 177,6753 − 23,4342 + 0,12218 × 180 (21,9924) = 176,2335
                    29,7791 + 1,0182 + 176,2335 + 2,2333 = 209,2641 → 209,26 (era 210,71)
  CBUQ 4011463:     12,9453 + 0,5163 + 209,26 + 8,9000 = 231,6216 → 231,62 (era 233,07)
  1.050 m³ × 282,53 = 296.656,50 (−3.633,00) e 840 t × 231,62 = 194.560,80 (−1.218,00)
  custo total 562.036,30 − 4.851,00 = 557.185,30
"""

import csv
import shutil
import subprocess
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from conftest import BDI_REFERENCIA, ok

AMOSTRA_SICRO = Path(__file__).parent / "amostras" / "sicro_pi_2026_07_amostra.zip"
BRITA_1 = 20191  # M0191
PAVIMENTACAO = [("Terraplenagem", [(4011209, "7000")]),
                ("Pavimentação", [(4011227, "1400"), (4011276, "1050"), (4011351, "7000"), (4011353, "7000"),
                                  (4011463, "840")]),
                ("Transportes", [(5914389, "25200")])]


def importar_sicro(cliente):
    with open(AMOSTRA_SICRO, "rb") as f:
        return cliente.post("/api/bases/importar", files={"arquivo": ("pi-07-2026.zip", f)})


@pytest.fixture
def rua(cliente):
    """Obra de pavimentação com o orçamento de venda montado no SICRO. Devolve (cliente, obra, id do orçamento)."""
    ok(importar_sicro(cliente))
    obra = ok(cliente.post("/api/obras", json={
        "nome": "Pavimentação da rua de teste", "cliente": "HN Engenharia", "municipio": "Teresina", "uf": "PI",
        "tipologia": "pavimentacao", "modo": "privado", "base": "SICRO", "mes": "2026-07", "regime": "SD"}))
    orc = obra["orcamentos"][0]["id"]
    ok(cliente.put(f"/api/orcamentos/{orc}/bdi", json={"geral": BDI_REFERENCIA}))
    for etapa, itens in PAVIMENTACAO:
        r = ok(cliente.post(f"/api/orcamentos/{orc}/nos", json={"tipo": "grupo", "descricao": etapa}))
        for codigo, qtd in itens:
            ok(cliente.post(f"/api/orcamentos/{orc}/nos", json={
                "tipo": "item", "pai_id": r["novo_id"], "quantidade": qtd,
                "origem": {"tipo": "COMPOSICAO", "codigo": codigo}}))
    return cliente, obra, orc


def linha(orcamento, codigo):
    return next(l for l in orcamento["linhas"] if l["tipo"] == "item" and l["origem"]["codigo"] == codigo)


# ---------------------------------------------------------------- a base

def test_importa_o_sicro_pela_api_e_convive_com_o_sinapi(cliente):
    r = ok(importar_sicro(cliente))
    assert r["base"] == "SICRO" and r["mes"] == "2026-07"
    refs = {(x["base"], x["uf"], x["regime"]): x for x in ok(cliente.get("/api/bases/referencias"))}
    assert refs[("SICRO", "PI", "SD")]["calculado"] is False
    assert refs[("SICRO", "PI", "CD")]["calculado"] is True  # o DNIT só publica composição sem desoneração
    assert ("SINAPI", "PI", "SD") in refs
    assert importar_sicro(cliente).status_code == 409  # não importa duas vezes


def test_busca_e_composicao_aberta_do_sicro(cliente):
    ok(importar_sicro(cliente))
    achados = ok(cliente.get("/api/bases/busca", params={
        "q": "4011463", "tipo": "composicao", "uf": "PI", "regime": "SD", "mes": "2026-07", "base": "SICRO"}))
    assert achados[0]["codigo"] == 4011463 and achados[0]["valor"] == "233.07"
    c = ok(cliente.get("/api/bases/sicro/4011463", params={"uf": "PI", "regime": "SD", "mes": "2026-07"}))
    assert c["totais"]["custo"] == "233.07" and c["totais"]["execucao"] == "12.9453"
    assert c["transporte"][0]["pav"] == 5914389  # o transporte da massa não está no custo: é lançado à parte


# ---------------------------------------------------------------- o orçamento-teste

def test_orcamento_de_pavimentacao_fecha_com_a_conta_a_mao(rua):
    cliente, _, orc = rua
    o = ok(cliente.get(f"/api/orcamentos/{orc}"))
    assert o["base"] == "SICRO"
    assert {l["origem"]["codigo"]: l["custo_total"] for l in o["linhas"] if l["tipo"] == "item"} == {
        4011209: "13300.00", 4011227: "22876.00", 4011276: "300289.50", 4011351: "3920.00", 4011353: "2940.00",
        4011463: "195778.80", 5914389: "22932.00"}
    assert o["totais"]["custo_total"] == "562036.30"
    assert o["totais"]["preco_total"] == "686847.70"
    cbuq = linha(o, 4011463)
    assert (cbuq["unidade"], cbuq["custo_unitario"], cbuq["preco_unitario"]) == ("t", "233.07", "284.88")
    assert cbuq["origem"]["base"] == "SICRO" and cbuq["origem"]["mes"] == "2026-07"


def test_conferencia_contra_a_base_aprova(rua):
    cliente, _, orc = rua
    c = ok(cliente.get(f"/api/orcamentos/{orc}/conferencia"))
    assert c["aprovado"] and c["resumo"] == {"confere": 7}


def test_com_e_sem_desoneracao(rua):
    cliente, _, orc = rua
    r = ok(cliente.get(f"/api/orcamentos/{orc}/regimes"))
    assert r["SD"]["custo_total"] == "562036.30" and r["SD"]["atual"]
    assert r["CD"]["custo_total"] == "560998.20" and r["CD"]["sem_preco"] == 0


def test_item_aberto_como_o_dnit_publica(rua):
    cliente, _, orc = rua
    o = ok(cliente.get(f"/api/orcamentos/{orc}"))
    base = ok(cliente.get(f"/api/nos/{linha(o, 4011276)['id']}/sicro"))
    assert base["producao"] == "113.18" and base["fic"] == "0.09308"
    assert [l["secao"] for l in base["linhas"]] == ["A", "A", "A", "A", "B", "D", "E"]
    assert base["totais"] == {"equipamento_horario": "1147.7052", "mao_obra_horario": "23.3698", "execucao": "10.3470",
                              "fic": "0.4382", "material": "0", "auxiliares": "266.6500", "subtotal": "277.4352",
                              "tempo_fixo": "8.5580", "custo": "285.99"}
    assert base["transporte"][0]["quantidade"] == "2.2"
    # o concreto asfáltico não inclui o ligante: o DNIT não publica preço do CAP, que é pago à parte
    cbuq = ok(cliente.get(f"/api/nos/{linha(o, 4011463)['id']}/sicro"))
    assert cbuq["sem_preco"] == []  # nenhuma linha direta sem preço: o CAP está dentro da usinagem (auxiliar)
    assert cbuq["nao_incluso"] == [{"codigo": 21943, "descricao": "Cimento asfáltico de petróleo - CAP 50/70",
                                    "unidade": "t", "quantidade": "0.05545"}]
    assert base["nao_incluso"] == []
    # a mesma composição em linhas, para a planilha analítica
    analitico = ok(cliente.get(f"/api/nos/{linha(o, 4011276)['id']}/analitico"))
    assert [(l["secao"], l["codigo"]) for l in analitico][-2:] == [("D", 6416040), ("E", 5914652)]
    assert cliente.get(f"/api/nos/{linha(o, 4011276)['id']}/analitico").json()[-2]["total"] == "266.6500"


def test_troca_de_preco_recalcula_pela_regra_do_sicro(rua):
    cliente, _, orc = rua
    ok(cliente.post("/api/mercado/precos", json={
        "base": "SICRO", "insumo": BRITA_1, "descricao": "Brita 1", "unidade": "m³", "preco": "180.00", "fonte_tipo": "nf",
        "fornecedor": "Pedreira Teresina", "cidade": "Teresina", "data": date.today().isoformat(),
        "documento": "NF 4321"}))
    pedido = {"trocas": [{"insumo": BRITA_1, "fonte": "mercado"}], "motivo": "nota fiscal da pedreira"}
    previa = ok(cliente.post(f"/api/orcamentos/{orc}/trocas", json=pedido | {"aplicar": False}))
    assert [(i["custo_antes"], i["custo_depois"]) for i in previa["itens"]] == [("285.99", "282.53"), ("233.07", "231.62")]
    assert previa["total_depois"] == "557185.30" and previa["diferenca"] == "-4851.00"
    depois = ok(cliente.post(f"/api/orcamentos/{orc}/trocas", json=pedido | {"aplicar": True}))["orcamento"]
    assert depois["totais"]["custo_total"] == "557185.30"
    base = linha(depois, 4011276)
    assert base["custo_unitario"] == "282.53" and base["preco_trocado"]
    aberta = ok(cliente.get(f"/api/nos/{base['id']}/sicro"))
    assert aberta["totais"]["auxiliares"] == "263.1900" and aberta["totais"]["custo"] == "282.53"
    usinagem = next(l for l in aberta["linhas"] if l["codigo"] == 6416040)
    assert usinagem["preco"] == "263.19" and usinagem["preco_oficial"] == "266.65" and usinagem["trocado"]
    conf = ok(cliente.get(f"/api/orcamentos/{orc}/conferencia"))
    item = next(l for l in conf["linhas"] if l["codigo"] == 4011276)
    assert item["situacao"] == "preco_trocado" and "M0191" in item["motivo"]


def test_curva_abc_de_insumos_abre_as_composicoes_do_sicro(rua):
    cliente, _, orc = rua
    abc = ok(cliente.get(f"/api/orcamentos/{orc}/abc", params={"tipo": "insumos"}))
    codigos = {l["codigo"] for l in abc["linhas"]}
    assert BRITA_1 in codigos and 39824 in codigos  # brita da usinagem e servente (P9824)
    # a soma dos insumos difere do custo só pelos arredondamentos das parcelas e pelo que o DNIT não precifica
    assert abs(float(abc["total"]) - 562036.30) < 562036.30 * 0.002


def test_personalizar_composicao_do_sicro_e_recusado_com_explicacao(rua):
    cliente, _, orc = rua
    o = ok(cliente.get(f"/api/orcamentos/{orc}"))
    r = cliente.post(f"/api/nos/{linha(o, 4011463)['id']}/personalizar", json={"motivo": "ajuste de produção"})
    assert r.status_code == 422 and "SICRO" in r.text


def test_relatorios_saem_com_o_codigo_como_o_dnit_escreve(rua):
    import io

    from openpyxl import load_workbook

    cliente, _, orc = rua
    for qual in ("sintetico", "analitico"):
        r = cliente.get(f"/api/orcamentos/{orc}/excel/{qual}")
        assert r.status_code == 200, r.text
        textos = {str(c.value) for ws in load_workbook(io.BytesIO(r.content)) for linha_ in ws.iter_rows() for c in linha_}
        assert "4011463" in textos
        if qual == "analitico":
            assert "E9545" in textos and "P9824" in textos  # vibroacabadora e servente
    assert cliente.get(f"/api/orcamentos/{orc}/pdf/sintetico").content[:4] == b"%PDF"


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice não instalado")
def test_analitico_do_sicro_recalcula_na_planilha_e_da_o_custo_do_dnit(rua, tmp_path):
    """As fórmulas da planilha (parcelas em 4 casas, execução, FIC) têm de chegar ao custo unitário publicado."""
    cliente, _, orc = rua
    (tmp_path / "analitico.xlsx").write_bytes(cliente.get(f"/api/orcamentos/{orc}/excel/analitico").content)
    subprocess.run(["soffice", "--headless", f"-env:UserInstallation=file://{tmp_path}/perfil", "--convert-to", "csv",
                    "--outdir", str(tmp_path), str(tmp_path / "analitico.xlsx")], check=True, capture_output=True,
                   timeout=120)
    texto = (tmp_path / "analitico.csv").read_text(encoding="utf-8", errors="replace")
    assert "Err:" not in texto and "#" not in texto.replace("#U", "")
    custos = {}
    for campos in csv.reader(texto.splitlines()):
        if len(campos) > 9 and campos[8] == "Custo unitário":
            custos[campos[1]] = Decimal(campos[9].replace(",", ""))
    assert custos == {"4011209": Decimal("1.90"), "4011227": Decimal("16.34"), "4011276": Decimal("285.99"),
                      "4011351": Decimal("0.56"), "4011353": Decimal("0.42"), "4011463": Decimal("233.07"),
                      "5914389": Decimal("0.91")}


# ---------------------------------------------------------------- códigos iguais nas duas bases não se misturam

def test_preco_de_mercado_do_sinapi_nao_vale_para_insumo_do_sicro_de_mesmo_numero(rua):
    """M0191 do SICRO é guardado como 20191; um preço registrado para o insumo 20191 do SINAPI é de outro material."""
    cliente, _, orc = rua
    nota = {"insumo": BRITA_1, "descricao": "Outro material do SINAPI", "unidade": "UN", "preco": "5.00",
            "fonte_tipo": "nf", "fornecedor": "Loja", "cidade": "Teresina", "data": date.today().isoformat(),
            "documento": "NF 1"}
    ok(cliente.post("/api/mercado/precos", json=nota))  # sem base informada: SINAPI
    brita = next(i for i in ok(cliente.get(f"/api/orcamentos/{orc}/mercado"))["insumos"] if i["codigo"] == BRITA_1)
    assert brita["mediana"] is None and brita["fontes"] == 0
    ok(cliente.post("/api/mercado/precos", json=nota | {"base": "SICRO", "descricao": "Brita 1", "preco": "180.00"}))
    brita = next(i for i in ok(cliente.get(f"/api/orcamentos/{orc}/mercado"))["insumos"] if i["codigo"] == BRITA_1)
    assert brita["mediana"] == "180.00" and brita["fontes"] == 1
    registrados = {(p["base"], p["codigo"]) for p in ok(cliente.get("/api/mercado/precos"))}
    assert registrados == {("SINAPI", "20191"), ("SICRO", "M0191")}


def test_composicao_hn_de_uma_base_nao_entra_em_orcamento_de_outra(rua, casa):
    cliente, _, orc_sicro = rua
    _, _, orc_sinapi = casa
    hn = ok(cliente.post(f"/api/composicoes-hn?orcamento={orc_sinapi}", json={
        "descricao": "Chapisco HN", "unidade": "M2", "motivo": "teste",
        "itens": [{"tipo": "COMPOSICAO", "codigo": 87878, "coeficiente": "1"}]}))
    assert hn["referencia"]["base"] == "SINAPI"
    etapa = next(l["id"] for l in ok(cliente.get(f"/api/orcamentos/{orc_sicro}"))["linhas"] if l["tipo"] == "grupo")
    r = cliente.post(f"/api/orcamentos/{orc_sicro}/nos", json={
        "tipo": "item", "pai_id": etapa, "quantidade": "1", "origem": {"tipo": "HN", "composicao_hn_id": hn["id"]}})
    assert r.status_code == 422 and "SINAPI" in r.text
    # composição HN montada com serviços do SICRO: cada auxiliar entra pelo custo dela (2 × 0,56 + 1 × 0,42 = 1,54)
    dupla = ok(cliente.post(f"/api/composicoes-hn?orcamento={orc_sicro}", json={
        "descricao": "Imprimação dupla com pintura de ligação", "unidade": "m²", "motivo": "serviço combinado",
        "itens": [{"tipo": "COMPOSICAO", "codigo": 4011351, "coeficiente": "2"},
                  {"tipo": "COMPOSICAO", "codigo": 4011353, "coeficiente": "1"}]}))
    assert dupla["referencia"]["base"] == "SICRO" and dupla["custo"] == "1.54"
    o = ok(cliente.post(f"/api/orcamentos/{orc_sicro}/nos", json={
        "tipo": "item", "pai_id": etapa, "quantidade": "100", "origem": {"tipo": "HN", "composicao_hn_id": dupla["id"]}}))
    assert next(l for l in o["linhas"] if l["id"] == o["novo_id"])["custo_total"] == "154.00"
    assert {c["base"] for c in ok(cliente.get("/api/composicoes-hn"))} == {"SINAPI", "SICRO"}


def test_orcamento_lista_os_materiais_que_o_dnit_nao_precifica(rua):
    """Ligantes betuminosos não têm preço no SICRO: o orçamento avisa quanto falta orçar à parte.
    CAP: 840 t de CBUQ × 0,05545 t/t = 46,578 t."""
    cliente, _, orc = rua
    faltam = {x["codigo"]: x for x in ok(cliente.get(f"/api/orcamentos/{orc}/nao-incluso"))}
    cap = faltam[21943]
    assert (cap["descricao"], cap["unidade"], cap["quantidade"]) == ("Cimento asfáltico de petróleo - CAP 50/70", "t", "46.578")
    assert [i["numero"] for i in cap["itens"]] == ["2.5"]
    # imprimação e pintura de ligação também usam ligante sem preço
    assert {i["numero"] for x in faltam.values() for i in x["itens"]} == {"2.3", "2.4", "2.5"}


def test_orcamento_do_sinapi_nao_tem_material_fora(casa):
    cliente, _, orc = casa
    assert ok(cliente.get(f"/api/orcamentos/{orc}/nao-incluso")) == []


# ---------------------------------------------------------------- aquisição do ligante betuminoso

def test_aquisicao_de_ligante_entra_como_item_com_preco_e_fonte(rua):
    """CAP 50/70 da rua: 46,578 t fora do total (840 t de CBUQ × 0,05545). Aquisição a R$ 4.850,00/t:
    46,578 × 4.850,00 = R$ 225.903,30 a mais no custo."""
    cliente, _, orc = rua
    antes = ok(cliente.get(f"/api/orcamentos/{orc}"))
    faltam = {x["codigo"]: x for x in ok(cliente.get(f"/api/orcamentos/{orc}/nao-incluso"))}
    cap = faltam[21943]
    assert cap["quantidade"] == "46.578" and cap["adquirido"] == "0" and cap["falta"] == "46.578"
    # sem fonte, não entra (regra: todo preço guarda a origem)
    r = cliente.post(f"/api/orcamentos/{orc}/ligantes", json={"insumo": 21943, "preco": "4850.00", "fonte": ""})
    assert r.status_code == 422 and "fonte" in r.json()["detail"]
    r = cliente.post(f"/api/orcamentos/{orc}/ligantes", json={"insumo": 1, "preco": "10", "fonte": "x"})
    assert r.status_code == 422
    depois = ok(cliente.post(f"/api/orcamentos/{orc}/ligantes", json={
        "insumo": 21943, "preco": "4850.00", "fonte": "ANP, preço médio de distribuição PI, 07/2026"}))
    novo = next(l for l in depois["linhas"] if l["id"] == depois["novo_id"])
    assert novo["origem"]["tipo"] == "HN" and novo["unidade"] == "t" and novo["quantidade"] == "46.578"
    assert novo["descricao"] == "Aquisição de Cimento asfáltico de petróleo - CAP 50/70" and novo["custo_unitario"] == "4850.00"
    assert "ANP" in novo["memoria"] and "46,578" in novo["memoria"]
    assert novo["bdi_tipo"] == "diferenciado"  # fornecimento de material relevante: BDI reduzido (Súmula TCU 253)
    assert Decimal(depois["totais"]["custo_total"]) - Decimal(antes["totais"]["custo_total"]) == Decimal(novo["custo_total"])
    assert novo["custo_total"] == "225903.30"
    # fica na mesma etapa do serviço que consome o ligante
    cbuq = next(l for l in depois["linhas"] if l["id"] == cap["itens"][0]["id"])
    assert novo["pai"] == cbuq["pai"]
    # o aviso passa a mostrar o que já foi adquirido
    cap = next(x for x in ok(cliente.get(f"/api/orcamentos/{orc}/nao-incluso")) if x["codigo"] == 21943)
    assert cap["adquirido"] == "46.578" and cap["falta"] == "0"
    # mudou a quantidade do serviço: o aviso mostra a diferença (a aquisição não muda sozinha)
    ok(cliente.patch(f"/api/nos/{cbuq['id']}", json={"quantidade": str(Decimal(cbuq["quantidade"]) * 2)}))
    cap = next(x for x in ok(cliente.get(f"/api/orcamentos/{orc}/nao-incluso")) if x["codigo"] == 21943)
    assert Decimal(cap["falta"]) > 0 and cap["adquirido"] == "46.578"
