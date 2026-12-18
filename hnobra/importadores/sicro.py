"""Importador do SICRO (DNIT) — relatórios trimestrais por UF, em XLSX dentro de um .7z (layout de 2026).

O pacote de uma UF ("pi-07-2026.7z") traz, entre outros:
  UF MM-AAAA Relatório Analítico de Composições de Custos.xlsx    composições abertas (seções A a F)
  UF MM-AAAA Relatório Sintético de Composições de Custos.xlsx    custo unitário de cada composição
  UF MM-AAAA Relatório Sintético de Materiais.xlsx
  UF MM-AAAA Relatório Sintético de Mão de Obra[ - com desoneração].xlsx
  UF MM-AAAA Relatório Sintético de Equipamentos[ - com desoneração].xlsx

O DNIT só publica as composições sem desoneração. No regime com desoneração, o custo é calculado aqui com a
mesma regra (conferida no regime publicado) e os preços desonerados de mão de obra e equipamentos.

Regra: se o layout não for exatamente o esperado, o importador para com LayoutDesconhecido.
"""

from __future__ import annotations

import io
import re
import tempfile
import zipfile
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

import openpyxl

from hnobra.importadores.conferencia import Conferencia
from hnobra.importadores.sinapi import LayoutDesconhecido, _dec, _exigir, _sem_acento
from hnobra.nucleo import codigos
from hnobra.nucleo.sicro import ComposicaoSicro, CustoSicro, LinhaSicro, custo_sicro

LAYOUT = "sicro-xlsx-2026"
REGIMES = ("SD", "CD")
ESTADOS = {"AC": "Acre", "AL": "Alagoas", "AM": "Amazonas", "AP": "Amapá", "BA": "Bahia", "CE": "Ceará",
           "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão", "MG": "Minas Gerais",
           "MS": "Mato Grosso do Sul", "MT": "Mato Grosso", "PA": "Pará", "PB": "Paraíba", "PE": "Pernambuco",
           "PI": "Piauí", "PR": "Paraná", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte", "RO": "Rondônia",
           "RR": "Roraima", "RS": "Rio Grande do Sul", "SC": "Santa Catarina", "SE": "Sergipe", "SP": "São Paulo",
           "TO": "Tocantins"}
MESES = ("Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro")
ARQUIVOS = {
    "analitico": "relatorio analitico de composicoes de custos",
    "sintetico": "relatorio sintetico de composicoes de custos",
    "materiais": "relatorio sintetico de materiais",
    "mao_obra_sd": "relatorio sintetico de mao de obra",
    "mao_obra_cd": "relatorio sintetico de mao de obra - com desoneracao",
    "equipamentos_sd": "relatorio sintetico de equipamentos",
    "equipamentos_cd": "relatorio sintetico de equipamentos - com desoneracao",
}
_RE_NOME = re.compile(r"^([a-z]{2}) (\d{2})-(\d{4}) (.+)\.xlsx$")
_RE_ADICIONAL = re.compile(r"^(.+) \((\d+(?:\.\d+)?)%\)$")

_CAB_SINTETICO = ("Código", "Descrição do Serviço", "Unidade", "Custo Unitário (R$)")
_CAB_MATERIAIS = ("Código", "Descrição", "Unidade", "Preço Unitário (R$)")
_CAB_MAO_OBRA = ("Código", "Descrição", "Unidade", "Custo (R$)")
_CAB_EQUIPAMENTOS = ("Código", "Descrição", "Valor de Aquisição (R$)", "Depreciação (R$/h)",
                     "Oportunidade de Capital (R$/h)", "Seguros e Impostos (R$/h)", "Manutenção (R$/h)",
                     "Operação (R$/h)", "Mão de Obra de Operação (R$/h)", "Custo Produtivo (R$/h)",
                     "Custo Improdutivo (R$/h)")
