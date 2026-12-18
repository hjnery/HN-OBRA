@echo off
rem Gera a pasta dist\HN OBRA com o programa pronto para copiar para outro computador.
cd /d "%~dp0.."
python -m pip install -e ".[desktop]" pyinstaller || exit /b 1
call npm --prefix interface install || exit /b 1
call npm --prefix interface run build || exit /b 1
python -m PyInstaller instalador\hnobra.spec --noconfirm || exit /b 1
echo.
echo Pronto: dist\HN OBRA\HN OBRA.exe
