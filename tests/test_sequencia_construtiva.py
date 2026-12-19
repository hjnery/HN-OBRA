"""Sequência construtiva ao gerar o cronograma: as tarefas são reconhecidas pela etapa (fundação, estrutura,
alvenaria, instalações...) e ligadas como numa obra de verdade, com frentes em paralelo (início-início com
defasagem) em vez de tudo em série. Núcleo puro em hnobra.nucleo.sequencia."""

from hnobra.nucleo import sequencia as seq

from conftest import ok
from test_fase3 import criar_meta


def test_reconhece_a_etapa_pelo_nome_e_pelo_caminho():
    assert seq.categoria(["CONCRETO FCK 25", "Fundações"]) == "fundacao"
    assert seq.categoria(["Alvenaria de vedação"]) == "alvenaria"
    assert seq.categoria(["Instalações elétricas e de dados"]) == "eletrica"
    assert seq.categoria(["INSTALAÇÕES HIDROSSANITÁRIAS"]) == "hidro"
    assert seq.categoria(["Fossa séptica, filtro e sumidouros"]) == "externos"
    assert seq.categoria(["Serviços preliminares"]) == "preliminares"
    assert seq.categoria(["Coisa sem nome conhecido"]) == "outro"


def _obra_tipica():
    nomes = ["Serviços preliminares", "Demolições e remoções", "Fundações", "Estrutura", "Alvenaria",
             "Revestimentos", "Pisos", "Forro", "Pintura", "Cobertura", "Esquadrias", "Instalações elétricas",
             "Instalações hidrossanitárias", "Limpeza e serviços finais", "Fossa séptica"]
    return [seq.Tarefa(str(i), seq.categoria([n]), 10) for i, n in enumerate(nomes, start=1)]


def test_obra_tipica_tem_frentes_em_paralelo_e_ninguem_solto():
    tarefas = _obra_tipica()
    ligacoes = seq.ligacoes(tarefas)
    tipos = {(l.de, l.para): (l.tipo, l.defasagem) for l in ligacoes}
    assert tipos[("4", "5")][0] == "II" and tipos[("4", "5")][1] > 0      # alvenaria começa durante a estrutura
    assert tipos[("5", "12")][0] == "II" and tipos[("5", "13")][0] == "II"  # instalações embutidas com a alvenaria
    assert tipos[("5", "10")] == ("TI", 0)                                 # cobertura depois da alvenaria
    assert ("10", "8") in tipos                                             # forro depois da cobertura
    # ninguém solto: toda tarefa, menos a primeira, tem antes; toda, menos a última, tem depois
    com_antes = {l.para for l in ligacoes}
    com_depois = {l.de for l in ligacoes}
    assert {t.id for t in tarefas} - com_antes == {"1"}
    assert {t.id for t in tarefas} - com_depois == {"14"}
    assert not any(l.tipo == "II" and l.defasagem < 0 for l in ligacoes)
    # instalações só tinham início-início para a frente: o fim delas também segura o fim da obra
    assert tipos[("12", "14")] == ("TI", 0) and tipos[("13", "14")] == ("TI", 0)


def test_varias_tarefas_da_mesma_etapa_ficam_em_serie_e_o_desconhecido_segue_a_ordem():
    tarefas = [seq.Tarefa("a", "estrutura", 5), seq.Tarefa("b", "estrutura", 5), seq.Tarefa("c", "outro", 3),
               seq.Tarefa("d", "pintura", 4)]
    pares = {(l.de, l.para) for l in seq.ligacoes(tarefas)}
    assert ("a", "b") in pares
    assert ("b", "c") in pares          # sem etapa conhecida: depois da anterior
    assert any(p[1] == "d" for p in pares)


def test_gerar_sai_com_sequencia_construtiva_por_padrao(casa):
    cliente, obra, _ = casa
    criar_meta(cliente, obra)
    p = ok(cliente.post(f"/api/obras/{obra['id']}/planejamento/gerar",
                        json={"inicio": "2026-08-03", "agrupamento": "etapa"}))
    numero = {t["id"]: t["nome"] for t in p["tarefas"]}
    ligacoes = {(numero[d["de"]], numero[d["para"]]): d["tipo"] for d in p["dependencias"]}
    # "Estrutura" → "Alvenaria e revestimento" em início-início (frentes juntas), não término-início
    assert ligacoes[("Estrutura", "Alvenaria e revestimento")] == "II"


def _gerar(cliente, obra, **extra):
    return ok(cliente.post(f"/api/obras/{obra['id']}/planejamento/gerar",
                           json={"inicio": "2026-08-03", "agrupamento": "etapa"} | extra))


def test_gerar_de_novo_mantem_os_ajustes_das_tarefas_de_mesmo_nome(casa):
    """Gerar de novo não pode jogar fora o trabalho feito: durações, equipes, datas e ligações ajustadas nas
    tarefas que continuam existindo (mesmo nome) voltam como estavam; só o que é novo recebe a sequência padrão."""
    cliente, obra, _ = casa
    criar_meta(cliente, obra)
    p = _gerar(cliente, obra)
    t = {x["nome"]: x for x in p["tarefas"]}
    est, alv, cal = t["Estrutura"], t["Alvenaria e revestimento"], t["Calçada e acessibilidade"]
    ok(cliente.patch(f"/api/tarefas/{alv['id']}", json={"duracao": 9, "equipe": 4, "externa": True}))
    # liga calçada direto na estrutura, II+1 (ajuste à mão)
    ok(cliente.patch(f"/api/tarefas/{cal['id']}", json={"predecessoras": "1II+1"}))
    novo = _gerar(cliente, obra, substituir=True)
    t2 = {x["nome"]: x for x in novo["tarefas"]}
    assert t2["Alvenaria e revestimento"]["duracao"] == 9 and t2["Alvenaria e revestimento"]["equipe"] == 4
    assert t2["Alvenaria e revestimento"]["externa"]
    nome = {x["id"]: x["nome"] for x in novo["tarefas"]}
    ligacoes = {(nome[d["de"]], nome[d["para"]]): (d["tipo"], d["defasagem"]) for d in novo["dependencias"]}
    assert ligacoes[("Estrutura", "Calçada e acessibilidade")] == ("II", 1)


def test_gerar_de_novo_do_zero_ignora_os_ajustes(casa):
    cliente, obra, _ = casa
    criar_meta(cliente, obra)
    p = _gerar(cliente, obra)
    alv = next(x for x in p["tarefas"] if x["nome"] == "Alvenaria e revestimento")
    ok(cliente.patch(f"/api/tarefas/{alv['id']}", json={"duracao": 9}))
    novo = _gerar(cliente, obra, substituir=True, manter_ajustes=False)
    assert next(x for x in novo["tarefas"] if x["nome"] == "Alvenaria e revestimento")["duracao"] != 9