_TITULO = "SISTEMA DE CUSTOS REFERENCIAIS DE OBRAS - SICRO"
_CAB_SECAO = {
    "A": [("A - EQUIPAMENTOS", None, "Quantidade", "Utilização", None, "Custo Horário", None, None, "Custo"),
          (None, None, None, "Operativa", "Improdutiva", "Produtivo", "Improdutivo", None, "Horário Total")],
    "B": [("B - MÃO DE OBRA", None, "Quantidade", "Unidade", None, "Custo Horário", "Custo Horário Total", None, None)],
    "C": [("C - MATERIAL", None, "Quantidade", "Unidade", None, "Preço Unitário", "Custo Unitário", None, None)],
    "D": [("D - ATIVIDADES AUXILIARES", None, "Quantidade", "Unidade", None, "Custo Unitário", "Custo Unitário", None,
           None)],
    "E": [("E - TEMPO FIXO", None, "Código", "Quantidade", "Unidade", None, "Custo Unitário", "Custo Unitário", None)],
}
_CAB_F = {  # rodoviário (leito natural, revestimento primário, pavimentado) ou ferroviário
    (("F - MOMENTO DE TRANSPORTE", None, "Quantidade", "Unidade", "DMT", None, None, "FIT", "Custo Unitário"),
     (None, None, None, None, "LN", "RP", "P", None, None)),
    (("F - MOMENTO DE TRANSPORTE", None, "Quantidade", "Unidade", "DMT", None, None, None, "Custo Unitário"),
     (None, None, None, None, "LN", "RP", "P", "FE", None)),
}
_TOTAIS = {"Custo horário total de equipamentos": "equipamento_horario",
           "Custo horário total de mão de obra": "mao_obra_horario",
           "Custo horário total de execução": "execucao_horario", "Custo unitário de execução": "execucao",
           "Custo do FIC": "fic", "Custo unitário total de material": "material",
           "Custo total de atividades auxiliares": "auxiliares", "Subtotal": "subtotal",
           "Custo unitário total de tempo fixo": "tempo_fixo", "Custo unitário total de transporte": "transporte",
           "Custo unitário direto total": "custo"}


@dataclass
class Publicado:
    """O que o relatório analítico traz calculado, para conferir com o recálculo."""
    precos: list[tuple[Decimal, ...]]  # preço(s) usado(s) em cada linha
    linhas: list[Decimal]  # custo de cada linha
    totais: dict[str, Decimal]


@dataclass
class PacoteSicro:
    mes: str  # "AAAA-MM"
    uf: str
    emissao: str  # "Julho/2026"
    insumos: dict[int, tuple[str, str, str]] = field(default_factory=dict)  # cod -> (classificação, descrição, un.)
    precos: dict[str, dict[int, Decimal | None]] = field(default_factory=dict)  # regime -> cod -> preço
    composicoes: dict[int, tuple[str, str, str]] = field(default_factory=dict)  # cod -> (grupo, descrição, unidade)
    estrutura: dict[int, ComposicaoSicro] = field(default_factory=dict)
    # composição -> [(tipo, item, t por unidade, composição de transporte em LN, RP, P, FE)]
    transporte: dict[int, list[tuple[str, int, Decimal, int | None, int | None, int | None, int | None]]] = \
        field(default_factory=dict)
    publicado: dict[int, Publicado] = field(default_factory=dict)
    sintetico: dict[int, Decimal | None] = field(default_factory=dict)
    custos: dict[str, dict[int, Decimal | None]] = field(default_factory=dict)  # preenchido por `conferir`
    adicionais: dict[int, list[str]] = field(default_factory=dict)  # descrição das linhas de adicional percentual

    @property
    def ufs(self) -> tuple[str, ...]:
        return (self.uf,)


# ---------------------------------------------------------------- arquivos

def _chave(nome: str) -> tuple[str, str, str] | None:
    """(UF, AAAA-MM, tipo do relatório) pelo nome do arquivo; None se não é um relatório usado."""
    achado = _RE_NOME.match(_sem_acento(Path(nome).name).strip())
    if not achado:
        return None
    uf, mes, ano, resto = achado.groups()
    tipo = next((k for k, v in ARQUIVOS.items() if v == " ".join(resto.split())), None)
    return (uf.upper(), f"{ano}-{mes}", tipo) if tipo else None


