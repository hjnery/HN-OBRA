"""Excel sintético e analítico: as fórmulas da planilha têm de dar o mesmo total do programa."""

import io
import re
import shutil
import subprocess
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

import openpyxl
import pytest
from conftest import ok

_REF = re.compile(r"\"[^\"]*\"|(?:'([^']+)'!)?\$?([A-Z]{1,2})\$?(\d+)(?::\$?([A-Z]{1,2})\$?(\d+))?")


class Planilha:
    """Avaliador mínimo das fórmulas usadas nos relatórios (ROUND, TRUNC, SUM, SUMIF, + − × ÷), em Decimal."""

    def __init__(self, conteudo: bytes):
        self.wb = openpyxl.load_workbook(io.BytesIO(conteudo))
        self.formulas = 0

    def valor(self, aba: str, ref: str):
        v = self.wb[aba][ref].value
        if isinstance(v, str) and v.startswith("="):
            self.formulas += 1
            return self._calcular(aba, v[1:])
        if isinstance(v, (int, float)):
            return Decimal(str(v))
        return v if v is not None else Decimal(0)

    def _faixa(self, aba, c1, l1, c2, l2):
        assert c1 == c2
        return [self.valor(aba, f"{c1}{l}") for l in range(int(l1), int(l2) + 1)]

    def _calcular(self, aba: str, formula: str):
        def trocar(m):
            if m.group(0).startswith('"'):
                return m.group(0)
            onde = m.group(1) or aba
            if m.group(4):
                return f"F({onde!r},{m.group(2)!r},{m.group(3)},{m.group(4)!r},{m.group(5)})"
            return f"V({onde!r},'{m.group(2)}{m.group(3)}')"

        expr = re.sub(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.'])", r"D('\1')", _REF.sub(trocar, formula))
        casas = lambda n: Decimal(1).scaleb(-int(n))
        return eval(expr, {"__builtins__": {}}, {
            "V": self.valor, "F": self._faixa, "D": Decimal,
            "ROUND": lambda x, n: x.quantize(casas(n), ROUND_HALF_UP),
            "TRUNC": lambda x, n: x.quantize(casas(n), ROUND_DOWN),
            "SUM": lambda xs: sum((x for x in xs if isinstance(x, Decimal)), Decimal(0)),
            "SUMIF": lambda chaves, criterio, valores: sum(
                (v for k, v in zip(chaves, valores) if k == criterio and isinstance(v, Decimal)), Decimal(0)),
        })

    def linha_com(self, aba: str, coluna: str, texto: str) -> int:
        for celula in self.wb[aba][coluna]:
            if celula.value == texto:
                return celula.row
        raise AssertionError(f"{texto!r} não está na coluna {coluna}")


def _baixar(cliente, orc, qual):
    r = cliente.get(f"/api/orcamentos/{orc}/excel/{qual}")
    assert r.status_code == 200, r.text
    assert "spreadsheetml" in r.headers["content-type"] and ".xlsx" in r.headers["content-disposition"]
    return r.content


def test_sintetico_tem_formulas_e_fecha_com_o_programa(casa):
    cliente, _, orc = casa
    o = ok(cliente.get(f"/api/orcamentos/{orc}"))
    etapa3 = next(l for l in o["linhas"] if l["numero"] == "3")
    o = ok(cliente.patch(f"/api/nos/{etapa3['id']}", json={"multiplicador": "10"}))  # exercita a etapa ×N
    p = Planilha(_baixar(cliente, orc, "sintetico"))

    assert p.valor("Parâmetros", "B13") == Decimal("0.2223")  # BDI recalculado pela fórmula do TCU na planilha
    total = p.linha_com("Orçamento", "D", "TOTAL DA OBRA")
    assert p.valor("Orçamento", f"M{total}") == Decimal(o["totais"]["preco_total"])
    assert p.valor("Orçamento", f"L{total}") == Decimal(o["totais"]["custo_total"])
    assert p.valor("Orçamento", f"N{total}") == Decimal(o["totais"]["preco_total_mao_obra"])
    assert p.valor("Orçamento", f"M{total + 1}") == Decimal(o["totais"]["valor_bdi"])
    for l in o["linhas"]:
        r = p.linha_com("Orçamento", "A", l["numero"])
        assert p.valor("Orçamento", f"M{r}") == Decimal(l["preco_total"]), l["numero"]
        if l["tipo"] == "item":
            assert p.valor("Orçamento", f"K{r}") == Decimal(l["preco_unitario"])
    assert p.formulas > 50  # são fórmulas, não valores colados
    texto = " ".join(str(c.value) for linha in p.wb["Orçamento"].iter_rows(max_row=8) for c in linha if c.value)
    assert "CREA RNP 0711938121" in texto and "SINAPI 11/2026" in texto and "Casa térrea de teste" in texto


def test_sintetico_no_modo_truncar(casa):
    cliente, _, orc = casa
    o = ok(cliente.patch(f"/api/orcamentos/{orc}", json={"arredondamento": "truncar"}))
    assert o["totais"]["preco_total"] != "26315.99"
    p = Planilha(_baixar(cliente, orc, "sintetico"))
    total = p.linha_com("Orçamento", "D", "TOTAL DA OBRA")
    assert p.valor("Orçamento", f"M{total}") == Decimal(o["totais"]["preco_total"])


def test_desconto_linear_entra_no_programa_e_na_planilha(casa):
    cliente, _, orc = casa
    o = ok(cliente.patch(f"/api/orcamentos/{orc}", json={"desconto": "12.5"}))
    assert o["desconto"] == "12.5" and o["pendente_revisao"]
    assert Decimal(o["totais"]["custo_total"]) == Decimal("21530.21")
    assert abs(Decimal(o["totais"]["preco_total"]) - Decimal("26315.99") * Decimal("0.875")) < 1
    p = Planilha(_baixar(cliente, orc, "sintetico"))
    total = p.linha_com("Orçamento", "D", "TOTAL DA OBRA")
    assert p.valor("Orçamento", f"M{total}") == Decimal(o["totais"]["preco_total"])
    assert p.valor("Orçamento", f"N{total}") == Decimal(o["totais"]["preco_total_mao_obra"])
    assert cliente.patch(f"/api/orcamentos/{orc}", json={"desconto": "100"}).status_code == 422
    assert ok(cliente.patch(f"/api/orcamentos/{orc}", json={"desconto": "0"}))["totais"]["preco_total"] == "26315.99"


def test_analitico_recalcula_cada_composicao(casa):
    cliente, _, orc = casa
    o = ok(cliente.get(f"/api/orcamentos/{orc}"))
    p = Planilha(_baixar(cliente, orc, "analitico"))
    for l in o["linhas"]:
        if l["tipo"] == "item":
            r = p.linha_com("Analítico", "A", l["numero"])
            assert p.valor("Analítico", f"G{r}") == Decimal(l["custo_unitario"]), l["numero"]


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice não instalado")
def test_planilha_abre_e_recalcula_sem_erro_de_formula(casa, tmp_path):
    """Recalcula o sintético num programa de planilha de verdade e confere o total."""
    cliente, _, orc = casa
    (tmp_path / "sintetico.xlsx").write_bytes(_baixar(cliente, orc, "sintetico"))
    subprocess.run(["soffice", "--headless", f"-env:UserInstallation=file://{tmp_path}/perfil", "--convert-to", "csv",
                    "--outdir", str(tmp_path), str(tmp_path / "sintetico.xlsx")], check=True, capture_output=True,
                   timeout=120)
    csv = (tmp_path / "sintetico.csv").read_text(encoding="utf-8", errors="replace")
    assert "Err:" not in csv and "#" not in csv.replace("#U", "")
    linha_total = next(l for l in csv.splitlines() if "TOTAL DA OBRA" in l)
    assert "26315.99" in linha_total.replace(",", "")
