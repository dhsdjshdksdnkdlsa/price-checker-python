import json
from datetime import datetime, timezone

from app.trackers.binance_wallet import WalletCampaign, ALLOWED_CAMPAIGN_TYPES

ALIASES = {
    "campaign_id": ("campaignId", "campaign_id", "projectId", "id", "slug"),
    "name": ("campaignName", "projectName", "name", "title"),
    "campaign_type": ("campaignType", "saleType", "type", "category"),
    "token": ("tokenSymbol", "symbol", "assetSymbol", "token"),
    "contract": ("tokenAddress", "contractAddress", "tokenContract", "address"),
    "allocation": ("totalAllocation", "allocation", "offering", "totalTokens"),
    "price": ("tokenPrice", "pricePerToken", "price", "salePrice"),
    "target_raise": ("targetRaise", "targetRaised", "hardCap", "targetAmount"),
    "user_cap": ("userCap", "maxAllocation", "maxSubscription", "perUserCap"),
    "points": ("requiredPoints", "alphaPoints", "pointsRequirement"),
    "start": ("startTime", "startAt", "startTimestamp", "startDate"),
    "end": ("endTime", "endAt", "endTimestamp", "endDate"),
    "url": ("campaignUrl", "detailUrl", "url", "link"),
}


def _walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child)


def _first(row: dict, names: tuple[str, ...]):
    for name in names:
        value = row.get(name)
        if value not in (None, ""):
            return value
    return None


def _time(value) -> str | None:
    if value in (None, ""):
        return None
    try:
        if isinstance(value, (int, float)) or str(value).isdigit():
            stamp = float(value)
            if stamp > 10**12:
                stamp /= 1000
            return datetime.fromtimestamp(stamp, timezone.utc).isoformat()
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError, OSError):
        return None


def _status(value: object, start: str | None, end: str | None) -> str:
    text = str(value or "").lower()
    if any(word in text for word in ("ended", "completed", "closed", "finished")):
        return "ended"
    if any(word in text for word in ("live", "active", "started", "ongoing")):
        return "active"
    now = datetime.now(timezone.utc)
    start_dt = datetime.fromisoformat(start) if start else None
    end_dt = datetime.fromisoformat(end) if end else None
    if end_dt and now >= end_dt:
        return "ended"
    if start_dt and now >= start_dt:
        return "active"
    return "upcoming"


class BinanceWalletCampaignParser:
    def __init__(self, database) -> None:
        self.database = database

    async def process_response(self, response_url: str, page_url: str,
                               payload: object) -> int:
        saved = 0
        for row in _walk(payload):
            raw = json.dumps(row, ensure_ascii=False, default=str).lower()
            page_path = page_url.lower()
            associated = (
                "pre-access" in page_path or "preaccess" in page_path
                or "binance wallet" in raw or "alpha points" in raw
                or "trencher badge" in raw
            )
            if not associated:
                continue

            values = {key: _first(row, aliases) for key, aliases in ALIASES.items()}
            campaign_type_raw = str(values["campaign_type"] or "").upper().replace("_", "-")
            if "PREACCESS" in campaign_type_raw or "PRE-ACCESS" in campaign_type_raw:
                campaign_type_raw = "PRE-ACCESS"
            elif "PRIMESALE" in campaign_type_raw:
                campaign_type_raw = "PRIME SALE"
            elif "PRETGE" in campaign_type_raw:
                campaign_type_raw = "PRE-TGE"
            if not campaign_type_raw and (
                "pre-access" in page_path or "preaccess" in page_path
            ):
                campaign_type_raw = "PRE-ACCESS"
            campaign_type = next(
                (allowed for allowed in ALLOWED_CAMPAIGN_TYPES
                 if allowed == campaign_type_raw or allowed in campaign_type_raw),
                None,
            )
            if campaign_type is None:
                continue

            campaign_id = str(values["campaign_id"] or "")
            if not campaign_id:
                continue
            start, end = _time(values["start"]), _time(values["end"])
            campaign = WalletCampaign(
                name=str(values["name"] or "N/A"),
                campaign_type=campaign_type,
                token=str(values["token"]) if values["token"] is not None else None,
                contract=str(values["contract"]) if values["contract"] is not None else None,
                allocation=str(values["allocation"]) if values["allocation"] is not None else None,
                price=str(values["price"]) if values["price"] is not None else None,
                target_raise=str(values["target_raise"]) if values["target_raise"] is not None else None,
                user_cap=str(values["user_cap"]) if values["user_cap"] is not None else None,
                points=str(values["points"]) if values["points"] is not None else None,
                start_utc=start, end_utc=end,
                url=str(values["url"] or page_url),
            )
            required = (
                campaign.token, campaign.contract, campaign.allocation, campaign.price,
                campaign.target_raise, campaign.user_cap, campaign.points,
                campaign.start_utc, campaign.end_utc,
            )
            verified = campaign.is_supported() and all(
                value not in (None, "") for value in required
            )
            status = _status(row.get("status"), start, end)
            data = {
                "name": campaign.name, "campaign_type": campaign.campaign_type,
                "token": campaign.token, "contract": campaign.contract,
                "allocation": campaign.allocation, "price": campaign.price,
                "target_raise": campaign.target_raise, "user_cap": campaign.user_cap,
                "points": campaign.points, "start_utc": campaign.start_utc,
                "end_utc": campaign.end_utc, "url": campaign.url,
                "source_url": response_url,
            }
            await self.database.save_campaign(
                "binance_wallet", campaign_id, status if verified else "pending",
                verified, data,
            )
            saved += 1
        return saved