def localizar_arquivos(origem: Path) -> tuple[str, str, dict[str, bytes]]:
    """Lê os relatórios de uma pasta, de um .zip ou do .7z do DNIT. Devolve (UF, mês, tipo -> conteúdo)."""
    origem = Path(origem)
    brutos: dict[str, bytes] = {}
    if origem.is_dir():
        brutos = {p.name: p.read_bytes() for p in origem.iterdir() if _chave(p.name)}
    elif zipfile.is_zipfile(origem):
        with zipfile.ZipFile(origem) as z:
            brutos = {n: z.read(n) for n in z.namelist() if _chave(n)}
    else:
        try:
            import py7zr
        except ImportError as erro:  # pragma: no cover
            raise LayoutDesconhecido("para abrir o .7z do DNIT instale o py7zr (pip install py7zr)") from erro
        if not py7zr.is_7zfile(origem):
            raise LayoutDesconhecido(f"{origem.name}: não é .7z, .zip nem pasta")
        with py7zr.SevenZipFile(origem) as z, tempfile.TemporaryDirectory() as pasta:
            alvos = [n for n in z.getnames() if _chave(n)]
            z.extract(path=pasta, targets=alvos)
            brutos = {n: (Path(pasta) / n).read_bytes() for n in alvos}
    arquivos: dict[str, bytes] = {}
    referencias = set()
    for nome, conteudo in brutos.items():
        uf, mes, tipo = _chave(nome)
        referencias.add((uf, mes))
        arquivos[tipo] = conteudo
    faltando = [v for k, v in ARQUIVOS.items() if k not in arquivos]
    if faltando:
        raise LayoutDesconhecido(f"pacote do SICRO incompleto, faltam: {', '.join(faltando)}")
    if len(referencias) != 1:
        raise LayoutDesconhecido(f"pacote mistura referências: {sorted(referencias)}")
    uf, mes = referencias.pop()
    _exigir(uf in ESTADOS, "nome dos arquivos", "sigla de UF", uf)
    return uf, mes, arquivos


def _linhas(conteudo: bytes, onde: str):
    wb = openpyxl.load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
    _exigir(len(wb.worksheets) == 1, onde, "uma única aba", wb.sheetnames)
    return wb.worksheets[0].iter_rows(values_only=True)


def _titulos(linha, n: int) -> tuple:
    return tuple(None if v is None else " ".join(str(v).split()) for v in linha[:n])


def _tabela(conteudo: bytes, onde: str, cabecalho: tuple) -> list[tuple]:
    """Linhas de uma tabela simples (cabeçalho na 1ª linha); linhas totalmente vazias são puladas."""
    linhas = _linhas(conteudo, onde)
    primeira = next(linhas, ())
    _exigir(_titulos(primeira, len(cabecalho)) == cabecalho, f"{onde}, cabeçalho", cabecalho,
            _titulos(primeira, len(cabecalho)))
    saida = []
    for n, linha in enumerate(linhas, start=2):
        linha = tuple(linha[:len(cabecalho)])
        if all(v is None for v in linha):
            continue
        _exigir(linha[0] is not None and linha[1] is not None, f"{onde}, linha {n}", "código e descrição", linha[:2])
        saida.append(linha)
    _exigir(bool(saida), onde, "ao menos uma linha", "nenhuma")
    return saida


def _preco(valor) -> Decimal | None:
    """Preço da tabela; zero ou vazio = sem preço publicado."""
    v = _dec(valor)
    return v if v else None


def _cod(funcao, valor, onde: str) -> int:
    try:
        return funcao(valor)
    except ValueError as erro:
        raise LayoutDesconhecido(f"{onde}: {erro}") from erro


# ---------------------------------------------------------------- analítico

def _ler_analitico(conteudo: bytes, pacote: PacoteSicro) -> None:
    onde = "Analítico de Composições"
    nome_uf, texto_mes = ESTADOS[pacote.uf], pacote.emissao
    bloco: list[tuple] = []
    inicio = 1

    def fechar():
        if bloco:
            _bloco(bloco, pacote, nome_uf, texto_mes, f"{onde}, linha {inicio}")

    for n, linha in enumerate(_linhas(conteudo, onde), start=1):
        linha = tuple(linha[:9]) + (None,) * (9 - len(linha))
        if linha[0] == _TITULO:
            fechar()
            bloco, inicio = [], n
        elif not bloco:
            _exigir(all(v is None for v in linha), f"{onde}, linha {n}", f"início de composição ({_TITULO})", linha)
            continue
        bloco.append(linha)
    fechar()
    _exigir(bool(pacote.estrutura), onde, "ao menos uma composição", "nenhuma")


