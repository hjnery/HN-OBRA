"""Calendário da obra: jornada por dia da semana, feriados e período chuvoso.

A linha do tempo numera só os dias em que a obra trabalha (0 = primeiro dia útil a partir do início). Cada dia
rende uma fração de dia cheio: horas do dia ÷ maior jornada da semana (sábado de 4 h rende 0,5) e, nas tarefas
externas, vezes o fator do período chuvoso. Uma tarefa de D dias termina quando os rendimentos somam D.
"""

from bisect import bisect_left
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

JORNADA_PADRAO = (Decimal(8),) * 5 + (Decimal(4), Decimal(0))  # segunda a domingo
CHUVA_MESES_PADRAO = (1, 2, 3, 4, 5)
_LIMITE_DIAS = 366 * 60  # proteção contra laço: nenhuma obra passa disso


def pascoa(ano: int) -> date:
    """Domingo de Páscoa (algoritmo de Meeus/Jones/Butcher, calendário gregoriano)."""
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes, dia = divmod(h + l - 7 * m + 114, 31)
    return date(ano, mes, dia + 1)


_NACIONAIS = ((1, 1, "Confraternização Universal"), (4, 21, "Tiradentes"), (5, 1, "Dia do Trabalhador"),
              (9, 7, "Independência do Brasil"), (10, 12, "Nossa Senhora Aparecida"), (11, 2, "Finados"),
              (11, 15, "Proclamação da República"), (11, 20, "Consciência Negra"), (12, 25, "Natal"))
_ESTADUAIS = {"PI": ((10, 19, "Dia do Piauí"),)}
_MUNICIPAIS = {("PI", "teresina"): ((8, 16, "Aniversário de Teresina"),)}


def feriados(ano: int, uf: str, municipio: str) -> list[tuple[date, str, str]]:
    """Feriados pré-carregados do ano: (data, nome, âmbito). Pontos facultativos (Carnaval, Corpus Christi) ficam
    de fora: a obra cadastra os dias em que de fato não trabalha."""
    lista = [(date(ano, m, d), nome, "nacional") for m, d, nome in _NACIONAIS]
    lista.append((pascoa(ano) - timedelta(days=2), "Paixão de Cristo", "nacional"))
    uf = (uf or "").strip().upper()
    lista += [(date(ano, m, d), nome, "estadual") for m, d, nome in _ESTADUAIS.get(uf, ())]
    chave = (uf, (municipio or "").strip().lower())
    lista += [(date(ano, m, d), nome, "municipal") for m, d, nome in _MUNICIPAIS.get(chave, ())]
    return sorted(lista)


@dataclass(frozen=True)
class Calendario:
    jornada: tuple[Decimal, ...]  # horas de segunda a domingo
    feriados: frozenset[date]
    chuva_meses: frozenset[int]
    chuva_fator: Decimal  # rendimento da tarefa externa no período chuvoso (0 < fator ≤ 1)

    def __post_init__(self):
        if len(self.jornada) != 7 or any(h < 0 or h > 24 for h in self.jornada):
            raise ValueError("a jornada precisa ter as horas de segunda a domingo, entre 0 e 24")
        if not any(self.jornada):
            raise ValueError("o calendário precisa ter pelo menos um dia de trabalho na semana")
        if not Decimal(0) < self.chuva_fator <= 1:
            raise ValueError("o fator do período chuvoso fica entre 0 (exclusive) e 1")

    @property
    def horas_dia_cheio(self) -> Decimal:
        return max(self.jornada)

    def horas(self, dia: date) -> Decimal:
        return Decimal(0) if dia in self.feriados else self.jornada[dia.weekday()]

    def rendimento(self, dia: date, externa: bool) -> Decimal:
        r = self.horas(dia) / self.horas_dia_cheio
        return r * self.chuva_fator if externa and dia.month in self.chuva_meses else r


class LinhaDoTempo:
    """Dias úteis numerados a partir do início da obra, com os rendimentos acumulados (cresce sob demanda)."""

    def __init__(self, calendario: Calendario, inicio: date):
        self.calendario = calendario
        self._proximo = inicio
        self._dias: list[date] = []
        self._acumulado = {False: [Decimal(0)], True: [Decimal(0)]}  # soma dos rendimentos dos dias 0..i−1
        self._crescer(1)

    def _crescer(self, quantos: int) -> None:
        cal = self.calendario
        while quantos > 0:
            dia = self._proximo
            self._proximo += timedelta(days=1)
            if cal.horas(dia) > 0:
                self._dias.append(dia)
                for externa in (False, True):
                    self._acumulado[externa].append(self._acumulado[externa][-1] + cal.rendimento(dia, externa))
                quantos -= 1
            if len(self._dias) > _LIMITE_DIAS:
                raise ValueError("cronograma longo demais para o calendário")

    def data(self, indice: int) -> date:
        if indice >= len(self._dias):
            self._crescer(indice - len(self._dias) + 1)
        return self._dias[max(indice, 0)]

    def indice(self, dia: date) -> int:
        """Número do primeiro dia útil em `dia` ou depois (0 se for antes do início)."""
        while self._dias[-1] < dia:
            self._crescer(30)
        return bisect_left(self._dias, dia)

    def corridos(self, instante: int, dias: int, de_termino: bool, para_termino: bool) -> int:
        """Instante que fica `dias` corridos depois de `instante` (defasagem de cura, secagem, entrega).

        `de_termino`: o instante é o término da predecessora (senão, o início). `para_termino`: o resultado é o
        término mínimo da sucessora (senão, o início mínimo). Entre o dia em que uma termina e o dia em que a
        outra começa passam `dias` dias corridos inteiros; com zero, o resultado é o da defasagem zero em dias úteis.
        """
        referencia = self.data(instante - 1) if de_termino and instante > 0 else self.data(instante)
        if de_termino and instante <= 0:
            referencia -= timedelta(days=1)
        alvo = referencia + timedelta(days=dias + (1 if de_termino and not para_termino else 0))
        indice = self.indice(alvo)
        return indice + 1 if de_termino and para_termino else indice

    def fim(self, inicio: int, duracao: int, externa: bool) -> int:
        """Instante em que termina uma tarefa de `duracao` dias que começa em `inicio`."""
        if duracao <= 0:
            return inicio
        self.data(inicio)
        acumulado = self._acumulado[externa]
        alvo = acumulado[inicio] + duracao
        while acumulado[-1] < alvo:
            self._crescer(max(duracao, 30))
        return bisect_left(acumulado, alvo, lo=inicio)

    def rendimentos(self, inicio: int, fim: int, externa: bool) -> list[tuple[date, Decimal]]:
        """(data, rendimento) de cada dia útil de `inicio` até `fim` (exclusive)."""
        if fim > inicio:
            self.data(fim - 1)
        acumulado = self._acumulado[externa]
        return [(self._dias[i], acumulado[i + 1] - acumulado[i]) for i in range(inicio, fim)]
