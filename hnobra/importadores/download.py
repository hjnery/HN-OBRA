"""Verificação e download dos pacotes das bases: SINAPI (Caixa, mensal) e SICRO (DNIT, trimestral, por UF).

O endereço segue o nome do arquivo publicado (SINAPI-AAAA-MM-formato-xlsx.zip). O modelo abaixo
ainda precisa ser confirmado com um link copiado do site; por isso ele fica em configuração e,
se o download falhar, o app pede o ZIP manualmente. Nada é importado sem o OK do usuário.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

MODELO_URL_SINAPI = "https://www.caixa.gov.br/Downloads/sinapi-relatorios-mensais/SINAPI-{ano}-{mes:02d}-formato-xlsx.zip"


# Endereço conferido em 17/12/2026 com o pacote real do Piauí (julho/2026). Alguns trimestres antigos fogem do
# padrão (ex.: ".../2025/outubro-2025/..." e versões "revisado"); nesses casos o usuário aponta o arquivo baixado.
MODELO_URL_SICRO = ("https://www.gov.br/dnit/pt-br/assuntos/planejamento-e-pesquisa/custos-referenciais/"
                    "sistemas-de-custos/sicro/relatorios/relatorios-sicro/{regiao}/{estado}/{ano}/{nome_mes}/"
                    "{uf}-{mes:02d}-{ano}.7z")
_ESTADOS_SICRO = {
    "norte": {"AC": "acre", "AP": "amapa", "AM": "amazonas", "PA": "para", "RO": "rondonia", "RR": "roraima",
              "TO": "tocantins"},
    "nordeste": {"AL": "alagoas", "BA": "bahia", "CE": "ceara", "MA": "maranhao", "PB": "paraiba", "PE": "pernambuco",
                 "PI": "piaui", "RN": "rio-grande-do-norte", "SE": "sergipe"},
    "centro-oeste": {"DF": "distrito-federal", "GO": "goias", "MT": "mato-grosso", "MS": "mato-grosso-do-sul"},
    "sudeste": {"ES": "espirito-santo", "MG": "minas-gerais", "RJ": "rio-de-janeiro", "SP": "sao-paulo"},
    "sul": {"PR": "parana", "RS": "rio-grande-do-sul", "SC": "santa-catarina"},
}
_MESES = ("janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
          "novembro", "dezembro")
TRIMESTRES_SICRO = (1, 4, 7, 10)


@dataclass
class Verificacao:
    mes: str  # AAAA-MM
    situacao: str  # "disponivel", "nao_publicado", "erro"
    url: str
    detalhe: str = ""
    base: str = "SINAPI"
    uf: str = ""


def proximo_mes(mes: str) -> str:
    ano, m = int(mes[:4]), int(mes[5:])
    return f"{ano + (m == 12)}-{1 if m == 12 else m + 1:02d}"


def url_do_mes(mes: str, modelo: str = MODELO_URL_SINAPI) -> str:
    return modelo.format(ano=int(mes[:4]), mes=int(mes[5:]))


def _existe(url: str) -> bool:
    try:
        with urlopen(Request(url, method="HEAD", headers={"User-Agent": "HN-OBRA"}), timeout=20) as r:
            return r.status == 200
    except HTTPError as erro:
        if erro.code == 404:
            return False
        raise


def verificar_novos_meses(ultimo_importado: str | None, hoje: date | None = None,
                          existe: Callable[[str], bool] = _existe, modelo: str = MODELO_URL_SINAPI) -> list[Verificacao]:
    """Lista os meses depois do último importado, até o mês atual, dizendo quais já foram publicados."""
    hoje = hoje or date.today()
    limite = f"{hoje.year}-{hoje.month:02d}"
    mes = proximo_mes(ultimo_importado) if ultimo_importado else limite
    resultado = []
    while mes <= limite:
        url = url_do_mes(mes, modelo)
        try:
            situacao = "disponivel" if existe(url) else "nao_publicado"
            resultado.append(Verificacao(mes, situacao, url))
        except (URLError, HTTPError, OSError) as erro:
            resultado.append(Verificacao(mes, "erro", url, str(erro)))
        mes = proximo_mes(mes)
    return resultado


def url_sicro(uf: str, mes: str, modelo: str = MODELO_URL_SICRO) -> str:
    uf = uf.upper()
    regiao = next((r for r, estados in _ESTADOS_SICRO.items() if uf in estados), None)
    if regiao is None:
        raise ValueError(f"UF desconhecida: {uf}")
    ano, m = int(mes[:4]), int(mes[5:])
    return modelo.format(regiao=regiao, estado=_ESTADOS_SICRO[regiao][uf], ano=ano, nome_mes=_MESES[m - 1],
                         uf=uf.lower(), mes=m)


def _existe_sicro(url: str) -> bool:
    """O site do DNIT recusa HEAD; pede só o primeiro byte do arquivo."""
    try:
        with urlopen(Request(url, headers={"User-Agent": "HN-OBRA", "Range": "bytes=0-0"}), timeout=20) as r:
            return r.status in (200, 206)
    except HTTPError as erro:
        if erro.code == 404:
            return False
        raise


def _trimestre_seguinte(mes: str) -> str:
    ano, m = int(mes[:4]), int(mes[5:])
    return f"{ano + (m >= 10)}-{1 if m >= 10 else m + 3:02d}"


def verificar_sicro(uf: str, ultimo_importado: str | None, hoje: date | None = None,
                    existe: Callable[[str], bool] = _existe_sicro) -> list[Verificacao]:
    """Trimestres do SICRO da UF depois do último importado, dizendo quais já foram publicados.

    Sem nada importado, procura do trimestre atual para trás (o DNIT publica com meses de atraso) e devolve o mais
    recente que existir, olhando até um ano atrás.
    """
    hoje = hoje or date.today()
    atual = f"{hoje.year}-{max(t for t in TRIMESTRES_SICRO if t <= hoje.month):02d}"

    def checar(mes: str) -> Verificacao:
        url = url_sicro(uf, mes)
        try:
            return Verificacao(mes, "disponivel" if existe(url) else "nao_publicado", url, base="SICRO", uf=uf.upper())
        except (URLError, HTTPError, OSError) as erro:
            return Verificacao(mes, "erro", url, str(erro), base="SICRO", uf=uf.upper())

    if ultimo_importado:
        saida, mes = [], _trimestre_seguinte(ultimo_importado)
        while mes <= atual:
            saida.append(checar(mes))
            mes = _trimestre_seguinte(mes)
        return saida
    mes = atual
    for _ in range(5):
        v = checar(mes)
        if v.situacao != "nao_publicado":
            return [v]
        ano, m = int(mes[:4]), int(mes[5:])
        mes = f"{ano - (m == 1)}-{10 if m == 1 else m - 3:02d}"
    return []


def baixar(url: str, destino: Path) -> Path:
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_suffix(".parcial")
    with urlopen(Request(url, headers={"User-Agent": "HN-OBRA"}), timeout=120) as r, open(temporario, "wb") as f:
        while bloco := r.read(1 << 20):
            f.write(bloco)
    temporario.replace(destino)
    return destino
