"""Bot do Telegram para consulta de CEP, CNPJ e Inscrição Estadual (IE).

Requisitos:
    - Criar um bot no Telegram com o @BotFather.
    - Definir a variável de ambiente TELEGRAM_BOT_TOKEN (em um arquivo .env).

Comandos disponíveis:
    /start           -> Mensagem de boas-vindas
    /ajuda           -> Exibe a ajuda
    /cep 01001000    -> Consulta um CEP
    /cnpj <cnpj>     -> Consulta dados cadastrais + Inscrições Estaduais
    /ie <cnpj>       -> Consulta apenas as Inscrições Estaduais

Também é possível enviar apenas um número de CEP ou CNPJ no chat, que o bot
detecta automaticamente.

Para rodar:
    python bot_telegram.py
"""

from __future__ import annotations

import logging
import os
import re

from dotenv import load_dotenv
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from services import (
    CepError,
    CnpjError,
    consultar_cep,
    consultar_cnpj_completo,
    consultar_ie,
)

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Formatação das mensagens
# ---------------------------------------------------------------------------
def _escapar(texto) -> str:
    """Escapa caracteres especiais do MarkdownV2."""
    if texto is None:
        return ""
    caracteres = r"_*[]()~`>#+-=|{}.!"
    return re.sub(f"([{re.escape(caracteres)}])", r"\\\1", str(texto))


def formatar_cep(dados: dict) -> str:
    """Monta a mensagem com os dados do CEP."""
    linhas = [
        "📮 *Consulta de CEP*",
        "",
        f"*CEP:* {_escapar(dados.get('cep'))}",
    ]
    if dados.get("logradouro"):
        linhas.append(f"*Logradouro:* {_escapar(dados['logradouro'])}")
    if dados.get("complemento"):
        linhas.append(f"*Complemento:* {_escapar(dados['complemento'])}")
    if dados.get("bairro"):
        linhas.append(f"*Bairro:* {_escapar(dados['bairro'])}")
    if dados.get("localidade"):
        linhas.append(f"*Cidade:* {_escapar(dados['localidade'])}")
    if dados.get("uf"):
        linhas.append(f"*UF:* {_escapar(dados['uf'])}")
    if dados.get("ddd"):
        linhas.append(f"*DDD:* {_escapar(dados['ddd'])}")
    linhas.append("")
    linhas.append(f"_Fonte: {_escapar(dados.get('fonte'))}_")
    return "\n".join(linhas)


def formatar_cnpj(dados: dict) -> str:
    """Monta a mensagem com os dados cadastrais do CNPJ."""
    linhas = [
        "🏢 *Consulta de CNPJ*",
        "",
        f"*CNPJ:* {_escapar(dados.get('cnpj'))}",
        f"*Razão Social:* {_escapar(dados.get('razao_social'))}",
    ]
    if dados.get("nome_fantasia"):
        linhas.append(f"*Nome Fantasia:* {_escapar(dados['nome_fantasia'])}")
    if dados.get("situacao_cadastral"):
        linhas.append(f"*Situação:* {_escapar(dados['situacao_cadastral'])}")
    if dados.get("natureza_juridica"):
        linhas.append(f"*Natureza jurídica:* {_escapar(dados['natureza_juridica'])}")
    if dados.get("porte"):
        linhas.append(f"*Porte:* {_escapar(dados['porte'])}")
    if dados.get("data_inicio_atividade"):
        linhas.append(
            f"*Início de atividade:* {_escapar(dados['data_inicio_atividade'])}"
        )
    if dados.get("cnae_fiscal_descricao"):
        cnae = dados.get("cnae_fiscal", "")
        linhas.append(
            f"*CNAE:* {_escapar(cnae)} {_escapar(dados['cnae_fiscal_descricao'])}"
        )
    if dados.get("logradouro"):
        endereco = dados["logradouro"]
        if dados.get("numero"):
            endereco += f", {dados['numero']}"
        linhas.append(f"*Endereço:* {_escapar(endereco)}")
    if dados.get("bairro"):
        linhas.append(f"*Bairro:* {_escapar(dados['bairro'])}")
    if dados.get("municipio"):
        linhas.append(f"*Município:* {_escapar(dados['municipio'])}")
    if dados.get("uf"):
        linhas.append(f"*UF:* {_escapar(dados['uf'])}")
    if dados.get("cep"):
        linhas.append(f"*CEP:* {_escapar(dados['cep'])}")
    linhas.append("")
    linhas.append(f"_Fonte: {_escapar(dados.get('fonte'))}_")
    return "\n".join(linhas)


