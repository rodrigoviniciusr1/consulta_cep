@echo off
REM ============================================================
REM  Inicia o bot do Telegram
REM  ANTES DE RODAR: preencha o arquivo .env com o token do bot.
REM ============================================================

cd /d "%~dp0"

REM Cria o ambiente virtual se ainda nao existir
if not exist ".venv\Scripts\activate.bat" (
    echo Criando ambiente virtual...
    python -m venv .venv
)

REM Ativa o ambiente virtual
call ".venv\Scripts\activate.bat"

REM Instala as dependencias
pip install -r requirements.txt

REM Verifica se o arquivo .env existe
if not exist ".env" (
    echo.
    echo ============================================================
    echo  ATENCAO: o arquivo .env nao foi encontrado!
    echo.
    echo  1. Copie o arquivo ".env.example" para ".env"
    echo  2. Abra o ".env" e cole o token do seu bot do Telegram
    echo     (obtido com o @BotFather) na linha TELEGRAM_BOT_TOKEN=
    echo  3. Rode este script novamente.
    echo ============================================================
    echo.
    pause
    exit /b 1
)

REM Inicia o bot
echo.
echo Iniciando o bot do Telegram... Pressione Ctrl+C para parar.
echo.
python bot_telegram.py

pause