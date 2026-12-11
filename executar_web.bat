@echo off
REM ============================================================
REM  Inicia a interface web (Flask)
REM  Execute este arquivo com duplo clique ou pelo terminal.
REM ============================================================

cd /d "%~dp0"

REM Cria o ambiente virtual se ainda nao existir
if not exist ".venv\Scripts\activate.bat" (
    echo Criando ambiente virtual...
    python -m venv .venv
)

REM Ativa o ambiente virtual
call ".venv\Scripts\activate.bat"

REM Instala as dependencias, se necessario
pip install -r requirements.txt

REM Inicia a aplicacao web
echo.
echo ============================================================
echo  Abra o navegador em: http://127.0.0.1:5000
echo  Pressione Ctrl+C para parar.
echo ============================================================
echo.
python app.py

pause