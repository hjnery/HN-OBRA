"""Plano de suprimentos: do consumo dia a dia de um insumo aos pedidos de compra.

Regra (especificação, "Cálculo da necessidade"): o pedido cobre a janela de consumo da família, arredondada para
o lote de compra, e é feito prazo de entrega + margem de segurança antes do dia em que o material precisa estar
na obra. Prazos em dias corridos. O que já foi pedido cobre o começo do consumo; a sobra de um lote abate do
pedido seguinte.
"""

import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal

from hnobra.nucleo.dinheiro import Modo, arredondar

ZERO = Decimal(0)
_FIO = Decimal("1e-9")  # resíduo de dízima: abaixo disso não é falta de material
# pedido abaixo desta fração do total, com outro pedido depois, é compra local (balcão), um dia antes do uso
PEDIDO_LOCAL = Decimal("0.05")


@dataclass(frozen=True)
class Parametros:
    prazo: int      # dias corridos entre pedir e receber
    margem: int     # dias de segurança antes da necessidade
    janela: int     # dias de consumo que um pedido cobre; 0 = tudo de uma vez
    lote: Decimal   # múltiplo de compra na unidade do insumo; 0 = sem arredondar

    def __post_init__(self):
        if self.prazo < 0 or self.margem < 0 or self.janela < 0 or self.lote < 0:
            raise ValueError("prazo, margem, janela e lote não podem ser negativos")


@dataclass(frozen=True)
class Pedido:
    pedir_em: date
    na_obra: date
    quantidade: Decimal
    percentual: Decimal  # do total previsto
    saldo: Decimal       # o que ainda falta comprar depois deste pedido
    local: bool = False  # quantidade ínfima antes do consumo principal: compra no balcão, sem prazo nem margem


@dataclass(frozen=True)
class Situacao:
    total: Decimal
    pedido: Decimal
    saldo: Decimal
    pct_pedido: Decimal
    pct_falta: Decimal


def _pct(parte: Decimal, total: Decimal) -> Decimal:
    return arredondar(parte * 100 / total, 2, Modo.ARREDONDAR) if total else Decimal("0.00")


def arredondar_lote(quantidade: Decimal, lote: Decimal) -> Decimal:
    """Sobe para o múltiplo do lote (saco, milheiro, meio m³). Lote 0 mantém a quantidade."""
    if lote <= 0 or quantidade <= 0:
        return max(quantidade, ZERO)
    return (quantidade / lote).to_integral_value(rounding=ROUND_CEILING) * lote


def situacao(total: Decimal, pedidos_feitos: list[Decimal]) -> Situacao:
    """Total previsto, já pedido, saldo a comprar e a % que falta."""
    pedido = sum(pedidos_feitos, ZERO)
    saldo = max(total - pedido, ZERO)
    return Situacao(total, pedido, saldo, _pct(min(pedido, total), total), _pct(saldo, total))


def pedidos(consumo: list[tuple[date, Decimal]], p: Parametros, ja_pedido: Decimal = ZERO) -> list[Pedido]:
    """Pedidos que faltam fazer para cobrir o consumo `[(dia, quantidade)]`, em ordem de data."""
    por_dia: dict[date, Decimal] = {}
    for dia, quantidade in consumo:
        por_dia[dia] = por_dia.get(dia, ZERO) + quantidade
    dias = sorted(d for d, q in por_dia.items() if q > 0)
    total = sum((por_dia[d] for d in dias), ZERO)
    estoque, comprado, saida = ja_pedido, ja_pedido, []
    for n, dia in enumerate(dias):
        if estoque + _FIO < por_dia[dia]:
            fim = dia + timedelta(days=p.janela - 1) if p.janela else dias[-1]
            necessidade = sum((por_dia[d] for d in dias[n:] if d <= fim), ZERO) - estoque
            quantidade = arredondar_lote(necessidade, p.lote)
            estoque += quantidade
            comprado += quantidade
            saida.append(Pedido(dia - timedelta(days=p.prazo + p.margem), dia, quantidade, _pct(quantidade, total),
                                max(total - comprado, ZERO)))
        estoque -= por_dia[dia]
    for n, q in enumerate(saida[:-1]):
        if q.quantidade < total * PEDIDO_LOCAL:
            saida[n] = Pedido(q.na_obra - timedelta(days=1), q.na_obra, q.quantidade, q.percentual, q.saldo, True)
    return saida


def consumo_semanal(consumo: list[tuple[date, Decimal]]) -> list[tuple[date, Decimal]]:
    """Consumo somado por semana (a segunda-feira identifica a semana), sem pular semanas vazias no meio."""
    semanas: dict[date, Decimal] = {}
    for dia, quantidade in consumo:
        segunda = dia - timedelta(days=dia.weekday())
        semanas[segunda] = semanas.get(segunda, ZERO) + quantidade
    if not semanas:
        return []
    saida, segunda = [], min(semanas)
    while segunda <= max(semanas):
        saida.append((segunda, semanas.get(segunda, ZERO)))
        segunda += timedelta(weeks=1)
    return saida