def _bloco(linhas: list[tuple], pacote: PacoteSicro, nome_uf: str, texto_mes: str, onde: str) -> None:
    _exigir(len(linhas) >= 3, onde, "cabeçalho da composição em 3 linhas", len(linhas))
    um, dois, tres = linhas[0], linhas[1], linhas[2]
    _exigir(um[3] == nome_uf, onde, f"UF {nome_uf}", um[3])
    _exigir(um[6] in ("FIC", None), onde, "FIC ou vazio", um[6])
    _exigir(dois[0] == "Custo Unitário de Referência" and dois[3] == texto_mes, onde,
            f"Custo Unitário de Referência de {texto_mes}", (dois[0], dois[3]))
    _exigir(str(dois[6]).strip() == "Produção da equipe", onde, "Produção da equipe", dois[6])
    _exigir(tres[7] == "Valores em reais (R$)" and tres[1] is not None, onde, "código, descrição e 'Valores em reais'",
            tres)
    codigo = _cod(codigos.sicro_composicao, tres[0], onde)
    onde = f"{onde} (composição {tres[0]})"
    producao = _dec(dois[7])
    _exigir(producao is not None and producao > 0, onde, "produção da equipe maior que zero", dois[7])
    _exigir(codigo not in pacote.estrutura, onde, "composição única", "repetida")
    fic = _dec(um[7]) if um[6] == "FIC" else None

    itens: list[LinhaSicro] = []
    precos: list[tuple[Decimal, ...]] = []
    valores: list[Decimal] = []
    totais: dict[str, Decimal] = {}
    transporte = []
    adicionais: list[str] = []
    secao, ordem, i = None, "ABCDEF", 3
    while i < len(linhas):
        l = linhas[i]
        i += 1
        if all(v is None for v in l):
            continue
        if secao == "Obs.":  # texto livre de observação
            continue
        if isinstance(l[0], str) and l[0][1:4] == " - " and l[0][0] in ordem:
            nova = l[0][0]
            _exigir(secao is None and nova == "A" or secao is not None and ordem.index(nova) == ordem.index(secao) + 1,
                    onde, "seções de A a F em ordem", l[0])
            if nova == "F":
                par = (l, linhas[i] if i < len(linhas) else None)
                _exigir(par in _CAB_F, onde, "cabeçalho da seção F", par)
                i += 1
            else:
                for esperado in _CAB_SECAO[nova]:
                    _exigir(l == esperado, onde, f"cabeçalho da seção {nova}: {esperado}", l)
                    if esperado is not _CAB_SECAO[nova][-1]:
                        l = linhas[i] if i < len(linhas) else None
                        i += 1
            secao = nova
            continue
        if l[0] == "Obs.":
            _exigir(secao == "F", onde, "Obs. depois da seção F", secao)
            secao = "Obs."
            continue
        _exigir(secao is not None, onde, "seção A", l)
        if l[0] is None:
            rotulo = next((v for v in l if isinstance(v, str)), None)
            adicional = _RE_ADICIONAL.match(rotulo or "")
            if adicional and secao in "ABCDE":  # ex.: "Instalações hidráulicas... (10.00%)" sobre a seção
                itens.append(LinhaSicro(secao, "ADICIONAL", 0, Decimal(adicional.group(2)) / 100))
                precos.append(())
                valores.append(_dec(l[8]) or Decimal(0))
                adicionais.append(adicional.group(1).strip())
                continue
            _exigir(rotulo in _TOTAIS, onde, "linha de total conhecida", l)
            totais[_TOTAIS[rotulo]] = _dec(l[8]) or Decimal(0)
            continue
        if secao == "A":
            cod = _cod(codigos.sicro_insumo, l[0], onde)
            _exigir(codigos.CLASSIFICACAO_SICRO[cod // 10000] == "Equipamento", onde, "equipamento na seção A", l[0])
            itens.append(LinhaSicro("A", "INSUMO", cod, _dec(l[2]), _dec(l[3]), _dec(l[4]),
                                    codigos.sicro_improdutivo(cod)))
            precos.append((_dec(l[5]) or Decimal(0), _dec(l[6]) or Decimal(0)))
        elif secao in ("B", "C"):
            cod = _cod(codigos.sicro_insumo, l[0], onde)
            _exigir(cod // 10000 == (3 if secao == "B" else 2), onde, f"insumo da seção {secao}", l[0])
            itens.append(LinhaSicro(secao, "INSUMO", cod, _dec(l[2])))
            precos.append((_dec(l[5]) or Decimal(0),))
        elif secao == "D":
            itens.append(LinhaSicro("D", "COMPOSICAO", _cod(codigos.sicro_composicao, l[0], onde), _dec(l[2])))
            precos.append((_dec(l[5]) or Decimal(0),))
        elif secao == "E":
            itens.append(LinhaSicro("E", "COMPOSICAO", _cod(codigos.sicro_composicao, l[2], onde), _dec(l[3])))
            precos.append((_dec(l[6]) or Decimal(0),))
        else:  # F: não entra no custo; fica guardado para orientar o lançamento do transporte
            tipo = "INSUMO" if str(l[0])[:1].isalpha() else "COMPOSICAO"
            item = _cod(codigos.sicro_insumo if tipo == "INSUMO" else codigos.sicro_composicao, l[0], onde)
            _exigir(l[8] is None, onde, "momento de transporte sem custo", l[8])
            transporte.append((tipo, item, _dec(l[2]),
                               *(None if v is None else _cod(codigos.sicro_composicao, v, onde) for v in l[4:8])))
            continue
        _exigir(itens[-1].quantidade is not None, onde, "quantidade", l)
        valores.append(_dec(l[8]) or Decimal(0))
    _exigir(secao == "Obs." and "custo" in totais, onde, "composição completa (até 'Custo unitário direto total')", secao)

    pacote.composicoes[codigo] = ("", str(tres[1]).strip(), str(dois[8] or "").strip())
    pacote.estrutura[codigo] = ComposicaoSicro(producao=producao, fic=fic, linhas=tuple(itens))
    pacote.publicado[codigo] = Publicado(precos, valores, totais)
    if transporte:
        pacote.transporte[codigo] = transporte
    if adicionais:
        pacote.adicionais[codigo] = adicionais


# ---------------------------------------------------------------- pacote

def ler_pacote(origem: Path, ufs: tuple[str, ...] | None = None) -> PacoteSicro:
    """Lê o pacote de uma UF. `ufs`, se informado, precisa conter a UF do pacote (o SICRO publica um pacote por UF)."""
    uf, mes, arquivos = localizar_arquivos(origem)
    if ufs and uf not in ufs:
        raise LayoutDesconhecido(f"o pacote é do SICRO de {uf}, não de {', '.join(ufs)}")
    pacote = PacoteSicro(mes=mes, uf=uf, emissao=f"{MESES[int(mes[5:]) - 1]}/{mes[:4]}",
                         precos={r: {} for r in REGIMES})

    for linha in _tabela(arquivos["materiais"], "Sintético de Materiais", _CAB_MATERIAIS):
        cod = _cod(codigos.sicro_insumo, linha[0], "Sintético de Materiais")
        _exigir(cod // 10000 == 2 and cod not in pacote.insumos, "Sintético de Materiais", "material único", linha[0])
        pacote.insumos[cod] = ("Material", str(linha[1]).strip(), str(linha[2] or "").strip())
        for regime in REGIMES:
            pacote.precos[regime][cod] = _preco(linha[3])

    for regime in REGIMES:
        onde = f"Sintético de Mão de Obra ({regime})"
        for linha in _tabela(arquivos[f"mao_obra_{regime.lower()}"], onde, _CAB_MAO_OBRA):
            cod = _cod(codigos.sicro_insumo, linha[0], onde)
            _exigir(cod // 10000 == 3, onde, "código de mão de obra (P)", linha[0])
            dado = ("Mão de obra", str(linha[1]).strip(), str(linha[2] or "").strip())
            _exigir(pacote.insumos.setdefault(cod, dado) == dado and cod not in pacote.precos[regime], onde,
                    "mesmo cadastro nos dois regimes, sem repetição", linha[:3])
            pacote.precos[regime][cod] = _preco(linha[3])

        onde = f"Sintético de Equipamentos ({regime})"
        for linha in _tabela(arquivos[f"equipamentos_{regime.lower()}"], onde, _CAB_EQUIPAMENTOS):
            cod = _cod(codigos.sicro_insumo, linha[0], onde)
            _exigir(codigos.CLASSIFICACAO_SICRO[cod // 10000] == "Equipamento", onde, "código de equipamento", linha[0])
            parado = codigos.sicro_improdutivo(cod)
            descricao = str(linha[1]).strip()
            pacote.insumos.setdefault(cod, ("Equipamento", descricao, "h"))
            pacote.insumos.setdefault(parado, ("Equipamento", f"{descricao} (hora improdutiva)", "h"))
            novo = (_preco(linha[9]), _preco(linha[10]))
            atual = (pacote.precos[regime].get(cod, novo[0]), pacote.precos[regime].get(parado, novo[1]))
            _exigir(atual == novo, onde, "equipamento repetido com os mesmos custos", linha[0])  # o DNIT repete linhas
            pacote.precos[regime][cod], pacote.precos[regime][parado] = novo
    for regime in REGIMES:
        faltam = set(pacote.insumos) - set(pacote.precos[regime])
        _exigir(not faltam, f"tabelas de insumos ({regime})", "os mesmos insumos nos dois regimes",
                sorted(codigos.texto("SICRO", c) for c in faltam)[:5])

    for linha in _tabela(arquivos["sintetico"], "Sintético de Composições", _CAB_SINTETICO):
        cod = _cod(codigos.sicro_composicao, linha[0], "Sintético de Composições")
        _exigir(cod not in pacote.sintetico, "Sintético de Composições", "composição única", linha[0])
        pacote.sintetico[cod] = _preco(linha[3])

    _ler_analitico(arquivos["analitico"], pacote)
    _exigir(set(pacote.sintetico) == set(pacote.estrutura), "Analítico × Sintético", "as mesmas composições",
            sorted(codigos.texto("SICRO", c) for c in set(pacote.sintetico) ^ set(pacote.estrutura))[:5])
    for codigo, comp in pacote.estrutura.items():
        for l in comp.linhas:
            existe = l.tipo == "ADICIONAL" or l.codigo in (pacote.insumos if l.tipo == "INSUMO" else pacote.estrutura)
            _exigir(existe, f"composição {codigos.texto('SICRO', codigo)}", "item cadastrado nas tabelas do pacote",
                    codigos.texto("SICRO", l.codigo))
    return pacote


# ---------------------------------------------------------------- conferência e regime desonerado

def _calcular(pacote: PacoteSicro, regime: str) -> dict[int, CustoSicro]:
    """Custo de todas as composições no regime, descendo pelas auxiliares."""
    precos = pacote.precos[regime]
    feitos: dict[int, CustoSicro] = {}

    def custo(codigo: int, caminho: tuple[int, ...]) -> Decimal | None:
        if codigo not in feitos:
            if codigo in caminho:
                raise LayoutDesconhecido(f"composição {codigos.texto('SICRO', codigo)} depende dela mesma")
            feitos[codigo] = custo_sicro(pacote.estrutura[codigo], lambda tipo, c: precos[c] if tipo == "INSUMO"
                                         else custo(c, caminho + (codigo,)))
        return feitos[codigo].custo or None

    for codigo in pacote.estrutura:
        custo(codigo, ())
    pacote.custos[regime] = {c: (r.custo or None) for c, r in feitos.items()}
    return feitos


def conferir(pacote: PacoteSicro) -> list[Conferencia]:
    """Recalcula todas as composições e compara com o publicado (regime sem desoneração), parcela por parcela:
    preço usado em cada linha, custo de cada linha, execução, FIC, subtotal e custo final, além do sintético.
    Depois calcula o regime com desoneração, que o DNIT não publica.
    """
    zero = Decimal(0)
    sd = Conferencia(uf=pacote.uf, regime="SD")
    calculados = _calcular(pacote, "SD")
    precos, custos = pacote.precos["SD"], pacote.custos["SD"]
    for codigo, comp in pacote.estrutura.items():
        pub, r = pacote.publicado[codigo], calculados[codigo]
        publicado = pub.totais["custo"]
        usados = [() if l.tipo == "ADICIONAL" else
                  (precos[l.codigo] or zero, precos[l.codigo_improdutivo] or zero) if l.secao == "A" else
                  ((precos[l.codigo] if l.tipo == "INSUMO" else custos[l.codigo]) or zero,) for l in comp.linhas]
        t = pub.totais
        igual = (usados == pub.precos and r.linhas == pub.linhas and r.execucao == t.get("execucao", zero)
                 and r.fic == t.get("fic", zero) and r.subtotal == t.get("subtotal", zero) and r.custo == publicado
                 and (pacote.sintetico[codigo] or zero) == publicado)
        if not igual:
            sd.divergentes.append((codigo, publicado, r.custo))
        elif not publicado:
            sd.sem_dados += 1
        else:
            sd.conferidas += 1

    cd = Conferencia(uf=pacote.uf, regime="CD", calculado=True)
    _calcular(pacote, "CD")
    cd.sem_dados = sum(1 for v in pacote.custos["CD"].values() if v is None)
    return [sd, cd]
