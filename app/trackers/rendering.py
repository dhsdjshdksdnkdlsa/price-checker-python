import html
from datetime import datetime
from decimal import Decimal

from app.services.formatting import utc_time
from app.trackers.alpha_tge import TGE
from app.trackers.booster import BoosterCampaign
from app.trackers.calculations import countdown, remaining_quota


def _fmt(value: Decimal | int | float | None, places: int = 8) -> str:
    if value is None:
        return "N/A"
    text = f"{value:,.{places}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def _token_total(value: Decimal | None) -> str:
    if value is None:
        return "N/A"
    for threshold, suffix in (
        (Decimal("1000000000"), "B"),
        (Decimal("1000000"), "M"),
        (Decimal("1000"), "K"),
    ):
        if abs(value) >= threshold:
            return f"{_fmt(value / threshold, 2)}{suffix}"
    return _fmt(value, 0)


def _usd(bnb_amount: Decimal | None, bnb_usd: Decimal | None) -> str:
    if bnb_amount is None or bnb_usd is None:
        return "N/A"
    return f"${_fmt(bnb_amount * bnb_usd, 2)}"


def _duration(start: str | None, end: str | None) -> str:
    if not start or not end:
        return "N/A"
    try:
        start_dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
        end_dt = datetime.fromisoformat(end.replace("Z", "+00:00"))
        seconds = max(0, int((end_dt - start_dt).total_seconds()))
    except ValueError:
        return "N/A"
    hours, remainder = divmod(seconds, 3600)
    minutes = remainder // 60
    return f"{hours}h {minutes}m"


def _oversubscribed(tge: TGE) -> bool:
    return tge.oversub_multiple is not None and tge.oversub_multiple > 1


def render_tge_detected(tge: TGE) -> str:
    over = _oversubscribed(tge)
    lines = [
        "🪂 TGE DETECTED",
        "",
        "━━━━━━━━━━━━━━━━━━━━",
        "",
        "📋 TGE INFORMATION",
        "",
        f"🪙 Token: {tge.token}",
        f"📄 Contract: {tge.contract}",
        f"🎁 Offering: {_fmt(tge.offering)} {tge.token}",
        (
            f"💲 Token Price: {_fmt(tge.token_price_bnb)} BNB ≈ "
            f"{_usd(tge.token_price_bnb, tge.bnb_usd)}"
        ),
        f"🎯 Target Raise: {_fmt(tge.target_bnb, 4)} BNB ≈ {_usd(tge.target_bnb, tge.bnb_usd)}",
        f"👤 User Cap: {_fmt(tge.user_cap_bnb, 4)} BNB",
        "",
        "━━━━━━━━━━━━━━━━━━━━",
        "",
        f"🎯 Required Alpha Points: {_fmt(tge.required_points, 0)}",
        f"cost : {_fmt(tge.cost) if tge.cost is not None else ''}",
        f"⚡️ TGE Type: {'Oversubscribed' if over else (tge.campaign_type or 'N/A')}",
    ]
    if over:
        lines.append(f"Oversub: {_fmt(tge.oversub_multiple, 2)}x")
    else:
        lines.append(f"🎟 Available Slots: {_fmt(tge.slots, 0)}")
    lines += [
        "",
        "━━━━━━━━━━━━━━━━━━━━",
        "",
        f"⏳ Duration: {_duration(tge.start_utc, tge.end_utc)}",
        f"⌛️ Time Left: {countdown(tge.end_utc)}",
        "",
        f"🟢 Start: {utc_time(tge.start_utc)}",
        f"🔴 End: {utc_time(tge.end_utc)}",
        "",
        f"🔎 View on BSCscan: https://bscscan.com/address/{tge.contract}",
    ]
    return "\n".join(lines)


