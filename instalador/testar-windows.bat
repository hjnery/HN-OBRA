@echo off
rem Confere o HN OBRA neste computador Windows e grava tudo em conferencia-windows.txt.
rem Uso: dois cliques neste arquivo. Precisa de Python 3.12+ e Node 18+ instalados.
setlocal
cd /d "%~dp0.."
set "LOG=%CD%\conferencia-windows.txt"
set "RESUMO="
echo Conferencia do HN OBRA no Windows - %date% %time% > "%LOG%"
ver >> "%LOG%"

echo [1/6] Verificando Python e Node...
echo. >> "%LOG%" & echo == 1. Python e Node == >> "%LOG%"
python --version >> "%LOG%" 2>&1 || (set "RESUMO=Python nao encontrado. Instale o Python 3.12+ marcando 'Add to PATH'." & goto fim)
call node --version >> "%LOG%" 2>&1 || (set "RESUMO=Node nao encontrado. Instale o Node 18+ do site nodejs.org." & goto fim)

echo [2/6] Instalando dependencias do Python (alguns minutos)...
echo. >> "%LOG%" & echo == 2. pip install == >> "%LOG%"
python -m pip install -e ".[dev,desktop]" pyinstaller >> "%LOG%" 2>&1 || (set "RESUMO=Falhou a instalacao das dependencias do Python." & goto fim)

echo [3/6] Compilando a interface...
echo. >> "%LOG%" & echo == 3. interface == >> "%LOG%"
call npm --prefix interface install >> "%LOG%" 2>&1 || (set "RESUMO=Falhou o npm install da interface." & goto fim)
call npm --prefix interface run build >> "%LOG%" 2>&1 || (set "RESUMO=Falhou a compilacao da interface." & goto fim)

echo [4/6] Rodando os testes automaticos (cerca de 1 minuto)...
echo. >> "%LOG%" & echo == 4. pytest == >> "%LOG%"
python -m pytest -q -p no:cacheprovider >> "%LOG%" 2>&1
if errorlevel 1 (set "TESTES=FALHARAM") else (set "TESTES=passaram")
echo Testes: %TESTES% >> "%LOG%"

echo [5/6] Gerando o programa instalavel...
echo. >> "%LOG%" & echo == 5. pyinstaller == >> "%LOG%"
python -m PyInstaller instalador\hnobra.spec --noconfirm >> "%LOG%" 2>&1 || (set "RESUMO=Testes %TESTES%; falhou a geracao do instalador." & goto fim)

echo [6/6] Abrindo o programa gerado...
echo. >> "%LOG%" & echo == 6. abrir o programa gerado == >> "%LOG%"
start "" "dist\HN OBRA\HN OBRA.exe"
timeout /t 20 /nobreak >nul
tasklist /fi "imagename eq HN OBRA.exe" | find /i "HN OBRA.exe" >nul
if errorlevel 1 (set "ABRIU=fechou sozinho") else (set "ABRIU=abriu e continua aberto")
echo Programa gerado: %ABRIU% >> "%LOG%"
set "RESUMO=Testes %TESTES%; instalador gerado em dist\HN OBRA; programa %ABRIU%."

:fim
echo. >> "%LOG%" & echo == RESUMO: %RESUMO% >> "%LOG%"
echo.
echo %RESUMO%
echo Relatorio completo: %LOG%
start "" notepad "%LOG%"
pause
