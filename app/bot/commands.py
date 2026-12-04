import ast
import operator
import re
from telegram import Update
from telegram.constants import ChatType
from telegram.ext import Application, ChatMemberHandler, CommandHandler, ContextTypes, MessageHandler, filters
from app.markets.service import MarketService
from app.markets.render import render_market
from app.alerts.service import AlertService

_SAFE_OPERATORS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg,
    ast.UAdd: operator.pos, ast.Mod: operator.mod,
}


def _safe_math(expression: str) -> float:
    if len(expression) > 80:
        raise ValueError("Expression too long")
    tree = ast.parse(expression, mode="eval")

    def visit(node):
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPERATORS:
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 8:
                raise ValueError("Exponent too large")
            result = _SAFE_OPERATORS[type(node.op)](left, right)
            if abs(result) > 1e100:
                raise ValueError("Result too large")
            return result
        if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPERATORS:
            return _SAFE_OPERATORS[type(node.op)](visit(node.operand))
        raise ValueError("Unsupported expression")

    return float(visit(tree))


def _market_service(context: ContextTypes.DEFAULT_TYPE) -> MarketService:
    service = context.application.bot_data.get("market_service")
    if service is None:
        service = MarketService()
        context.application.bot_data["market_service"] = service
    return service


async def bot_membership_changed(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    change = update.my_chat_member
    if change is None:
        return
    chat = change.chat
    status = change.new_chat_member.status
    if chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP, ChatType.CHANNEL):
        return
    database = context.application.bot_data["database"]
    if status in ("member", "administrator"):
        await database.register_subscriber(chat.id, chat.type, chat.title)
        if chat.type != ChatType.CHANNEL:
            await context.bot.send_message(
                chat_id=chat.id,
                text="✅ Price Checker is registered. Exchange announcements will be posted here.",
            )
    elif status in ("left", "kicked"):
        await database.deactivate_subscriber(chat.id)


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(
        "👋 Price Checker Python is online. Use /myid to see your Telegram ID."
    )


async def myid_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user, chat = update.effective_user, update.effective_chat
    await update.effective_message.reply_text(
        f"👤 User ID: {user.id if user else 'N/A'}\n💬 Chat ID: {chat.id if chat else 'N/A'}"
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
    service = _market_service(context)
    snapshot = (await service.alpha(symbol) if kind == "alpha" else
                await service.futures(symbol) if kind == "prep" else
                await service.spot(symbol))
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


async def alert_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) != 2:
        await update.effective_message.reply_text("Usage: /alert SYMBOL TARGET_PRICE")
        return
    try:
        symbol, target = context.args[0].upper(), float(context.args[1])
        if not re.fullmatch(r"[A-Z0-9]{2,20}", symbol) or target <= 0:
            raise ValueError
    except ValueError:
        await update.effective_message.reply_text("Enter a valid symbol and positive target price.")
        return
    snapshot = await _market_service(context).spot(symbol)
    if snapshot is None or snapshot.price is None:
        await update.effective_message.reply_text(
            "⚠️ Cannot create alert: current verified spot price is unavailable."
        )
        return
    direction = "above" if target > snapshot.price else "below"
    alert_id = await AlertService(context.application.bot_data["database"]).create(
        update.effective_chat.id, update.effective_user.id, symbol, target, direction
    )
    await update.effective_message.reply_text(
        f"🔔 Alert #{alert_id} set: {symbol} {direction} {target:g} USDT"
    )


async def setwelcome_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = context.application.bot_data["settings"]
    user = update.effective_user
    if user is None or user.id not in settings.admin_id_set:
        await update.effective_message.reply_text("❌ Admin only.")
        return
    if not context.args:
        await update.effective_message.reply_text("Usage: /setwelcome Your welcome message")
        return
    value = " ".join(context.args).strip()
    async with await context.application.bot_data["database"].connect() as connection:
        await connection.execute(
            "INSERT INTO settings(key,value) VALUES('welcome_message',?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=CURRENT_TIMESTAMP",
            (value,),
        )
        await connection.commit()
    await update.effective_message.reply_text("✅ Welcome message saved.")


async def calculator_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message is None or not message.text:
        return
    expression = message.text.strip()
    if not re.fullmatch(r"[0-9+*/().% \-]+", expression):
        return
    if not any(char in expression for char in "+*/%"):
        return
    try:
        await message.reply_text(f"🧮 {_safe_math(expression):g}")
    except (ValueError, ZeroDivisionError, OverflowError, SyntaxError):
        return


async def tracker_not_ready(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(
        "⚠️ This tracker is not enabled yet. It will only report campaigns after its "
        "official/on-chain data sources are connected and verified."
    )


def register_handlers(application: Application) -> None:
    application.add_handler(ChatMemberHandler(
        bot_membership_changed, ChatMemberHandler.MY_CHAT_MEMBER
    ))
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("myid", myid_command))
    application.add_handler(CommandHandler("status", status_command))
    application.add_handler(CommandHandler("coin", coin_command))
    application.add_handler(CommandHandler("alpha", alpha_command))
    application.add_handler(CommandHandler("prep", prep_command))
    application.add_handler(CommandHandler("alert", alert_command))
    application.add_handler(CommandHandler("setwelcome", setwelcome_command))
    for command in ("airdrop", "TGE", "booster"):
        application.add_handler(CommandHandler(command, tracker_not_ready))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, calculator_message))
