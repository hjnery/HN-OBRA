"""Resumo financeiro da obra e o lucro (parcela do BDI) que leva ao preço desejado.

O orçamento de venda chega dividido em parcelas, uma por tipo de BDI (geral, diferenciado), cada uma com o custo
direto e o preço de venda dos itens que usam aquele BDI. O lucro real estimado é

    lucro = preço de venda − tributos sobre o faturamento − custo real (meta) − despesas indiretas

com tributos = preço × (PIS + COFINS + ISS + CPRB) e despesas indiretas = custo direto da venda ×
[(1 + AC + S + R) × (1 + DF) − 1], as mesmas parcelas da fórmula do TCU usada no BDI.
"""

from dataclasses import dataclass
from decimal import Decimal

from hnobra.nucleo.bdi import ComponentesBDI
from hnobra.nucleo.dinheiro import Modo, arredondar

_CEM = Decimal(100)


@dataclass(frozen=True)
class Parcela:
    bdi: ComponentesBDI
    custo_direto: Decimal
    preco: Decimal


@dataclass(frozen=True)
class Resumo:
    custo_direto: Decimal
    preco_venda: Decimal
    valor_bdi: Decimal
    custo_meta: Decimal
    meta_estimado: bool  # True quando ainda não há orçamento meta e o custo real é o da venda
    tributos: Decimal
    despesas_indiretas: Decimal
    lucro: Decimal
    lucro_pct: Decimal | None


def _fator_indireto(c: ComponentesBDI) -> Decimal:
    return (1 + (c.adm_central + c.seguro_garantia + c.risco) / _CEM) * (1 + c.despesas_financeiras / _CEM)


def _dinheiro(valor: Decimal) -> Decimal:
    return arredondar(valor, 2, Modo.ARREDONDAR)


def resumir(parcelas: list[Parcela], custo_meta: Decimal | None) -> Resumo:
    custo = sum((p.custo_direto for p in parcelas), Decimal("0.00"))
    preco = sum((p.preco for p in parcelas), Decimal("0.00"))
    tributos = sum((_dinheiro(p.preco * p.bdi.tributos / _CEM) for p in parcelas), Decimal("0.00"))
    indiretas = sum((_dinheiro(p.custo_direto * (_fator_indireto(p.bdi) - 1)) for p in parcelas), Decimal("0.00"))
    real = custo if custo_meta is None else custo_meta
    lucro = preco - tributos - real - indiretas
    pct = arredondar(lucro * _CEM / preco, 2, Modo.ARREDONDAR) if preco else None
    return Resumo(custo, preco, preco - custo, real, custo_meta is None, tributos, indiretas, lucro, pct)


def _lucro_do_fator(fator_lucro: Decimal) -> Decimal:
    """(1 + L) -> L em pontos percentuais, com 4 casas para o BDI final fechar nas 2 casas pedidas."""
    return arredondar((fator_lucro - 1) * _CEM, 4, Modo.ARREDONDAR)


def lucro_para_bdi(c: ComponentesBDI, bdi_desejado: Decimal) -> Decimal:
    """Lucro (em %) que, com as demais parcelas mantidas, leva o BDI ao valor desejado."""
    if c.tributos >= _CEM:
        raise ValueError("a soma dos tributos precisa ser menor que 100%")
    lucro = _lucro_do_fator((1 + bdi_desejado / _CEM) * (1 - c.tributos / _CEM) / _fator_indireto(c))
    if lucro < 0:
        raise ValueError("BDI desejado menor do que o BDI sem lucro: reduza as outras parcelas")
    return lucro


def lucro_para_margem(parcelas: list[Parcela], custo_meta: Decimal | None, margem: Decimal,
                      desconto: Decimal = Decimal(0)) -> Decimal:
    """Lucro (em %) do BDI da primeira parcela (o geral) para que o lucro real fique em `margem` % do preço de venda.

    As demais parcelas (BDI diferenciado) ficam como estão. `desconto`: desconto linear do orçamento, em %.
    """
    geral, outras = parcelas[0], parcelas[1:]
    m = margem / _CEM
    t = geral.bdi.tributos / _CEM
    if 1 - t - m <= 0:
        raise ValueError("margem desejada impossível: somada aos tributos passa de 100% do preço")
    if geral.custo_direto <= 0:
        raise ValueError("o orçamento ainda não tem itens com o BDI geral")
    real = sum((p.custo_direto for p in parcelas), Decimal(0)) if custo_meta is None else custo_meta
    indiretas = sum((p.custo_direto * (_fator_indireto(p.bdi) - 1) for p in parcelas), Decimal(0))
    v_outras = sum((p.preco for p in outras), Decimal(0))
    t_outras = sum((p.preco * p.bdi.tributos / _CEM for p in outras), Decimal(0))
    # V_g (1 − t − m) = real + indiretas + tributos das outras + m·V_outras − V_outras
    v_geral = (real + indiretas + t_outras + m * v_outras - v_outras) / (1 - t - m)
    lucro = _lucro_do_fator(v_geral * (1 - t) / (geral.custo_direto * _fator_indireto(geral.bdi) * (1 - desconto / _CEM)))
    if lucro < 0:
        raise ValueError("margem desejada já é alcançada com lucro zero no BDI; não há como pedir lucro negativo")
    return lucro
