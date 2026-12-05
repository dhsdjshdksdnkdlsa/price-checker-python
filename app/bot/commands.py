import ast
import asyncio
import html
import operator
import re
import time

import httpx
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from telegram import Update
from telegram.constants import ChatType
from telegram.ext import (
    Application,
    ChatMemberHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.alerts.service import AlertService
from app.markets.render import render_market
from app.markets.service import MarketService
from app.trackers.alpha_airdrop import AlphaAirdrop, render_active
from app.trackers.alpha_tge import TGE
from app.trackers.booster import BoosterCampaign, RewardGroup
from app.trackers.rendering import render_booster_campaign, render_tge_live

_SAFE_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
    ast.Mod: operator.mod,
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


def _decimal(value):
    return Decimal(str(value)) if value not in (None, "") else None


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


async def new_member_welcome(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    change = update.chat_member
    if change is None or change.chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    old_status, new_status = change.old_chat_member.status, change.new_chat_member.status
    if old_status not in ("left", "kicked") or new_status not in (
        "member",
        "administrator",
        "restricted",
    ):
        return
    member = change.new_chat_member.user
    if member.is_bot:
        return
    async with await context.application.bot_data["database"].connect() as db:
        cursor = await db.execute("SELECT value FROM settings WHERE key='welcome_message'")
        row = await cursor.fetchone()
    if row is None:
        return
    message = str(row["value"]).replace("{first_name}", member.first_name or "")
    message = message.replace("{username}", f"@{member.username}" if member.username else "")
    await context.bot.send_message(chat_id=change.chat.id, text=message)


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
        "🛠 Price Checker is running. Use /coin, /alpha, /prep, /alert or /announcement."
    )


async def _market_command(update: Update, context: ContextTypes.DEFAULT_TYPE, kind: str) -> None:
    args = context.args
    if not args:
        await update.effective_message.reply_text(
            f"Usage: /{kind} [quantity] BASE [QUOTE] (default quote: USDT)"
        )
        return

    quantity = None
    pair_args = args
    if len(args) >= 2:
        try:
            candidate = float(args[0])
            if candidate <= 0:
                raise ValueError
            quantity = candidate
            pair_args = args[1:]
        except ValueError:
            pass

    if len(pair_args) == 1:
        raw_pair = pair_args[0].upper()
    elif len(pair_args) == 2:
        raw_pair = f"{pair_args[0].upper()}/{pair_args[1].upper()}"
    else:
        await update.effective_message.reply_text(
            f"Usage: /{kind} [quantity] BASE [QUOTE] (example: /{kind} BTC USDC)"
        )
        return

    try:
        from app.markets.pairs import split_pair

        resolved = None
        application = getattr(context, "application", None)
        bot_data = getattr(application, "bot_data", {}) if application is not None else {}
        database = bot_data.get("database")
        if kind == "coin" and len(pair_args) == 1 and database is not None:
            resolved = await database.resolve_market_pair(raw_pair)
        base, quote = resolved or split_pair(raw_pair)
    except ValueError as exc:
        await update.effective_message.reply_text(f"⚠️ {exc}")
        return

    pair = f"{base}/{quote}"
    if kind == "alpha" and quote != "USDT":
        await update.effective_message.reply_text(
            "⚠️ Binance Alpha currently provides USDT-quoted prices only."
        )
        return

    service = _market_service(context)
    snapshot = (
        await service.alpha(base)
        if kind == "alpha"
        else await service.futures(pair)
        if kind == "prep"
        else await service.spot(pair)
    )
    if snapshot is None:
        await update.effective_message.reply_text(
            f"⚠️ Verified data for {pair} is not available on the supported providers. "
            "The bot will not substitute a different quote pair."
        )
        return
    await update.effective_message.reply_text(
        render_market(snapshot, quantity, include_rank=kind == "coin")
    )


async def coin_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _market_command(update, context, "coin")


async def alpha_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _market_command(update, context, "alpha")


async def prep_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _market_command(update, context, "prep")


async def announcement_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args or context.args[0].lower() not in ("binance", "okx"):
        await update.effective_message.reply_text(
            "Usage: /announcement binance [date or topic]\n"
            "       /announcement okx [date or topic]"
        )
        return

    exchange = context.args[0].lower()
    query = " ".join(context.args[1:]).strip()
    published_date = None
    topic = None
    if query:
        cleaned = query.replace(",", " ").strip()
        formats = ("%d %b %Y", "%d %B %Y", "%d %b", "%d %B", "%Y-%m-%d")
        for date_format in formats:
            try:
                parsed = datetime.strptime(cleaned, date_format)
                if "%Y" not in date_format:
                    parsed = parsed.replace(year=datetime.now(ZoneInfo("Asia/Karachi")).year)
                published_date = parsed.strftime("%Y-%m-%d")
                break
            except ValueError:
                continue
        if published_date is None:
            topic = query

    database = context.application.bot_data["database"]
    rows = await database.search_announcements(
        exchange, published_date=published_date, topic=topic, limit=20 if published_date else 10
    )
    if not rows:
        await update.effective_message.reply_text(
            "No matching archived announcements found. The archive starts collecting "
            "items while the live scanner is running."
        )
        return

    for row in rows:
        title = html.escape(row["title"])
        url = html.escape(row["url"], quote=True)
        message = (
            f"{title}\n\n"
            f"🕒 {html.escape(row['published_at'])}\n"
            f'<a href="{url}">🔗 Open link</a>'
        )
        await update.effective_message.reply_text(
            message, parse_mode="HTML", disable_web_page_preview=True
        )


async def alert_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) not in (2, 3):
        await update.effective_message.reply_text(
            "Usage: /alert SYMBOL TARGET_PRICE [above|below]"
        )
        return
    try:
        symbol, target = context.args[0].upper(), float(context.args[1])
        requested_direction = context.args[2].lower() if len(context.args) == 3 else None
        if (
            not re.fullmatch(r"[A-Z0-9]{2,20}", symbol)
            or target <= 0
            or requested_direction not in (None, "above", "below")
        ):
            raise ValueError
    except ValueError:
        await update.effective_message.reply_text(
            "Enter a valid symbol, positive target, and optional above/below direction."
        )
        return
    snapshots = await _market_service(context).spot_all(symbol)
    snapshot = next((item for item in snapshots if item.price is not None), None)
    if snapshot is None:
        await update.effective_message.reply_text(
            "⚠️ Cannot create alert: current verified spot price is unavailable."
        )
        return
    direction = requested_direction or ("above" if target > snapshot.price else "below")
    already_hit = next(
        (
            item for item in snapshots
            if item.price is not None
            and (
                float(item.price) >= target
                if direction == "above"
                else float(item.price) <= target
            )
        ),
        None,
    )
    if already_hit is not None:
        await update.effective_message.reply_text(
            "🔔 PRICE ALERT ALREADY HIT\n\n"
            f"🪙 {symbol}\n🎯 Target: {target:g} USDT\n"
            f"💵 Current: {float(already_hit.price):g} USDT\n"
            f"🔎 Source: {already_hit.source}"
        )
        return
    alert_service = AlertService(context.application.bot_data["database"])
    chat_id = update.effective_chat.id
    # Display alert numbers locally per chat, so after /delalerts the next
    # alert starts at #1 even though SQLite keeps its internal primary keys.
    display_number = len(await alert_service.active(chat_id=chat_id)) + 1
    await alert_service.create(
        chat_id, update.effective_user.id, symbol, target, direction
    )
    await update.effective_message.reply_text(
        f"🔔 Alert #{display_number} set: {symbol} {direction} {target:g} USDT"
    )


