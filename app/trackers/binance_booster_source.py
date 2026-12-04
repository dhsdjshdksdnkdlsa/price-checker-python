import re
from datetime import UTC, datetime
from decimal import Decimal

from app.trackers.binance_alpha_airdrop_source import _start_time, _text
from app.trackers.booster import BoosterCampaign, RewardGroup


def _field(text: str, labels: tuple[str, ...], pattern: str) -> str | None:
    label_pattern = "|".join(re.escape(label) for label in labels)
    match = re.search(
        rf"(?:{label_pattern})\s*[:：\-]\s*({pattern})",
        text,
        flags=re.IGNORECASE,
    )
    return match.group(1).strip() if match else None


def _amount(value: str | None) -> Decimal | None:
    if not value:
        return None
    match = re.search(r"[0-9][0-9,]*(?:\.[0-9]+)?", value)
    if not match:
        return None
    try:
        return Decimal(match.group(0).replace(",", ""))
    except Exception:
        return None


def _int(value: str | None) -> int | None:
    amount = _amount(value)
    return int(amount) if amount is not None else None


def _reward_group(block: str, task_names: list[str]) -> RewardGroup:
    pool_text = _field(
        block, ("Reward Pool", "Pool"), r"[0-9][0-9,.]*\s*[A-Za-z]{2,10}"
    )
    reward_text = _field(
        block,
        ("Reward Per Winner", "Reward Per Slot", "Reward"),
        r"[0-9][0-9,.]*\s*[A-Za-z]{2,10}",
    )
    slots = _int(_field(block, ("Slots", "Total Quota", "Quota"), r"[0-9][0-9,]*"))
    winners = _int(_field(block, ("Winners", "Random Winners"), r"[0-9][0-9,]*"))
    random_winners = "random" in block.lower() or "lucky draw" in block.lower()
    denominator = winners if random_winners else slots
    pool = _amount(pool_text)
    if pool is None and reward_text and denominator:
        per_winner = _amount(reward_text)
        pool = per_winner * denominator if per_winner is not None else None
    currency_match = re.search(
        r"\b(USDC|USDT|BNB|BTC|ETH)\b", pool_text or reward_text or "", re.I
    )
    currency = currency_match.group(1).upper() if currency_match else "USDC"
    tier_label = _field(block, ("Tier", "Level"), r"[^\n|]{1,40}")
    eligibility = _field(block, ("Eligibility", "Eligible"), r"[^\n|]{1,100}")
    return RewardGroup(
        task_names=task_names,
        reward_pool=pool,
        slots=slots,
        reward_currency=currency,
        winner_count=winners,
        random_winners=random_winners,
        tier_label=tier_label,
        eligibility=eligibility,
    )


def parse_booster_article(
    title: str, html: str, url: str, usdc_usd: Decimal | None = None
) -> BoosterCampaign | None:
    if "booster" not in title.lower():
        return None
    text = _text(html)
    lines = text.splitlines()
    tasks = [
        line.strip()
        for line in lines
        if re.match(
            r"(?:(?:Mandatory|Optional)\s+)?Task\s*\d+\s*[:：\-]",
            line,
            flags=re.IGNORECASE,
        )
    ]
    name = _field(text, ("Name", "Campaign Name"), r"[^\n|]{2,100}") or title
    reward_pool = _field(
        text,
        ("Total Reward Pool", "Reward Pool"),
        r"[0-9][0-9,.]*\s*[A-Za-z]{2,10}",
    )
    alpha_points = _field(text, ("Alpha Points", "Required Alpha Points"), r"[0-9][0-9,.]*")
    cost = _field(text, ("Deduct", "Cost", "Fee"), r"[^\n|]{1,50}")
    start_raw = _field(text, ("Starts", "Start Time", "Campaign Start"), r"[^\n|]{8,60}")
    end_raw = _field(text, ("Ends", "End Time", "Campaign End"), r"[^\n|]{8,60}")
    starts, ends = _start_time(start_raw), _start_time(end_raw)

    group_headers = [
        index
        for index, line in enumerate(lines)
        if any(
            label in line.lower()
            for label in ("reward details", "reward breakdown", "booster reward", "lucky draw")
        )
    ]
    groups: list[RewardGroup] = []
    if group_headers:
        for position, start_index in enumerate(group_headers):
            end_index = (
                group_headers[position + 1] if position + 1 < len(group_headers) else len(lines)
            )
            block = "\n".join(lines[start_index:end_index])
            heading = lines[start_index]
            task_label = re.search(r"\(([^)]*)\)", heading)
            task_names = [task_label.group(1)] if task_label else []
            groups.append(_reward_group(block, task_names))
    else:
        group = _reward_group(text, ["All campaign tasks"] if tasks else [])
        if group.reward_pool is not None or group.slots is not None:
            groups.append(group)

    if not groups:
        return None
    return BoosterCampaign(
        name=name,
        reward_pool=reward_pool,
        alpha_points=alpha_points,
        cost=cost,
        tasks=tasks,
        reward_groups=groups,
        starts_utc=starts,
        ends_utc=ends,
        url=url,
        usdc_usd=usdc_usd,
    )


def booster_status(campaign: BoosterCampaign) -> str:
    if not campaign.starts_utc or not campaign.ends_utc:
        return "pending"
    try:
        start = datetime.fromisoformat(campaign.starts_utc)
        end = datetime.fromisoformat(campaign.ends_utc)
    except ValueError:
        return "pending"
    now = datetime.now(UTC)
    if now >= end:
        return "ended"
    if now >= start:
        return "active"
    return "upcoming"
