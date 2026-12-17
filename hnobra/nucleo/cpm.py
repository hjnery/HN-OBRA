"""Método do caminho crítico (CPM) com dependências TI, II, TT e IT e defasagem em dias úteis.

O tempo é contado em instantes inteiros de dia útil: 0 é a manhã do primeiro dia; uma tarefa de 3 dias que começa
em 0 termina em 3 (ocupa os dias 0, 1 e 2). A conversão para datas fica em `hnobra.nucleo.calendario`.

  TI (término → início)   sucessora começa ≥ término da predecessora + defasagem
  II (início → início)    sucessora começa ≥ início da predecessora + defasagem
  TT (término → término)  sucessora termina ≥ término da predecessora + defasagem
  IT (início → término)   sucessora termina ≥ início da predecessora + defasagem

`fim(tarefa, início)` devolve o término de uma tarefa que começa em `início`. O padrão é início + duração; o
calendário passa outra função quando há dias que rendem menos (sábado de meia jornada, chuva em tarefa externa).
Ela precisa ser não decrescente e nunca menor que início + duração.

Crítica é a tarefa sem folga ou que está no caminho mais longo (a cadeia de predecessoras que define o término).
Com dias que rendem menos, uma tarefa do caminho mais longo pode ter 1 dia de folga (terminar no sábado de meia
jornada não atrasa quem só começa na segunda): continua crítica, porque é ela que comanda o prazo.
"""

from dataclasses import dataclass

TIPOS = ("TI", "II", "TT", "IT")


@dataclass(frozen=True)
class Tarefa:
    id: str
    duracao: int  # dias de trabalho; 0 = marco
    nao_antes: int | None = None  # restrição "não iniciar antes de" (instante)
    limite: int | None = None  # "data limite": instante máximo de término


@dataclass(frozen=True)
class Dependencia:
    de: str  # predecessora
    para: str  # sucessora
    tipo: str
    defasagem: int = 0


@dataclass(frozen=True)
class Datas:
    inicio_cedo: int
    termino_cedo: int
    inicio_tarde: int
    termino_tarde: int
    folga_total: int
    folga_livre: int
    critica: bool
    restricao_domina: bool  # a restrição, e não a lógica, define o início; ou a data limite foi estourada


@dataclass(frozen=True)
class Resultado:
    tarefas: dict[str, Datas]
    prazo: int


class Ciclo(ValueError):
    """Dependência circular; `tarefas` traz os ids do ciclo, na ordem."""

    def __init__(self, tarefas: list[str]):
        super().__init__("dependência circular entre as tarefas: " + " → ".join(tarefas + tarefas[:1]))
        self.tarefas = tarefas


def _ordem(ids: list[str], deps: list[Dependencia]) -> list[str]:
    """Ordem em que toda predecessora vem antes da sucessora (Kahn); levanta Ciclo se não existe."""
    sucessoras: dict[str, list[str]] = {i: [] for i in ids}
    faltam = {i: 0 for i in ids}
    for d in deps:
        sucessoras[d.de].append(d.para)
        faltam[d.para] += 1
    fila = [i for i in ids if faltam[i] == 0]
    ordem = []
    while fila:
        atual = fila.pop(0)
        ordem.append(atual)
        for s in sucessoras[atual]:
            faltam[s] -= 1
            if faltam[s] == 0:
                fila.append(s)
    if len(ordem) < len(ids):
        raise Ciclo(_achar_ciclo([i for i in ids if faltam[i] > 0], sucessoras))
    return ordem


def _achar_ciclo(presas: list[str], sucessoras: dict[str, list[str]]) -> list[str]:
    """Um ciclo entre as tarefas que a ordenação não conseguiu liberar (busca em profundidade sem recursão)."""
    presas_set = set(presas)
    visitadas: set[str] = set()
    for partida in presas:
        if partida in visitadas:
            continue
        caminho, posicao = [partida], {partida: 0}
        pilha = [iter(sucessoras[partida])]
        while pilha:
            for s in pilha[-1]:
                if s not in presas_set:
                    continue
                if s in posicao:
                    return caminho[posicao[s]:]
                if s not in visitadas:
                    posicao[s] = len(caminho)
                    caminho.append(s)
                    pilha.append(iter(sucessoras[s]))
                    break
            else:
                pilha.pop()
                feito = caminho.pop()
                del posicao[feito]
                visitadas.add(feito)
    return presas  # não acontece: se sobrou tarefa presa, há ciclo