def render_tge_started(tge: TGE) -> str:
    over = _oversubscribed(tge)
    kind = "Oversubscribed" if over else "FSFC"
    estimated_usd = (
        f"${_fmt(tge.token_price_bnb * tge.bnb_usd, 4)}"
        if tge.token_price_bnb is not None and tge.bnb_usd is not None
        else "N/A"
    )
    lines = [
        "🚀 Binance Alpha TGE Started",
        "",
        "━━━━━━━━━━━━━━━━━━━━",
        "",
        "📋 TGE DETAILS",
        "",
        f"🪙 Token: {tge.token}",
        f"💎 Total Tokens: {_token_total(tge.offering)}",
        "",
        "━━━━━━━━━━━━━━━━━━━━",
        "",
        "💰 Other DETAILS",
        "",
        f"🎯 Target Raise: {_fmt(tge.target_bnb, 4)} BNB",
        f"👤 User Cap: {_fmt(tge.user_cap_bnb, 4)} BNB",
        f"💰 Est. Price: {_fmt(tge.token_price_bnb)} BNB (~{estimated_usd})",
        f"⚡️ Type: {kind}",
        f"🎯 Required Points: {_fmt(tge.required_points, 0)}",
    ]
    if not over:
        lines.append(f"🎟️ Slots: {_fmt(tge.slots, 0)}")
    else:
        lines.append(f"Oversub: {_fmt(tge.oversub_multiple, 2)}x")
    lines += [
        f"👥 Total Participants: {_fmt(tge.participants, 0)}",
        "",
        f"🟢 Start: {utc_time(tge.start_utc)}",
        f"🔴 End: {utc_time(tge.end_utc)}",
    ]
    return "\n".join(lines)


def render_tge_live(tge: TGE) -> str:
    oversub = tge.oversub_multiple
    is_over = _oversubscribed(tge)
    lines = ["🚀 Binance TGE Live Details", ""]
    if not is_over and tge.target_bnb and tge.raised_bnb is not None:
        progress = max(0, min(100, float(tge.raised_bnb / tge.target_bnb * 100)))
        filled = round(progress / 10)
        lines += [f"⏳ Status: [{'▰' * filled}{'▱' * (10 - filled)}] {progress:.1f}%", ""]
    lines += [
        "📈 Live Status:",
        "",
        f"🎯 Target: {_fmt(tge.target_bnb, 4)} BNB",
        f"💰 Raised: {_fmt(tge.raised_bnb, 4)} BNB",
        f"👥 Joined: {tge.participants if tge.participants is not None else 'N/A'} Users",
    ]
    if is_over:
        lines.append(f"⚡️ Oversubscribed: {_fmt(oversub, 2)}x")
    lines += ["", "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬", ""]
    if tge.user_cap_bnb is not None:
        for label, amount in (("At Maximum Cap", tge.user_cap_bnb), ("At 1 BNB", Decimal("1"))):
            allocation, cost, returned = tge.financials(amount)
            lines += [
                f"🔹 {label} ({_fmt(amount, 4)} BNB)",
                "",
                f"🎁 Allocation: {_fmt(allocation, 4)} {tge.token}",
                f"💸 Cost: {_fmt(cost, 6)} BNB",
                f"🔄 Refund: {_fmt(returned, 6)} BNB",
                "",
            ]
    lines.append(f"⏳ Time Left: {countdown(tge.end_utc)}")
    return "\n".join(lines)


def render_tge_ended(tge: TGE) -> str:
    oversub = tge.oversub_multiple
    lines = [
        "🏁 BINANCE ALPHA TGE ENDED",
        "",
        f"🪙 Token: {tge.token}",
        "",
        f"🎯 Target: {_fmt(tge.target_bnb, 4)} BNB",
        f"💰 Raised: {_fmt(tge.raised_bnb, 4)} BNB",
        f"⚡️ Oversub: {_fmt(oversub, 2) if oversub is not None and oversub > 1 else '0'}x",
        f"👥 Final Participants: {_fmt(tge.participants, 0)}",
        "",
        "━━━━━━━━━━━━━━━━━━━━",
        "💎 ALLOCATION CALCULATIONS",
        "",
    ]
    if tge.user_cap_bnb is not None:
        for label, amount in (("At Maximum Cap", tge.user_cap_bnb), ("At 1 BNB", Decimal("1"))):
            allocation, cost, returned = tge.financials(amount)
            lines += [
                f"🔹 {label} ({_fmt(amount, 4)} BNB)",
                "",
                f"🎁 Allocation: {_fmt(allocation, 4)} {tge.token}",
                f"💸 Cost: {_fmt(cost, 6)} BNB",
                f"🔄 Refund: {_fmt(returned, 6)} BNB",
                "",
            ]
    bnb_price_usd = _usd(Decimal("1"), tge.bnb_usd)
    lines += [
        f"💹 BNB Price: {bnb_price_usd}",
        "",
        "━━━━━━━━━━━━━━━━━━━━",
        "",
        f"🏁 End Time: {utc_time(tge.end_utc)}",
    ]
    return "\n".join(lines)


