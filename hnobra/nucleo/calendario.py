"""Calendário da obra: jornada por dia da semana, feriados e período chuvoso.

A linha do tempo numera só os dias em que a obra trabalha (0 = primeiro dia útil a partir do início). Cada dia
rende uma fração de dia cheio: horas do dia ÷ maior jornada da semana (sábado de 4 h rende 0,5) e, nas tarefas
externas, vezes o fator do período chuvoso. Uma tarefa de D dias termina quando os rendimentos somam D.
"""

from bisect import bisect_left
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
import unicodedata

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
# Datas fixas por estado (lei estadual) e por capital (aniversário e padroeiro). Feriados móveis municipais
# (Corpus Christi, por exemplo) e os das demais cidades a obra cadastra no próprio calendário.
_ESTADUAIS = {
    "AC": ((6, 15, "Aniversário do Acre"), (8, 6, "Início da Revolução Acreana"), (11, 17, "Tratado de Petrópolis")),
    "AL": ((6, 24, "São João"), (6, 29, "São Pedro"), (9, 16, "Emancipação política de Alagoas")),
    "AM": ((9, 5, "Elevação do Amazonas a província"),),
    "AP": ((3, 19, "São José"), (9, 13, "Criação do Território do Amapá")),
    "BA": ((7, 2, "Independência da Bahia"),),
    "CE": ((3, 19, "São José"), (3, 25, "Data Magna do Ceará")),
    "DF": ((11, 30, "Dia do Evangélico"),),
    "MA": ((7, 28, "Adesão do Maranhão à Independência"),),
    "MS": ((10, 11, "Criação do Estado de Mato Grosso do Sul"),),
    "PA": ((8, 15, "Adesão do Grão-Pará à Independência"),),
    "PB": ((8, 5, "Fundação do Estado da Paraíba"),),
    "PE": ((3, 6, "Data Magna de Pernambuco"),),
    "PI": ((10, 19, "Dia do Piauí"),),
    "PR": ((12, 19, "Emancipação política do Paraná"),),
    "RJ": ((4, 23, "São Jorge"),),
    "RN": ((10, 3, "Mártires de Cunhaú e Uruaçu"),),
    "RO": ((1, 4, "Criação do Estado de Rondônia"), (6, 18, "Dia do Evangélico")),
    "RR": ((10, 5, "Criação do Estado de Roraima"),),
    "RS": ((9, 20, "Revolução Farroupilha"),),
    "SE": ((7, 8, "Emancipação política de Sergipe"),),
    "SP": ((7, 9, "Revolução Constitucionalista"),),
    "TO": ((3, 18, "Autonomia do Tocantins"), (9, 8, "Nossa Senhora da Natividade"), (10, 5, "Criação do Tocantins")),
}
_MUNICIPAIS = {
    ("AC", "rio branco"): ((12, 28, "Aniversário de Rio Branco"),),
    ("AL", "maceio"): ((8, 27, "Nossa Senhora dos Prazeres"), (12, 8, "Nossa Senhora da Conceição")),
    ("AM", "manaus"): ((10, 24, "Aniversário de Manaus"), (12, 8, "Nossa Senhora da Conceição")),
    ("AP", "macapa"): ((2, 4, "Aniversário de Macapá"),),
    ("BA", "salvador"): ((6, 24, "São João"), (12, 8, "Nossa Senhora da Conceição da Praia")),
    ("CE", "fortaleza"): ((8, 15, "Nossa Senhora da Assunção"),),
    ("ES", "vitoria"): ((9, 8, "Aniversário de Vitória"),),
    ("GO", "goiania"): ((10, 24, "Aniversário de Goiânia"),),
    ("MA", "sao luis"): ((9, 8, "Aniversário de São Luís"), (12, 8, "Nossa Senhora da Conceição")),
    ("MG", "belo horizonte"): ((8, 15, "Assunção de Nossa Senhora"), (12, 8, "Imaculada Conceição")),
    ("MS", "campo grande"): ((8, 26, "Aniversário de Campo Grande"),),
    ("MT", "cuiaba"): ((4, 8, "Aniversário de Cuiabá"),),
    ("PA", "belem"): ((1, 12, "Aniversário de Belém"), (12, 8, "Nossa Senhora da Conceição")),
    ("PB", "joao pessoa"): ((8, 5, "Nossa Senhora das Neves"),),
    ("PE", "recife"): ((6, 24, "São João"), (7, 16, "Nossa Senhora do Carmo"), (12, 8, "Nossa Senhora da Conceição")),
    ("PI", "teresina"): ((8, 16, "Aniversário de Teresina"),),
    ("PR", "curitiba"): ((9, 8, "Nossa Senhora da Luz dos Pinhais"),),
    ("RJ", "rio de janeiro"): ((1, 20, "São Sebastião"),),
    ("RN", "natal"): ((1, 6, "Santos Reis"), (11, 21, "Nossa Senhora da Apresentação")),
    ("RO", "porto velho"): ((10, 2, "Aniversário de Porto Velho"),),
    ("RR", "boa vista"): ((7, 9, "Aniversário de Boa Vista"),),
    ("RS", "porto alegre"): ((2, 2, "Nossa Senhora dos Navegantes"),),
    ("SC", "florianopolis"): ((3, 23, "Aniversário de Florianópolis"),),
    ("SE", "aracaju"): ((3, 17, "Aniversário de Aracaju"), (12, 8, "Nossa Senhora da Conceição")),
    ("SP", "sao paulo"): ((1, 25, "Aniversário de São Paulo"),),
    ("TO", "palmas"): ((5, 20, "Aniversário de Palmas"),),
}
CAPITAIS = {"AC": "Rio Branco", "AL": "Maceió", "AM": "Manaus", "AP": "Macapá", "BA": "Salvador", "CE": "Fortaleza",
            "DF": "Brasília", "ES": "Vitória", "GO": "Goiânia", "MA": "São Luís", "MG": "Belo Horizonte",
            "MS": "Campo Grande", "MT": "Cuiabá", "PA": "Belém", "PB": "João Pessoa", "PE": "Recife", "PI": "Teresina",
            "PR": "Curitiba", "RJ": "Rio de Janeiro", "RN": "Natal", "RO": "Porto Velho", "RR": "Boa Vista",
            "RS": "Porto Alegre", "SC": "Florianópolis", "SE": "Aracaju", "SP": "São Paulo", "TO": "Palmas"}