def formatar_ie(inscricoes: list, status_ie: str, ie_principal: str | None) -> str:
    """Monta o bloco de Inscrições Estaduais para a mensagem."""
    linhas = ["", "📋 *Inscrições Estaduais (IE)*"]

    if not inscricoes:
        linhas.append("_Nenhuma IE encontrada._")
        if status_ie:
            linhas.append(f"_{_escapar(status_ie)}_")
        return "\n".join(linhas)

    for i in inscricoes:
        situacao = "ATIVA" if i.get("ativo") else "INATIVA"
        marca = ""
        if ie_principal and i["inscricao_estadual"] == ie_principal:
            marca = " ⭐"
        linhas.append(
            f"• `{_escapar(i.get('inscricao_estadual'))}`{marca} "
            f"- {_escapar(i.get('uf'))} ({_escapar(situacao)})"
        )

    if status_ie:
        linhas.append("")
        linhas.append(f"_{_escapar(status_ie)}_")

    return "\n".join(linhas)


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Mensagem de boas-vindas."""
    texto = (
        "👋 *Bem-vindo ao Bot de Consultas!*\n\n"
        "Eu consulto *CEP*, *CNPJ* e *Inscrição Estadual (IE)* de forma gratuita.\n\n"
        "Comandos disponíveis:\n"
        "• `/cep 01001000` — consulta um CEP\n"
        "• `/cnpj 00000000000000` — dados cadastrais + IE\n"
        "• `/ie 00000000000000` — apenas as Inscrições Estaduais\n\n"
        "Você também pode simplesmente enviar um CEP ou CNPJ "
        "que eu detecto automaticamente. 🙂"
    )
    await update.message.reply_text(texto, parse_mode=ParseMode.MARKDOWN)


async def cmd_ajuda(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Exibe a ajuda."""
    await cmd_start(update, context)


async def cmd_cep(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Consulta um CEP informado via comando."""
    if not context.args:
        await update.message.reply_text(
            "Use: /cep 01001000", parse_mode=ParseMode.MARKDOWN
        )
        return

    cep = context.args[0]
    await _responder_cep(update, cep)


async def cmd_cnpj(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Consulta um CNPJ (dados cadastrais + IE) informado via comando."""
    if not context.args:
        await update.message.reply_text(
            "Use: /cnpj 00000000000000", parse_mode=ParseMode.MARKDOWN
        )
        return

    cnpj = context.args[0]
    await _responder_cnpj(update, cnpj)


async def cmd_ie(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Consulta as Inscrições Estaduais (IE) de um CNPJ."""
    if not context.args:
        await update.message.reply_text(
            "Use: /ie 00000000000000", parse_mode=ParseMode.MARKDOWN
        )
        return

    cnpj = context.args[0]
    try:
        dados = consultar_ie(cnpj)
        texto = (
            "📋 *Consulta de IE*\n\n"
            f"*CNPJ:* {_escapar(dados['cnpj'])}\n"
            f"*Razão Social:* {_escapar(dados['razao_social'])}\n"
            f"*UF da empresa:* {_escapar(dados['uf'])}"
        )
        texto += formatar_ie(
            dados["inscricoes_estaduais"],
            dados["status_ie"],
            dados["ie_principal"],
        )
        await update.message.reply_text(texto, parse_mode=ParseMode.MARKDOWN_V2)
    except CnpjError as exc:
        await update.message.reply_text(
            f"❌ {_escapar(exc)}", parse_mode=ParseMode.MARKDOWN_V2
        )


async def _responder_cep(update: Update, cep: str) -> None:
    try:
        dados = consultar_cep(cep)
        await update.message.reply_text(
            formatar_cep(dados), parse_mode=ParseMode.MARKDOWN_V2
        )
    except CepError as exc:
        await update.message.reply_text(
            f"❌ {_escapar(exc)}", parse_mode=ParseMode.MARKDOWN_V2
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Erro inesperado ao consultar CEP")
        await update.message.reply_text(
            f"❌ Erro inesperado: {_escapar(exc)}",
            parse_mode=ParseMode.MARKDOWN_V2,
        )


async def _responder_cnpj(update: Update, cnpj: str) -> None:
    try:
        completo = consultar_cnpj_completo(cnpj)
        texto = (
            formatar_cnpj(completo["empresa"])
            + "\n"
            + formatar_ie(
                completo["inscricoes_estaduais"],
                completo["status_ie"],
                completo["ie_principal"],
            )
        )
        await update.message.reply_text(texto, parse_mode=ParseMode.MARKDOWN_V2)
    except CnpjError as exc:
        await update.message.reply_text(
            f"❌ {_escapar(exc)}", parse_mode=ParseMode.MARKDOWN_V2
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Erro inesperado ao consultar CNPJ")
        await update.message.reply_text(
            f"❌ Erro inesperado: {_escapar(exc)}",
            parse_mode=ParseMode.MARKDOWN_V2,
        )


async def mensagem_livre(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Detecta CEP (8 dígitos) ou CNPJ (14 dígitos) em mensagens livres."""
    texto = (update.message.text or "").strip()
    numeros = re.sub(r"\D", "", texto)

    if len(numeros) == 8:
        await _responder_cep(update, numeros)
    elif len(numeros) == 14:
        await _responder_cnpj(update, numeros)
    else:
        await update.message.reply_text(
            "🤔 Não entendi. Envie um *CEP* (8 dígitos) ou um *CNPJ* (14 dígitos), "
            "ou use os comandos /cep, /cnpj e /ie.",
            parse_mode=ParseMode.MARKDOWN,
        )


# ---------------------------------------------------------------------------
# Inicialização
# ---------------------------------------------------------------------------
def main() -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit(
            "Defina a variável TELEGRAM_BOT_TOKEN no arquivo .env antes de rodar o bot."
        )

    application = Application.builder().token(token).build()

    application.add_handler(CommandHandler("start", cmd_start))
    application.add_handler(CommandHandler("ajuda", cmd_ajuda))
    application.add_handler(CommandHandler("help", cmd_ajuda))
    application.add_handler(CommandHandler("cep", cmd_cep))
    application.add_handler(CommandHandler("cnpj", cmd_cnpj))
    application.add_handler(CommandHandler("ie", cmd_ie))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, mensagem_livre)
    )

    logger.info("Bot iniciado. Pressione Ctrl+C para parar.")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()