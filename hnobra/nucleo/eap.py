"""Estrutura da EAP: até 4 níveis, numeração sempre calculada a partir da posição.

As funções são puras: recebem a lista de nós e devolvem outra, com `pai` e `ordem` ajustados
(ordem contígua a partir de 0 dentro de cada pai). Quem grava no banco é `hnobra.dados.obras`.
"""

from dataclasses import dataclass, replace

NIVEIS = 4


class ErroEAP(ValueError):
    """Operação que quebraria a estrutura; a mensagem vai para o usuário."""


@dataclass(frozen=True)
class No:
    id: str
    pai: str | None
    ordem: int
    tipo: str  # "grupo" (etapa, subetapa, grupo) ou "item"


def _indice(nos: list[No]) -> dict[str | None, list[No]]:
    """Filhos de cada pai, já em ordem. Montado uma vez por operação, para a EAP grande não ficar lenta."""
    indice: dict[str | None, list[No]] = {}
    for n in sorted(nos, key=lambda n: n.ordem):
        indice.setdefault(n.pai, []).append(n)
    return indice


def _filhos(nos: list[No], pai: str | None) -> list[No]:
    return sorted((n for n in nos if n.pai == pai), key=lambda n: n.ordem)


def _por_id(nos: list[No], id: str) -> No:
    for n in nos:
        if n.id == id:
            return n
    raise ErroEAP("item não encontrado na EAP")


def nivel(nos: list[No], id: str | None) -> int:
    """Etapa = 1; None (raiz) = 0."""
    pais = {n.id: n.pai for n in nos}
    n = 0
    while id is not None:
        if id not in pais:
            raise ErroEAP("item não encontrado na EAP")
        id = pais[id]
        n += 1
    return n


def _altura(nos: list[No], id: str) -> int:
    """Níveis ocupados pelo nó e sua descendência (item ou grupo vazio = 1)."""
    indice = _indice(nos)

    def medir(i: str) -> int:
        return 1 + max((medir(f.id) for f in indice.get(i, ())), default=0)

    return medir(id)


def _descendentes(nos: list[No], id: str) -> set[str]:
    indice = _indice(nos)
    achados: set[str] = set()
    pilha = [id]
    while pilha:
        for f in indice.get(pilha.pop(), ()):
            achados.add(f.id)
            pilha.append(f.id)
    return achados


def _validar(nos: list[No], pai: str | None, tipo: str, altura: int) -> None:
    if pai is None:
        if tipo == "item":
            raise ErroEAP("o item precisa ficar dentro de uma etapa")
    elif _por_id(nos, pai).tipo == "item":
        raise ErroEAP("um item não pode ter filhos; escolha uma etapa ou um grupo")
    # um grupo precisa de pelo menos um nível abaixo dele para receber itens
    necessario = nivel(nos, pai) + altura + (1 if tipo == "grupo" and altura == 1 else 0)
    if necessario > NIVEIS:
        raise ErroEAP(f"a EAP tem no máximo {NIVEIS} níveis (etapa, subetapa, grupo, item)")


def _encaixar(nos: list[No], no: No, posicao: int | None) -> list[No]:
    """Põe `no` entre os irmãos na posição pedida (None = fim) e deixa as ordens contíguas."""
    outros = [n for n in nos if n.id != no.id]
    irmaos = _filhos(outros, no.pai)
    posicao = len(irmaos) if posicao is None else max(0, min(posicao, len(irmaos)))
    irmaos.insert(posicao, no)
    novas = {n.id: i for i, n in enumerate(irmaos)}
    return [replace(n, ordem=novas[n.id]) if n.id in novas else n for n in outros + [no]]


def _recontar(nos: list[No], pai: str | None) -> list[No]:
    novas = {n.id: i for i, n in enumerate(_filhos(nos, pai))}
    return [replace(n, ordem=novas[n.id]) if n.id in novas else n for n in nos]


def inserir(nos: list[No], id: str, pai: str | None, tipo: str, posicao: int | None = None) -> list[No]:
    _validar(nos, pai, tipo, 1)
    return _encaixar(nos, No(id, pai, 0, tipo), posicao)


def mover(nos: list[No], id: str, novo_pai: str | None, posicao: int | None) -> list[No]:
    no = _por_id(nos, id)
    if novo_pai == id or novo_pai in _descendentes(nos, id):
        raise ErroEAP("não dá para mover um grupo para dentro dele mesmo")
    _validar(nos, novo_pai, no.tipo, _altura(nos, id))
    pai_antigo = no.pai
    nos = _encaixar(nos, replace(no, pai=novo_pai), posicao)
    return _recontar(nos, pai_antigo) if pai_antigo != novo_pai else nos


def excluir(nos: list[No], id: str) -> list[No]:
    no = _por_id(nos, id)
    fora = {id} | _descendentes(nos, id)
    return _recontar([n for n in nos if n.id not in fora], no.pai)


def em_ordem(nos: list[No]) -> list[No]:
    """Nós na ordem de leitura da planilha (pai antes dos filhos)."""
    indice = _indice(nos)
    saida: list[No] = []

    def descer(pai: str | None) -> None:
        for n in indice.get(pai, ()):
            saida.append(n)
            descer(n.id)

    descer(None)
    return saida


def numerar(nos: list[No]) -> dict[str, str]:
    indice = _indice(nos)
    numeros: dict[str, str] = {}

    def descer(pai: str | None, prefixo: str) -> None:
        for i, n in enumerate(indice.get(pai, ()), start=1):
            numeros[n.id] = f"{prefixo}{i}"
            descer(n.id, f"{prefixo}{i}.")

    descer(None, "")
    return numeros
