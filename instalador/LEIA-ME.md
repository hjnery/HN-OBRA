# Instalador do HN OBRA (Windows)

No computador de desenvolvimento, com Python 3.12+ e Node instalados, dê dois cliques em `gerar.bat`.
Ele compila a interface e gera a pasta `dist\HN OBRA`. Copie essa pasta inteira para o outro computador
e abra `HN OBRA.exe` (não precisa de Python nem de Node lá).

Os dados ficam em `%LOCALAPPDATA%\HN OBRA`, fora da pasta do programa: atualizar o programa é trocar a pasta.

Para levar os dados a outro computador: em Configurações, informe a mesma pasta de backup do Google Drive e
restaure a cópia mais recente.

Situação: o empacotamento foi conferido no Linux (o programa empacotado sobe, serve a interface, as dicas e
gera PDF). **No Windows ainda não foi testado**; a janela usa o WebView2, que já vem no Windows 10 e 11.