def calcular(tarefas: list[Tarefa], deps: list[Dependencia], fim=None) -> Resultado:
    por_id = {t.id: t for t in tarefas}
    for d in deps:
        if d.tipo not in TIPOS:
            raise ValueError(f"tipo de dependência desconhecido: {d.tipo}")
        if d.de not in por_id or d.para not in por_id:
            raise ValueError("dependência aponta para tarefa que não existe")
    ordem = _ordem([t.id for t in tarefas], deps)

    def termino(t: Tarefa, inicio: int) -> int:
        return inicio + t.duracao if fim is None or inicio < 0 else fim(t, inicio)

    def menor_inicio(t: Tarefa, alvo: int) -> int:
        """Menor início (≥ 0) com que a tarefa termina em `alvo` ou depois."""
        s = max(alvo - t.duracao, 0)
        while s > 0 and termino(t, s - 1) >= alvo:
            s -= 1
        return s

    def maior_inicio(t: Tarefa, alvo: int) -> int:
        """Maior início com que a tarefa termina até `alvo`."""
        s = alvo - t.duracao
        while termino(t, s) > alvo:
            s -= 1
        return s

    entram: dict[str, list[Dependencia]] = {i: [] for i in por_id}
    saem: dict[str, list[Dependencia]] = {i: [] for i in por_id}
    for d in deps:
        entram[d.para].append(d)
        saem[d.de].append(d)

    # ida: datas cedo
    ic: dict[str, int] = {}
    tc: dict[str, int] = {}
    pela_restricao: set[str] = set()
    mandam: dict[str, list[str]] = {}  # predecessoras que definem o início de cada tarefa
    for i in ordem:
        t = por_id[i]
        logico, exigem = 0, []
        for d in entram[i]:
            base = (tc if d.tipo in ("TI", "TT") else ic)[d.de] + d.defasagem
            exigem.append((base if d.tipo in ("TI", "II") else menor_inicio(t, base), d.de))
            logico = max(logico, exigem[-1][0])
        ic[i] = logico
        if t.nao_antes is not None and t.nao_antes > logico:
            ic[i] = t.nao_antes
            pela_restricao.add(i)
        else:
            mandam[i] = [de for inicio, de in exigem if inicio == logico]
        tc[i] = termino(t, ic[i])
    prazo = max(tc.values(), default=0)

    # caminho mais longo: de quem termina no prazo para trás, pelas predecessoras que definem cada início
    no_caminho: set[str] = set()
    pilha = [i for i in ordem if tc[i] == prazo]
    while pilha:
        i = pilha.pop()
        if i not in no_caminho:
            no_caminho.add(i)
            pilha.extend(mandam.get(i, []))

    # volta: datas tarde
    it: dict[str, int] = {}
    tt: dict[str, int] = {}
    for i in reversed(ordem):
        t = por_id[i]
        tarde = prazo
        for d in saem[i]:
            base = (it if d.tipo in ("TI", "II") else tt)[d.para] - d.defasagem
            tarde = min(tarde, base if d.tipo in ("TI", "TT") else termino(t, base))
        if t.limite is not None:
            tarde = min(tarde, t.limite)
        tt[i] = tarde
        it[i] = maior_inicio(t, tarde)

    saida: dict[str, Datas] = {}
    for t in tarefas:
        i = t.id
        livre = prazo - tc[i]
        for d in saem[i]:
            livre = min(livre, (ic if d.tipo in ("TI", "II") else tc)[d.para] - d.defasagem
                        - (tc if d.tipo in ("TI", "TT") else ic)[i])
        total = min(it[i] - ic[i], tt[i] - tc[i])
        estourou = t.limite is not None and tc[i] > t.limite
        saida[i] = Datas(ic[i], tc[i], it[i], tt[i], total, max(livre, 0), total <= 0 or i in no_caminho,
                         i in pela_restricao or estourou)
    return Resultado(saida, prazo)
