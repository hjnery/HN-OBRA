"""Gera a amostra reduzida do SINAPI usada nos testes, a partir de um pacote real da Caixa.

Mantém as linhas de cabeçalho idênticas às do arquivo real e só um subconjunto fechado de composições
(com todas as auxiliares e insumos de que dependem). Uso:

    python ferramentas/gerar_amostra_sinapi.py <pacote.zip> tests/amostras/sinapi_amostra.zip
"""

import io
import sys
import zipfile
from pathlib import Path

import openpyxl

from hnobra.importadores.sinapi import _codigo, localizar_arquivos

RAIZES = (104658, 105002, 87878, 94965, 92873, 96995, 103328)  # 103328 tem insumo atribuído de SP  # inclui composições com auxiliares
N_FAMILIAS = 30
N_MANUTENCOES = 30


def _wb(conteudo):
    return openpyxl.load_workbook(io.BytesIO(conteudo), read_only=True, data_only=False)


def main(origem: str, destino: str) -> None:
    arquivos = localizar_arquivos(Path(origem))
    ref = _wb(arquivos["referencia"])

    itens: dict[int, list[tuple]] = {}
    cab_comp: dict[int, tuple] = {}
    for r in ref["Analítico"].iter_rows(min_row=11, values_only=True):
        if r[1] is None:
            continue
        c = _codigo(r[1])
        if r[2] is None:
            cab_comp[c] = r
        else:
            itens.setdefault(c, []).append(r)

    comps, insumos, pilha = set(), set(), [c for c in RAIZES if c in cab_comp]
    while pilha:
        c = pilha.pop()
        if c in comps:
            continue
        comps.add(c)
        for r in itens.get(c, []):
            cod = _codigo(r[3])
            if str(r[2]).upper() == "COMPOSICAO":
                pilha.append(cod)
            else:
                insumos.add(cod)

    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as zf:
        novo = openpyxl.Workbook(write_only=True)
        for aba in ref.sheetnames:
            if aba not in ("ISD", "ICD", "ISE", "CSD", "CCD", "CSE", "Analítico"):
                continue
            ws_out = novo.create_sheet(aba)
            for i, r in enumerate(ref[aba].iter_rows(values_only=True), start=1):
                if i <= 10:
                    ws_out.append(list(r))
                    continue
                if r[1] is None:
                    continue
                cod = _codigo(r[1])
                if aba.startswith("I") and cod in insumos:
                    ws_out.append(list(r))
                elif aba.startswith("C") and cod in comps:
                    ws_out.append(list(r))
                elif aba == "Analítico" and cod in comps:
                    ws_out.append(list(r))
        zf.writestr("SINAPI_Referência_2026_11.xlsx", _salvar(novo))

        mo = _wb(arquivos["mao_de_obra"])
        novo = openpyxl.Workbook(write_only=True)
        for aba in mo.sheetnames:
            ws_out = novo.create_sheet(aba)
            for i, r in enumerate(mo[aba].iter_rows(values_only=True), start=1):
                if i <= 6 or (r[1] is not None and _codigo(r[1]) in comps):
                    ws_out.append(list(r))
        zf.writestr("SINAPI_mao_de_obra_2026_11.xlsx", _salvar(novo))

        for papel, nome, limite in (("familias", "SINAPI_familias_e_coeficientes_2026_11.xlsx", N_FAMILIAS),
                                    ("manutencoes", "SINAPI_Manuten#U00e7#U00f5es_2026_11.xlsx", N_MANUTENCOES)):
            wb = _wb(arquivos[papel])
            novo = openpyxl.Workbook(write_only=True)
            ws_out = novo.create_sheet(wb.sheetnames[0])
            for i, r in enumerate(wb.worksheets[0].iter_rows(values_only=True), start=1):
                if i > 6 + limite:
                    break
                ws_out.append(list(r))
            zf.writestr(nome, _salvar(novo))

    Path(destino).write_bytes(saida.getvalue())
    print(f"{destino}: {len(comps)} composições, {len(insumos)} insumos")


def _salvar(wb) -> bytes:
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