async def alerts_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if chat is None:
        return
    rows = await AlertService(context.application.bot_data["database"]).active(chat_id=chat.id)
    if not rows:
        await update.effective_message.reply_text("🔕 No active price alerts in this chat.")
        return
    lines = ["🔔 ACTIVE PRICE ALERTS", ""]
    for display_number, row in enumerate(rows, start=1):
        direction = "ABOVE" if row["direction"] == "above" else "BELOW"
        lines.append(
            f"#{display_number}  {row['symbol']}  {direction} "
            f"{float(row['target_price']):g} USDT"
        )
    # Keep each Telegram message comfortably below Telegram's message limit.
    chunk = ""
    for line in lines:
        candidate = f"{chunk}\n{line}" if chunk else line
        if len(candidate) > 3500:
            await update.effective_message.reply_text(chunk)
            chunk = line
        else:
            chunk = candidate
    if chunk:
        await update.effective_message.reply_text(chunk)


async def delalerts_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if chat is None:
        return
    count = await AlertService(context.application.bot_data["database"]).delete_all(chat.id)
    if count:
        await update.effective_message.reply_text(f"🗑️ Deleted {count} active price alert(s) in this chat.")
    else:
        await update.effective_message.reply_text("🔕 There are no active price alerts to delete in this chat.")