def render_booster_campaign(campaign: BoosterCampaign) -> str:
    if not campaign.live_verified:
        raise ValueError("Only verified live Booster campaigns may be rendered")
    lines = [
        "🟢 Active 𝗕𝗢𝗢𝗦𝗧𝗘𝗥",
        "",
        "━━━━━━━━━━━━━━━━━━━",
        "",
        f"📛 Name: {html.escape(campaign.name)}",
        f"💰 𝗥𝗲𝘄𝗮𝗿𝗱 𝗣𝗼𝗼𝗹: {html.escape(campaign.reward_pool or 'N/A')}",
        f"🎯 𝗔𝗹𝗽𝗵𝗮 𝗣𝗼𝗶𝗻𝘁𝘀: {html.escape(campaign.alpha_points or 'N/A')}",
        f"💵 Cost: {html.escape(campaign.cost or 'N/A')}",
        "",
        "📋 𝗧𝗔𝗦𝗞𝗦:",
        "",
    ]
    lines.extend(html.escape(task) for task in campaign.tasks)
    for group in campaign.reward_groups:
        winner_count = group.winner_count if group.random_winners else group.slots
        per_winner = group.reward_per_slot
        total_allocated = (
            per_winner * winner_count
            if per_winner is not None and winner_count is not None
            else None
        )
        reward_label = "Estimated Reward" if group.random_winners else "Reward"
        reward_line = (
            f"🎁 {reward_label}: {_fmt(per_winner, 6)} {html.escape(group.reward_currency)}"
        )
        if per_winner is not None and group.reward_currency.upper() == "USDC":
            usd_value = (
                f"${_fmt(per_winner * campaign.usdc_usd, 2)}"
                if campaign.usdc_usd is not None
                else "N/A"
            )
            reward_line += f" (~{usd_value})"
        group_title = (
            f"💎 𝗥𝗲𝘄𝗮𝗿𝗱 𝗱𝗲𝘁𝗮𝗶𝗹𝘀 ({', '.join(html.escape(name) for name in group.task_names)})"
        )
        if group.tier_label:
            group_title += f" — {html.escape(group.tier_label)}"
        lines += [
            "",
            group_title,
            "",
            f"🎟 Slots: {group.slots if group.slots is not None else 'N/A'}",
            reward_line
            if per_winner is not None
            else f"🎁 Reward: N/A {html.escape(group.reward_currency)}",
            (
                f"🧮 Total allocated: {_fmt(total_allocated, 6)} "
                f"{html.escape(group.reward_currency)}"
                if total_allocated is not None
                else "🧮 Total allocated: N/A"
            ),
            f"🎲 Random-winner estimate: {'Yes' if group.random_winners else 'No'}",
        ]
        if group.slots is not None and group.winner_count is not None:
            remaining = remaining_quota(group.slots, group.winner_count)
            lines.append(f"📦 Remaining quota: {remaining}")
        if group.eligibility:
            lines.append(f"📌 Eligibility: {html.escape(group.eligibility)}")
        formula = (
            "Reward pool for this task ÷ random winners = estimated reward per winner"
            if group.random_winners
            else "Reward pool for this task ÷ slots = reward per slot"
        )
        lines += ["", "🧮 Calculation:", formula]
    lines += [
        "",
        f"⏳ End Time: {html.escape(utc_time(campaign.ends_utc, detailed=True))}",
        f"⌛️ Time Left: {countdown(campaign.ends_utc)}",
        "",
        (
            f'🚀 <a href="{html.escape(campaign.url, quote=True)}">Open Booster</a>'
            if campaign.url and campaign.url.startswith(("https://", "http://"))
            else "🚀 Open Booster: N/A"
        ),
    ]
    return "\n".join(lines)