# Período chuvoso típico por estado (meses em que o serviço externo rende menos) e exceções por cidade.
_NORDESTE_NORTE = (1, 2, 3, 4, 5)
_LITORAL_LESTE = (4, 5, 6, 7)
_CENTRO_SUDESTE = (1, 2, 3, 11, 12)
_CHUVA_UF = {
    "PI": _NORDESTE_NORTE, "CE": _NORDESTE_NORTE, "MA": _NORDESTE_NORTE, "PA": _NORDESTE_NORTE,
    "AM": (1, 2, 3, 4, 5, 12), "AP": (1, 2, 3, 4, 5, 6), "AC": (1, 2, 3, 4, 11, 12), "RO": (1, 2, 3, 4, 11, 12),
    "TO": (1, 2, 3, 4, 11, 12), "RR": (5, 6, 7, 8),
    "RN": _LITORAL_LESTE, "PB": _LITORAL_LESTE, "PE": _LITORAL_LESTE, "AL": _LITORAL_LESTE, "SE": _LITORAL_LESTE,
    "BA": _CENTRO_SUDESTE, "DF": _CENTRO_SUDESTE, "GO": _CENTRO_SUDESTE, "MT": _CENTRO_SUDESTE,
    "MS": _CENTRO_SUDESTE, "MG": _CENTRO_SUDESTE, "ES": _CENTRO_SUDESTE, "RJ": _CENTRO_SUDESTE, "SP": _CENTRO_SUDESTE,
    "PR": (), "SC": (), "RS": (),
}
_CHUVA_CIDADE = {("BA", "salvador"): _LITORAL_LESTE}
_MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


def _cidade(municipio: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", municipio or "").encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def periodo_chuvoso(uf: str, municipio: str) -> tuple[tuple[int, ...], str]:
    """Meses chuvosos típicos da região da obra e o texto que explica a escolha. Sem dado, padrão do programa."""
    uf = (uf or "").strip().upper()
    meses = _CHUVA_CIDADE.get((uf, _cidade(municipio)), _CHUVA_UF.get(uf))
    if meses is None:
        return tuple(sorted(CHUVA_MESES_PADRAO)), "região sem dado: padrão do programa, confira"
    if not meses:
        return (), "chuva distribuída no ano todo: sem período chuvoso fixo; cadastre os dias parados"
    ordem = sorted(meses, key=lambda m: (m < 7) if any(x >= 10 for x in meses) else 0)
    return tuple(sorted(meses)), f"chuva de {_MESES[ordem[0] - 1]} a {_MESES[ordem[-1] - 1]}"


def feriados(ano: int, uf: str, municipio: str) -> list[tuple[date, str, str]]:
    """Feriados pré-carregados do ano: (data, nome, âmbito). Pontos facultativos (Carnaval, Corpus Christi) ficam
    de fora: a obra cadastra os dias em que de fato não trabalha."""
    lista = [(date(ano, m, d), nome, "nacional") for m, d, nome in _NACIONAIS]
    lista.append((pascoa(ano) - timedelta(days=2), "Paixão de Cristo", "nacional"))
    uf = (uf or "").strip().upper()
    lista += [(date(ano, m, d), nome, "estadual") for m, d, nome in _ESTADUAIS.get(uf, ())]
    chave = (uf, _cidade(municipio))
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