async def delalert_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) != 1 or not re.fullmatch(r"[A-Z0-9]{2,20}", context.args[0].upper()):
        await update.effective_message.reply_text("Usage: /delalert SYMBOL  (example: /delalert BTC)")
        return
    chat = update.effective_chat
    if chat is None:
        return
    symbol = context.args[0].upper()
    count = await AlertService(context.application.bot_data["database"]).delete_symbol(
        chat.id, symbol
    )
    if count:
        await update.effective_message.reply_text(
            f"🗑️ Deleted {count} active {symbol} alert(s) in this chat."
        )
    else:
        await update.effective_message.reply_text(
            f"🔎 No active {symbol} alerts found in this chat."
        )


async def airdrop_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    rows = await context.application.bot_data["database"].get_active_campaigns("alpha_airdrop")
    if not rows:
        await update.effective_message.reply_text("❌ No Active Alpha Airdrop")
        return
    for row in rows:
        item = AlphaAirdrop(
            token=row.get("token"),
            network=row.get("network"),
            required_points=row.get("required_points"),
            cost=row.get("cost"),
            campaign_type=row.get("campaign_type"),
            total_slots=row.get("total_slots"),
            start_utc=row.get("start_utc"),
            contract=row.get("contract"),
            claimed_percent=row.get("claimed_percent"),
        )
        await update.effective_message.reply_text(render_active(item))


async def tge_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    rows = await context.application.bot_data["database"].get_active_campaigns("alpha_tge")
    if not rows:
        await update.effective_message.reply_text("❌ No TGE Live")
        return
    for row in rows:
        tge = TGE(
            token=row["token"],
            contract=row["contract"],
            offering=_decimal(row.get("offering")),
            target_bnb=_decimal(row.get("target_bnb")),
            raised_bnb=_decimal(row.get("raised_bnb")),
            user_cap_bnb=_decimal(row.get("user_cap_bnb")),
            token_price_bnb=_decimal(row.get("token_price_bnb")),
            bnb_usd=_decimal(row.get("bnb_usd")),
            participants=row.get("participants"),
            slots=row.get("slots"),
            start_utc=row.get("start_utc"),
            end_utc=row.get("end_utc"),
            campaign_type=row.get("campaign_type"),
            required_points=row.get("required_points"),
            cost=_decimal(row.get("cost")),
        )
        await update.effective_message.reply_text(render_tge_live(tge))


