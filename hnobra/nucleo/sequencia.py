"""Sequência construtiva: liga as tarefas de um cronograma gerado como numa obra de verdade.

Cada tarefa é reconhecida pela etapa (pelo nome dela e das etapas acima) e as etapas se ligam por uma lógica
construtiva padrão, com frentes em paralelo: a alvenaria começa durante a estrutura, as instalações embutidas
acompanham a alvenaria, o revestimento entra quando há parede pronta, e assim por diante. Ligações início-início
levam defasagem proporcional à duração da tarefa anterior. É um rascunho para ajustar, não uma regra fixa.
"""

from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass

# Ordem construtiva das etapas e as palavras que as reconhecem (sem acento, minúsculas). A primeira que casar vale,
# por isso as mais específicas vêm antes (ex.: "estrutura metálica de cobertura" é cobertura, não estrutura).
CATEGORIAS: list[tuple[str, tuple[str, ...]]] = [
    ("preliminares", ("preliminar", "canteiro", "mobiliza", "provisori", "locacao da obra", "tapume")),
    ("demolicao", ("demoli", "remoc", "retirada", "desmonte")),
    ("movimento", ("movimento de terra", "movimentacao de terra", "terraplen", "terraplan", "escavac", "aterro")),
    ("cobertura", ("cobertura", "telhado", "telhamento", "telha", "calha", "rufo")),
    ("fundacao", ("fundac", "sapata", "estaca", "baldrame", "radier", "bloco de coroamento")),
    ("eletrica", ("eletric", "iluminac", "luminari", "spda", "dados", "cabeamento", "quadro de distribuicao")),
    ("hidro", ("hidr", "sanitari", "esgoto", "agua fria", "agua quente", "pluvia", "incendio")),
    ("externos", ("fossa", "sumidouro", "filtro anaerobio", "urbaniza", "paisagis", "grama", "muro", "calcada externa")),
    ("estrutura", ("estrutura", "pilar", "viga", "laje", "concreto armado", "superestrutura", "armac", "forma")),
    ("alvenaria", ("alvenaria", "vedacao", "verga", "parede de", "drywall")),
    ("revestimento", ("revestimento", "chapisco", "emboco", "reboco", "massa unica", "contrapiso", "azulejo")),
    ("forro", ("forro",)),
    ("esquadrias", ("esquadria", "porta", "janela", "serralheria", "gradil", "portao", "vidro", "basculante")),
    ("piso", ("piso", "pavimenta", "soleira", "rodape", "calcada")),
    ("loucas", ("louca", "metais", "bancada", "bacia", "lavatorio")),
    ("pintura", ("pintura", "textura", "epoxi", "selador", "verniz")),
    ("finais", ("limpeza", "servicos finais", "entrega", "desmobiliza")),
]
ORDEM = [c for c, _ in CATEGORIAS]

# (antes, depois, tipo, defasagem como fração da duração da tarefa anterior; só vale em II)
REGRAS: list[tuple[str, str, str, float]] = [
    ("preliminares", "demolicao", "II", 0.4),
    ("preliminares", "movimento", "TI", 0),
    ("preliminares", "fundacao", "TI", 0),
    ("demolicao", "fundacao", "II", 0.5),
    ("movimento", "fundacao", "II", 0.5),
    ("fundacao", "estrutura", "II", 0.5),
    ("fundacao", "externos", "TI", 0),
    ("estrutura", "alvenaria", "II", 0.4),
    ("alvenaria", "eletrica", "II", 0.5),
    ("alvenaria", "hidro", "II", 0.5),
    ("estrutura", "cobertura", "TI", 0),
    ("alvenaria", "cobertura", "TI", 0),
    ("alvenaria", "revestimento", "II", 0.6),
    ("eletrica", "revestimento", "II", 0.2),
    ("hidro", "revestimento", "II", 0.2),
    ("cobertura", "forro", "TI", 0),
    ("revestimento", "forro", "II", 0.4),
    ("revestimento", "esquadrias", "II", 0.5),
    ("cobertura", "piso", "TI", 0),
    ("revestimento", "piso", "II", 0.5),
    ("hidro", "loucas", "TI", 0),
    ("revestimento", "loucas", "TI", 0),
    ("revestimento", "pintura", "TI", 0),
    ("forro", "pintura", "TI", 0),
    ("piso", "pintura", "II", 0.3),
]


@dataclass(frozen=True)
class Tarefa:
    id: str
    categoria: str
    duracao: int


@dataclass(frozen=True)
class Ligacao:
    de: str
    para: str
    tipo: str
    defasagem: int


def _chave(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def categoria(nomes: list[str]) -> str:
    """Etapa da tarefa pelo nome dela e, se não bastar, pelo das etapas acima (do mais perto ao mais longe)."""
    for nome in nomes:
        alvo = _chave(nome)
        for cat, palavras in CATEGORIAS:
            if any(p in alvo for p in palavras):
                return cat
    return "outro"


def ligacoes(tarefas: list[Tarefa]) -> list[Ligacao]:
    """Ligações entre as tarefas, na ordem dada (a do orçamento). Tarefas da mesma etapa ficam em série; as de
    etapa desconhecida seguem a anterior; ninguém fica solto: sem antes, liga à anterior; sem depois, à de
    serviços finais ou à seguinte (só início-início para a frente não conta: o fim da tarefa ficaria solto)."""
    if not tarefas:
        return []
    por_cat: dict[str, list[Tarefa]] = {}
    for t in tarefas:
        por_cat.setdefault(t.categoria, []).append(t)
    saida: dict[tuple[str, str], Ligacao] = {}

    def ligar(de: Tarefa, para: Tarefa, tipo: str, defasagem: int = 0) -> None:
        if de.id != para.id and (de.id, para.id) not in saida and (para.id, de.id) not in saida:
            saida[(de.id, para.id)] = Ligacao(de.id, para.id, tipo, defasagem)

    for lista in por_cat.values():               # mesma etapa: em série
        for a, b in zip(lista, lista[1:]):
            ligar(a, b, "TI")
    for antes, depois, tipo, fracao in REGRAS:
        if antes in por_cat and depois in por_cat:
            if tipo == "II":
                a = por_cat[antes][0]
                ligar(a, por_cat[depois][0], "II", max(1, math.ceil(a.duracao * fracao)))
            else:
                ligar(por_cat[antes][-1], por_cat[depois][0], tipo)
    finais = por_cat.get("finais", [])
    com_antes = {l.para for l in saida.values()}
    for i, t in enumerate(tarefas[1:], start=1):  # sem antes: depois da anterior na ordem
        if t.id not in com_antes and not (t.categoria == "preliminares"):
            ligar(tarefas[i - 1], t, "TI")
    # "depois" que segura o fim: só II não basta (a tarefa poderia acabar depois da obra)
    com_depois = {l.de for l in saida.values() if l.tipo != "II"}
    ultima = finais[-1] if finais else tarefas[-1]
    for i, t in enumerate(tarefas):               # sem depois: antes dos serviços finais (ou da seguinte)
        if t.id in com_depois or t.id == ultima.id:
            continue
        if finais and t.categoria != "finais":
            ligar(t, finais[0], "TI")
        elif i + 1 < len(tarefas):
            ligar(t, tarefas[i + 1], "TI")
    return list(saida.values())
