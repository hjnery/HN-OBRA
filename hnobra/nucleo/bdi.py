"""BDI pela fórmula do TCU (Acórdão 2622/2013 – Plenário) e alerta contra as faixas de referência.

    BDI = (1 + AC + S + R + G) × (1 + DF) × (1 + L) / (1 − I) − 1

AC administração central; S + G seguro e garantia; R risco; DF despesas financeiras; L lucro;
I tributos sobre o faturamento (PIS, COFINS, ISS e, na obra desonerada, CPRB).
Todos os valores entram e saem em pontos percentuais (4,00 = 4%).
"""

from dataclasses import dataclass
from decimal import Decimal

from hnobra.nucleo.dinheiro import Modo, arredondar

_CEM = Decimal(100)
_ZERO = Decimal(0)


@dataclass(frozen=True)
class ComponentesBDI:
    adm_central: Decimal = _ZERO
    seguro_garantia: Decimal = _ZERO
    risco: Decimal = _ZERO
    despesas_financeiras: Decimal = _ZERO
    lucro: Decimal = _ZERO
    pis: Decimal = _ZERO
    cofins: Decimal = _ZERO
    iss: Decimal = _ZERO
    cprb: Decimal = _ZERO

    @property
    def tributos(self) -> Decimal:
        return self.pis + self.cofins + self.iss + self.cprb


CAMPOS = tuple(ComponentesBDI.__dataclass_fields__)


def calcular_bdi(c: ComponentesBDI) -> Decimal:
    """BDI em %, com 2 casas."""
    if c.tributos >= _CEM:
        raise ValueError("a soma dos tributos precisa ser menor que 100%")
    custos = 1 + (c.adm_central + c.seguro_garantia + c.risco) / _CEM
    fator = custos * (1 + c.despesas_financeiras / _CEM) * (1 + c.lucro / _CEM) / (1 - c.tributos / _CEM)
    return arredondar((fator - 1) * _CEM, 2, Modo.ARREDONDAR)


# Faixas do Acórdão 2622/2013: (1º quartil, médio, 3º quartil), em %. Tributos não têm faixa (dependem da lei).
FAIXAS: dict[str, dict[str, tuple[Decimal, Decimal, Decimal]]] = {
    perfil: {nome: tuple(Decimal(v) for v in valores) for nome, valores in faixas.items()}
    for perfil, faixas in {
        "edificios": {"adm_central": ("3.00", "4.00", "5.50"), "seguro_garantia": ("0.80", "0.80", "1.00"),
                      "risco": ("0.97", "1.27", "1.27"), "despesas_financeiras": ("0.59", "1.23", "1.39"),
                      "lucro": ("6.16", "7.40", "8.96"), "bdi": ("20.34", "22.12", "25.00")},
        "rodovias": {"adm_central": ("3.80", "4.01", "4.67"), "seguro_garantia": ("0.32", "0.40", "0.74"),
                     "risco": ("0.50", "0.56", "0.97"), "despesas_financeiras": ("1.02", "1.11", "1.21"),
                     "lucro": ("6.64", "7.30", "8.69"), "bdi": ("19.60", "20.97", "24.23")},
        "fornecimento": {"adm_central": ("1.50", "3.45", "4.49"), "seguro_garantia": ("0.30", "0.48", "0.82"),
                         "risco": ("0.56", "0.85", "0.89"), "despesas_financeiras": ("0.85", "0.85", "1.11"),
                         "lucro": ("3.50", "5.11", "6.22"), "bdi": ("11.10", "14.02", "16.80")},
    }.items()
}


@dataclass(frozen=True)
class Alerta:
    componente: str  # nome do campo ou "bdi"
    valor: Decimal
    minimo: Decimal
    maximo: Decimal
    estado: str  # "ok" (verde, círculo) | "atencao" (amarelo, triângulo) | "erro" (vermelho, quadrado)


def alertas(c: ComponentesBDI, perfil: str, faixas: dict | None = None) -> list[Alerta]:
    """Um alerta por componente com faixa: fora da faixa é 'atencao'; BDI final fora da faixa é 'erro'.

    `faixas` troca as do acórdão pelas configuradas pelo usuário (mesmo formato de `FAIXAS[perfil]`).
    """
    faixas = faixas or FAIXAS[perfil]
    valores = {nome: getattr(c, nome) for nome in faixas if nome != "bdi"} | {"bdi": calcular_bdi(c)}
    saida = []
    for nome, (minimo, _, maximo) in faixas.items():
        dentro = minimo <= valores[nome] <= maximo
        saida.append(Alerta(nome, valores[nome], minimo, maximo,
                            "ok" if dentro else ("erro" if nome == "bdi" else "atencao")))
    return saida