async def booster_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    rows = await context.application.bot_data["database"].get_active_campaigns("booster")
    if not rows:
        await update.effective_message.reply_text("❌ No Booster Live")
        return
    for row in rows:
        groups = [
            RewardGroup(
                task_names=group.get("task_names", []),
                reward_pool=_decimal(group.get("reward_pool")),
                slots=group.get("slots"),
                reward_currency=group.get("reward_currency", "USDC"),
                winner_count=group.get("winner_count"),
                random_winners=bool(group.get("random_winners", False)),
                tier_label=group.get("tier_label"),
                eligibility=group.get("eligibility"),
            )
            for group in row.get("reward_groups", [])
        ]
        campaign = BoosterCampaign(
            name=row.get("name", "N/A"),
            reward_pool=row.get("reward_pool_display"),
            alpha_points=row.get("alpha_points"),
            cost=row.get("cost"),
            tasks=row.get("tasks", []),
            reward_groups=groups,
            starts_utc=row.get("starts_utc"),
            ends_utc=row.get("ends_utc"),
            url=row.get("url"),
            live_verified=True,
            usdc_usd=_decimal(row.get("usdc_usd")),
        )
        await update.effective_message.reply_text(
            render_booster_campaign(campaign),
            parse_mode="HTML",
            disable_web_page_preview=True,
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


async def test_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Check public API connectivity for every configured spot and futures exchange."""
    message = update.effective_message
    if message is None:
        return

    spot_checks = [
        ("Binance", "https://api.binance.com/api/v3/ping"),
        ("Binance", "https://api-gcp.binance.com/api/v3/ping"),
        ("Binance", "https://api1.binance.com/api/v3/ping"),
        ("Binance", "https://api2.binance.com/api/v3/ping"),
        ("Binance", "https://api3.binance.com/api/v3/ping"),
        ("Binance", "https://api4.binance.com/api/v3/ping"),
        ("Binance", "https://data-api.binance.vision/api/v3/ping"),
        ("OKX", "https://www.okx.com/api/v5/public/time"),
        ("Bitget", "https://api.bitget.com/api/v2/public/time"),
        ("Bybit", "https://api.bybit.com/v5/market/time"),
        ("MEXC", "https://api.mexc.com/api/v3/time"),
        ("Gate.io", "https://api.gateio.ws/api/v4/spot/currency_pairs"),
        ("KuCoin", "https://api.kucoin.com/api/v1/timestamp"),
        ("Kraken", "https://api.kraken.com/0/public/Time"),
        ("BingX", "https://open-api.bingx.com/openApi/spot/v1/common/symbols"),
        ("Coinbase", "https://api.exchange.coinbase.com/time"),
        ("HTX", "https://api.huobi.pro/v1/common/timestamp"),
        ("Upbit", "https://api.upbit.com/v1/market/all?isDetails=false"),
        ("WEEX", "https://api-spot.weex.com/api/v3/market/ticker/24hr?symbol=BTCUSDT"),
    ]
    futures_checks = [
        ("Binance Futures", "https://fapi.binance.com/fapi/v1/ping"),
        ("OKX Futures", "https://www.okx.com/api/v5/public/time"),
        ("Bitget Futures", "https://api.bitget.com/api/v2/public/time"),
        ("Bybit Futures", "https://api.bybit.com/v5/market/time"),
        ("MEXC Futures", "https://contract.mexc.com/api/v1/contract/ping"),
        ("Gate.io Futures", "https://api.gateio.ws/api/v4/futures/usdt/contracts"),
        ("KuCoin Futures", "https://api-futures.kucoin.com/api/v1/timestamp"),
        ("Kraken Futures", "https://futures.kraken.com/derivatives/api/v3/time"),
        ("BingX Futures", "https://open-api.bingx.com/openApi/swap/v2/server/time"),
    ]

    async def check(client: httpx.AsyncClient, name: str, url: str) -> tuple[str, str, float, str]:
        started = time.perf_counter()
        try:
            response = await client.get(url)
            elapsed = (time.perf_counter() - started) * 1000
            status = response.status_code
            if 200 <= status < 400:
                state = "SLOW" if elapsed >= 1500 else "ONLINE"
                detail = f"HTTP {status}"
            else:
                state = "OFFLINE"
                detail = f"HTTP {status}"
                if response.text:
                    detail += f" — {response.text[:90].replace(chr(10), ' ')}"
            return name, state, elapsed, detail
        except Exception as exc:
            elapsed = (time.perf_counter() - started) * 1000
            reason = str(exc).replace("\n", " ").strip() or type(exc).__name__
            return name, "OFFLINE", elapsed, reason[:120]

    await message.reply_text("🔍 Checking all exchange APIs...")

    timeout = httpx.Timeout(6.0, connect=4.0)
    async with httpx.AsyncClient(
        timeout=timeout,
        headers={"User-Agent": "PriceCheckerPython/0.1"},
        follow_redirects=True,
    ) as client:
        spot_results, futures_results = await asyncio.gather(
            asyncio.gather(*(check(client, name, url) for name, url in spot_checks)),
            asyncio.gather(*(check(client, name, url) for name, url in futures_checks)),
        )

    def render_section(title: str, results: list[tuple[str, str, float, str]]) -> tuple[list[str], int, int, int]:
        lines = [title, ""]
        online = offline = slow = 0
        for name, state, elapsed, detail in results:
            emoji = "🟢" if state == "ONLINE" else "🟡" if state == "SLOW" else "🔴"
            if state == "ONLINE":
                online += 1
            elif state == "SLOW":
                slow += 1
            else:
                offline += 1
            lines.append(f"{emoji} {name} — {state} ({elapsed:.0f}ms)")
            if state == "OFFLINE":
                lines.append(f"   └ {detail}")
        return lines, online, offline, slow

    spot_lines, spot_online, spot_offline, spot_slow = render_section(
        "📊 SPOT EXCHANGES", spot_results
    )
    futures_lines, futures_online, futures_offline, futures_slow = render_section(
        "📈 FUTURES EXCHANGES", futures_results
    )
    total_online = spot_online + futures_online
    total_offline = spot_offline + futures_offline
    total_slow = spot_slow + futures_slow
    timestamp = datetime.now(ZoneInfo("UTC")).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        "🔍 EXCHANGE CONNECTIVITY TEST",
        "",
        "━━━━━━━━━━━━━━━━━━━━",
        "",
        *spot_lines,
        "",
        "━━━━━━━━━━━━━━━━━━━━",
        "",
        *futures_lines,
        "",
        "━━━━━━━━━━━━━━━━━━━━",
        "",
        "📋 TEST SUMMARY",
        "",
        f"📊 Spot: {spot_online + spot_slow}/{len(spot_checks)} responding",
        f"📈 Futures: {futures_online + futures_slow}/{len(futures_checks)} responding",
        "",
        f"🟢 Online: {total_online}",
        f"🟡 Slow: {total_slow}",
        f"🔴 Offline: {total_offline}",
        "",
        f"⏰ Tested: {timestamp}",
        "⏱ Response times measured from the bot server.",
    ]

    # Telegram's message limit is 4096 characters; split only if needed.
    output = "\n".join(lines)
    for start in range(0, len(output), 3900):
        await message.reply_text(output[start : start + 3900])


def register_handlers(application: Application) -> None:
    application.add_handler(
        ChatMemberHandler(bot_membership_changed, ChatMemberHandler.MY_CHAT_MEMBER)
    )
    application.add_handler(ChatMemberHandler(new_member_welcome, ChatMemberHandler.CHAT_MEMBER))
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("myid", myid_command))
    application.add_handler(CommandHandler("status", status_command))
    application.add_handler(CommandHandler("test", test_command))
    application.add_handler(CommandHandler("coin", coin_command))
    application.add_handler(CommandHandler("alpha", alpha_command))
    application.add_handler(CommandHandler("prep", prep_command))
    application.add_handler(CommandHandler("alert", alert_command))
    application.add_handler(CommandHandler("alerts", alerts_command))
    application.add_handler(CommandHandler("delalerts", delalerts_command))
    application.add_handler(CommandHandler("delalert", delalert_command))
    application.add_handler(CommandHandler("announcement", announcement_command))
    application.add_handler(CommandHandler("airdrop", airdrop_command))
    application.add_handler(CommandHandler("TGE", tge_command))
    application.add_handler(CommandHandler("booster", booster_command))
    application.add_handler(CommandHandler("setwelcome", setwelcome_command))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, calculator_message))
