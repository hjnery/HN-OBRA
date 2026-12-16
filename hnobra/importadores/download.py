"""Verificação e download do pacote mensal do SINAPI no site da Caixa.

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


@dataclass
class Verificacao:
    mes: str  # AAAA-MM
    situacao: str  # "disponivel", "nao_publicado", "erro"
    url: str
    detalhe: str = ""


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


def baixar(url: str, destino: Path) -> Path:
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_suffix(".parcial")
    with urlopen(Request(url, headers={"User-Agent": "HN-OBRA"}), timeout=120) as r, open(temporario, "wb") as f:
        while bloco := r.read(1 << 20):
            f.write(bloco)
    temporario.replace(destino)
    return destino