def data_de_contratar(inicio: date, antecedencia: int, prazo: int) -> date:
    """Início da tarefa − antecedência de contratação − prazo de fabricação ou mobilização (dias corridos)."""
    if antecedencia < 0 or prazo < 0:
        raise ValueError("antecedência e prazo não podem ser negativos")
    return inicio - timedelta(days=antecedencia + prazo)


# ---------------------------------------------------------------- famílias de insumo

@dataclass(frozen=True)
class Familia:
    chave: str
    nome: str
    prazo: int
    margem: int
    janela: int
    lotes: tuple[tuple[str, str], ...]  # (unidade do insumo, lote nessa unidade)
    lote_nome: str
    comeca: tuple[str, ...] = ()        # o nome do insumo começa com
    contem: tuple[str, ...] = ()        # ou contém


# Parâmetros iniciais da especificação ("Parâmetros por família"): propostas para calibrar, todas editáveis.
FAMILIAS = (
    Familia("cimento", "Cimento e argamassa industrializada", 2, 2, 14, (("KG", "50"), ("SC", "1")), "saco de 50 kg",
            ("CIMENTO PORTLAND", "ARGAMASSA INDUSTRIALIZADA", "ARGAMASSA COLANTE", "ARGAMASSA PRONTA")),
    Familia("areia_brita", "Areia e brita", 1, 2, 14, (("M3", "1"),), "m³ (caminhão)",
            ("AREIA", "BRITA", "PEDRA BRITADA", "PEDRISCO", "SEIXO", "PO DE PEDRA")),
    Familia("aco", "Aço (corte e dobra)", 10, 2, 14, (("KG", "1"),), "kg por bitola",
            ("ACO CA", "VERGALHAO", "TELA DE ACO SOLDADA", "ARMACAO")),
    Familia("blocos", "Blocos e tijolos", 5, 2, 14, (("UN", "1000"), ("MIL", "1")), "milheiro",
            ("BLOCO", "TIJOLO")),
    Familia("concreto", "Concreto usinado", 2, 1, 7, (("M3", "0.5"),), "m³ (programação com a usina)",
            (), ("CONCRETO USINADO",)),
    Familia("ceramica", "Revestimento cerâmico", 10, 3, 0, (("M2", "1"),), "caixa (m²)",
            ("REVESTIMENTO CERAMICO", "PISO CERAMICO", "PORCELANATO", "AZULEJO", "PLACA CERAMICA", "PISO EM PORCELANATO",
             "PASTILHA")),
    Familia("loucas", "Louças e metais", 10, 3, 0, (("UN", "1"),), "unidade",
            ("BACIA SANITARIA", "VASO SANITARIO", "LAVATORIO", "TORNEIRA", "CUBA", "CHUVEIRO", "MICTORIO", "TANQUE DE LOUCA",
             "REGISTRO DE PRESSAO", "REGISTRO DE GAVETA", "DUCHA", "SIFAO", "MISTURADOR")),
    Familia("esquadrias", "Esquadrias sob medida", 40, 5, 0, (("UN", "1"), ("CJ", "1")), "conjunto",
            ("PORTA", "JANELA", "ESQUADRIA", "KIT PORTA", "PORTAO", "BASCULANTE", "GUARDA-CORPO")),
    Familia("perfil", "Perfis e tubos de aço de estoque", 7, 3, 0, (), "peça de 6 m",
            ("PERFIL \"U\" ENRIJECIDO", "PERFIL U ENRIJECIDO", "PERFIL \"Z\"", "PERFIL Z ", "PERFIL \"U\" SIMPLES",
             "PERFIL U SIMPLES", "TUBO DE ACO", "TUBO ACO", "METALON", "CANTONEIRA")),
    Familia("metalica", "Estrutura metálica", 45, 5, 0, (), "conjunto",
            ("ESTRUTURA METALICA", "PERFIL \"I\"", "PERFIL \"U\"", "PERFIL I", "PERFIL U", "TRELICA METALICA"),
            ("ESTRUTURA METALICA",)),
    Familia("elevador", "Elevador", 120, 10, 0, (("UN", "1"),), "unidade", ("ELEVADOR",)),
    Familia("outros", "Outros materiais", 3, 2, 14, (), "sem lote"),
)
FAMILIA = {f.chave: f for f in FAMILIAS}


def _normal(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFD", texto).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.upper().split())


def familia_de(descricao: str) -> str:
    """Família do insumo pelo nome; o que não se reconhece cai em "outros" (o usuário pode trocar)."""
    nome = _normal(descricao)
    for f in FAMILIAS:
        if any(nome.startswith(c) for c in f.comeca) or any(c in nome for c in f.contem):
            return f.chave
    return "outros"


def lote_da_familia(chave: str, unidade: str) -> Decimal:
    """Lote da família na unidade do insumo; unidade que a família não prevê fica sem lote."""
    alvo = _normal(unidade.replace("³", "3").replace("²", "2"))
    return next((Decimal(lote) for un, lote in FAMILIA[chave].lotes if un == alvo), ZERO)
