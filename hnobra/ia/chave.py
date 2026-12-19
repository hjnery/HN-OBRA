"""Chave da API da Anthropic do usuário.

Fica num arquivo da pasta de dados, fora dos bancos: o backup copia só os bancos e os projetos, então a chave não
vai para o Google Drive. Sem arquivo, vale a variável ANTHROPIC_API_KEY ou o login `ant auth login` do computador.
"""

import os
from pathlib import Path

ARQUIVO = "chave-anthropic.txt"


def _arquivo(pasta_dados) -> Path:
    return Path(pasta_dados) / ARQUIVO


def ler(pasta_dados) -> str | None:
    arq = _arquivo(pasta_dados)
    if not arq.is_file():
        return None
    texto = arq.read_text(encoding="utf-8").strip()
    return texto or None


def gravar(pasta_dados, chave: str) -> None:
    chave = (chave or "").strip()
    if not chave.startswith("sk-ant-") or len(chave) < 20 or any(c.isspace() for c in chave):
        raise ValueError("isso não parece uma chave da API da Anthropic (começa com “sk-ant-”)")
    Path(pasta_dados).mkdir(parents=True, exist_ok=True)
    _arquivo(pasta_dados).write_text(chave, encoding="utf-8")


def apagar(pasta_dados) -> None:
    _arquivo(pasta_dados).unlink(missing_ok=True)


def _tem_perfil() -> bool:
    pasta = os.environ.get("ANTHROPIC_CONFIG_DIR") or Path.home() / ".config" / "anthropic"
    return Path(pasta).is_dir() and any(Path(pasta).iterdir())


def situacao(pasta_dados) -> dict:
    """Onde está a chave, mostrando só os 4 últimos caracteres."""
    arquivo = ler(pasta_dados)
    if arquivo:
        return {"configurada": True, "origem": "arquivo", "final": arquivo[-4:]}
    ambiente = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if ambiente:
        return {"configurada": True, "origem": "ambiente", "final": ambiente[-4:]}
    if _tem_perfil():
        return {"configurada": True, "origem": "perfil", "final": ""}
    return {"configurada": False, "origem": "nenhuma", "final": ""}


def criar_cliente(pasta_dados):
    import anthropic

    chave = ler(pasta_dados)
    opcoes = {"max_retries": 4, "timeout": 900.0}
    return anthropic.Anthropic(api_key=chave, **opcoes) if chave else anthropic.Anthropic(**opcoes)
