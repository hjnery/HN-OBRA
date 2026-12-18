"""Gera a amostra reduzida do SICRO usada nos testes, a partir de um pacote real do DNIT (.7z de uma UF).

Mantém os cabeçalhos e as linhas idênticos aos do arquivo real e só um subconjunto fechado de composições de
pavimentação (com as auxiliares, as de tempo fixo e as de transporte de que dependem) e seus insumos. Uso:

    python ferramentas/gerar_amostra_sicro.py <pi-07-2026.7z> tests/amostras/sicro_pi_2026_07_amostra.zip
"""

import io
import sys
import zipfile
from pathlib import Path

import openpyxl

from hnobra.importadores.sicro import ARQUIVOS, ESTADOS, MESES, _TITULO, localizar_arquivos

# pavimentação (regularização, sub-base, base, imprimação, pintura de ligação, CBUQ), duas de obras de arte usadas
# nas contas à mão dos testes, uma sem custo (material sem preço) e uma com adicional percentual
RAIZES = ("4011209", "4011227", "4011276", "4011351", "4011353", "4011463", "0307731", "0308308", "0307730",
          "7119788")
NOMES = {"analitico": "Relatório Analítico de Composições de Custos",
         "sintetico": "Relatório Sintético de Composições de Custos", "materiais": "Relatório Sintético de Materiais",
         "mao_obra_sd": "Relatório Sintético de Mão de Obra",
         "mao_obra_cd": "Relatório Sintético de Mão de Obra - com desoneração",
         "equipamentos_sd": "Relatório Sintético de Equipamentos",
         "equipamentos_cd": "Relatório Sintético de Equipamentos - com desoneração"}
assert set(NOMES) == set(ARQUIVOS)


def _aba(conteudo):
    ws = openpyxl.load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True).worksheets[0]
    return ws.title, [tuple(r) for r in ws.iter_rows(values_only=True)]


def _xlsx(titulo, linhas) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = titulo
    for linha in linhas:
        ws.append(list(linha))
    saida = io.BytesIO()
    wb.save(saida)
    return saida.getvalue()


def _eh_composicao(valor) -> bool:
    return isinstance(valor, str) and len(valor) == 7 and valor.isdigit()


def main(origem: str, destino: str) -> None:
    uf, mes, arquivos = localizar_arquivos(Path(origem))
    titulo, linhas = _aba(arquivos["analitico"])
    blocos: dict[str, list[tuple]] = {}
    atual = None
    for linha in linhas:
        if linha[0] == _TITULO:
            atual = []
        if atual is not None:
            atual.append(linha)
            if len(atual) == 3:
                blocos[linha[0]] = atual

    escolhidas, pilha, insumos = [], list(RAIZES), set()
    while pilha:
        codigo = pilha.pop(0)
        if codigo in escolhidas:
            continue
        escolhidas.append(codigo)
        for linha in blocos[codigo][3:]:
            for valor in linha[:8]:
                if _eh_composicao(valor) and valor not in escolhidas:
                    pilha.append(valor)
                elif isinstance(valor, str) and len(valor) == 5 and valor[0] in "EMPA" and valor[1:].isdigit():
                    insumos.add(valor)
    escolhidas.sort()

    saida = {"analitico": _xlsx(titulo, [l for c in escolhidas for l in blocos[c]])}
    for tipo in ARQUIVOS:
        if tipo == "analitico":
            continue
        titulo, linhas = _aba(arquivos[tipo])
        manter = set(escolhidas) if tipo == "sintetico" else insumos
        corpo = [l for l in linhas[1:] if l[0] in manter]
        if tipo.startswith("mao_obra"):  # o arquivo real tem linhas vazias depois dos dados
            corpo += [(None,) * len(linhas[0])] * 3
        saida[tipo] = _xlsx(titulo, [linhas[0]] + corpo)

    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for tipo, conteudo in saida.items():
            z.writestr(f"{uf} {mes[5:]}-{mes[:4]} {NOMES[tipo]}.xlsx", conteudo)
    print(f"{destino}: SICRO {ESTADOS[uf]} {MESES[int(mes[5:]) - 1]}/{mes[:4]}, {len(escolhidas)} composições, "
          f"{len(insumos)} insumos, {Path(destino).stat().st_size // 1024} kB")


if __name__ == "__main__":
    main(*sys.argv[1:3])