def render_booster_campaign_notification(campaign: BoosterCampaign) -> str:
    if not campaign.live_verified:
        raise ValueError("Only verified live Booster campaigns may be announced")

    lines = [
        "🌟 NEW BOOSTER CAMPAIGN",
        "",
        "━━━━━━━━━━━━━━━━━━━",
        "",
        f"📛 Name: {html.escape(campaign.name)}",
        f"💰 Reward Pool: {html.escape(campaign.reward_pool or 'N/A')}",
        f"🎯 Alpha Points: {html.escape(campaign.alpha_points or 'N/A')}",
        f"💵 Deduct: {html.escape(campaign.cost or 'N/A')}",
        "",
        "📋 TASKS:",
        "",
    ]
    lines.extend(html.escape(task) for task in campaign.tasks)

    for group in campaign.reward_groups:
        task_label = ", ".join(html.escape(name) for name in group.task_names)
        if group.random_winners:
            heading = "🎲 LUCKY DRAW"
            count_line = (
                f"👥 Winners: {group.winner_count} random users"
                if group.winner_count is not None
                else "👥 Winners: TBA"
            )
            formula = "Allocation ÷ winners = reward per winner"
        else:
            heading = "🏆 BOOSTER REWARD"
            count_line = (
                f"🎟️ Total Quota: {group.slots}" if group.slots is not None else "🎟️ Total Quota: TBA"
            )
            formula = "Allocation ÷ quota = reward per slot"

        if group.tier_label:
            heading += f" — {html.escape(group.tier_label)}"
        if task_label:
            heading += f" ({task_label})"

        per_winner = group.reward_per_slot
        reward_label = "Estimated Reward" if group.random_winners else "Reward"
        reward_text = (
            f"🎁 {reward_label}: {_fmt(per_winner, 6)} {html.escape(group.reward_currency)}"
            if per_winner is not None
            else f"🎁 {reward_label}: TBA {html.escape(group.reward_currency)}"
        )
        if (
            per_winner is not None
            and group.reward_currency.upper() == "USDC"
            and campaign.usdc_usd is not None
        ):
            reward_text += " (~$" + f"{_fmt(per_winner * campaign.usdc_usd, 2)})"

        denominator = group.winner_count if group.random_winners else group.slots
        total_allocated = (
            per_winner * denominator if per_winner is not None and denominator is not None else None
        )
        lines += ["", heading, "", count_line, reward_text]
        if total_allocated is not None:
            allocation_label = (
                "Estimated Total Allocation" if group.random_winners else "Total Allocation"
            )
            allocation_line = (
                f"🧮 {allocation_label}: {_fmt(total_allocated, 6)} "
                f"{html.escape(group.reward_currency)}"
            )
            if group.reward_currency.upper() == "USDC" and campaign.usdc_usd is not None:
                allocation_line += " (~$" + _fmt(total_allocated * campaign.usdc_usd, 2) + ")"
            lines.append(allocation_line)
        if group.slots is not None and denominator is not None:
            remaining = remaining_quota(group.slots, denominator)
            lines.append(f"📦 Remaining Quota: {remaining}")
        if group.eligibility:
            lines.append(f"📌 Eligibility: {html.escape(group.eligibility)}")
        lines += ["", "🧮 Calculation:", formula]

    lines += [
        "",
        f"⌛️ Time Left: {countdown(campaign.ends_utc)}",
        f"⏰ Starts: {html.escape(utc_time(campaign.starts_utc, detailed=True))}",
        f"⏳ Ends: {html.escape(utc_time(campaign.ends_utc, detailed=True))}",
        "",
        (
            f'🚀 <a href="{html.escape(campaign.url, quote=True)}">Open Booster</a>'
            if campaign.url and campaign.url.startswith(("https://", "http://"))
            else "🚀 Open Booster: N/A"
        ),
    ]
    return "\n".join(lines)
