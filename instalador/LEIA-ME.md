# Instalador do HN OBRA (Windows)

No computador de desenvolvimento, com Python 3.12+ e Node instalados, dê dois cliques em `gerar.bat`.
Ele compila a interface e gera a pasta `dist\HN OBRA`. Copie essa pasta inteira para o outro computador
e abra `HN OBRA.exe` (não precisa de Python nem de Node lá).

Os dados ficam em `%LOCALAPPDATA%\HN OBRA`, fora da pasta do programa: atualizar o programa é trocar a pasta.

Para levar os dados a outro computador: em Configurações, informe a mesma pasta de backup do Google Drive e
restaure a cópia mais recente.

## Conferir neste computador

Dê dois cliques em `testar-windows.bat`. Ele instala as dependências, compila a interface, roda os testes,
gera o programa e o abre; no fim abre o relatório `conferencia-windows.txt` (na pasta do repositório) com o
resumo na última linha. Se algo falhar, mande esse arquivo.

Situação: conferido no Windows em 18/12/2026 (Python 3.14, Node 26): `pytest` passa, a janela abre, o `gerar.bat`
gera o programa e o `HN OBRA.exe` importa a amostra do SINAPI (PI) e gera o PDF do orçamento. A janela usa o WebView2,
que já vem no Windows 10 e 11. O `gerar.bat` chama `python -m pip` e `python -m PyInstaller`, então não precisa da
pasta `Scripts` do Python no PATH; o Node precisa estar no PATH.
