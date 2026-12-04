import re
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
from app.markets.service import MarketService
from app.markets.render import render_market


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(
        "👋 Price Checker Python is online. Use /myid to see your Telegram ID."
    )


async def myid_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    chat = update.effective_chat
    await update.effective_message.reply_text(
        f"👤 User ID: {user.id if user else 'N/A'}\n"
        f"💬 Chat ID: {chat.id if chat else 'N/A'}"
    )


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(
        "🛠 Core bot is running. Some exchange and campaign data integrations are not enabled yet."
    )


async def _market_command(update: Update, context: ContextTypes.DEFAULT_TYPE, kind: str) -> None:
    args = context.args
    if not args:
        await update.effective_message.reply_text(f"Usage: /{kind} [quantity] SYMBOL")
        return
    quantity = None
    if len(args) >= 2:
        try:
            quantity = float(args[0])
            if quantity <= 0:
                raise ValueError
            symbol = args[1].upper()
        except ValueError:
            await update.effective_message.reply_text("Quantity must be a positive number.")
            return
    else:
        symbol = args[0].upper()
    if not re.fullmatch(r"[A-Z0-9]{2,20}", symbol):
        await update.effective_message.reply_text("Please provide a valid token symbol.")
        return

    service = context.application.bot_data.get("market_service")
    if service is None:
        service = MarketService()
        context.application.bot_data["market_service"] = service

    if kind == "alpha":
        snapshot = await service.alpha(symbol)
    elif kind == "prep":
        snapshot = await service.futures(symbol)
    else:
        snapshot = await service.spot(symbol)

    if snapshot is None:
        await update.effective_message.reply_text(
            "⚠️ Verified data is not available for this request yet. "
            "The bot will not substitute unrelated market data."
        )
        return
    await update.effective_message.reply_text(render_market(snapshot, quantity))


async def coin_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _market_command(update, context, "coin")


async def alpha_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _market_command(update, context, "alpha")


async def prep_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _market_command(update, context, "prep")


async def tracker_not_ready(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(
        "⚠️ This tracker is not enabled yet. It will only report campaigns after its "
        "official/on-chain data sources are connected and verified."
    )


def register_handlers(application: Application) -> None:
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("myid", myid_command))
    application.add_handler(CommandHandler("status", status_command))
    application.add_handler(CommandHandler("coin", coin_command))
    application.add_handler(CommandHandler("alpha", alpha_command))
    application.add_handler(CommandHandler("prep", prep_command))
    for command in ("airdrop", "TGE", "booster"):
        application.add_handler(CommandHandler(command, tracker_not_ready))
