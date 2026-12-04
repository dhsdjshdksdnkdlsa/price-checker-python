import asyncio
import re
from datetime import UTC, datetime
from decimal import Decimal

from app.trackers.alpha_tge import TGE

TGE_ADDRESS = "0x46c84f9493acb866a8465b0eb16ae2da1e404922"

ALIASES = {
    "id": ("campaignId", "campaign_id", "projectId", "saleId", "id", "slug"),
    "token": ("tokenSymbol", "symbol", "assetSymbol", "token"),
    "contract": ("tokenAddress", "contractAddress", "tokenContract", "contract"),
    "offering": ("totalAllocation", "allocation", "offering", "totalTokens", "totalTokenAmount"),
    "price": ("tokenPrice", "pricePerToken", "price", "salePrice", "priceInBnb", "salePriceBnb"),
    "target": ("targetRaise", "targetRaised", "hardCap", "targetAmount", "targetRaiseBnb"),
    "raised": ("totalRaised", "raised", "totalSubscribed", "raisedAmount", "totalRaisedBnb"),
    "cap": ("userCap", "maxAllocation", "maxSubscription", "perUserCap", "maxPerWallet"),
    "points": ("requiredPoints", "alphaPoints", "pointsRequirement", "requiredAlphaPoints"),
    "cost": ("cost", "fee", "subscriptionCost", "costBnb"),
    "slots": ("totalSlots", "availableSlots", "slots", "quota", "totalQuota"),
    "participants": ("totalParticipants", "participants", "joinedUsers", "totalJoined"),
    "start": ("startTime", "startAt", "startTimestamp", "startDate"),
    "end": ("endTime", "endAt", "endTimestamp", "endDate"),
    "type": ("tgeType", "allocationType", "saleMode", "subscriptionType", "allocationMode", "type"),
}


def _walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child)


def _first(row, names):
    for name in names:
        value = row.get(name)
        if value not in (None, ""):
            return value
    for child in row.values():
        if isinstance(child, dict):
            value = _first(child, names)
            if value not in (None, ""):
                return value
    return None


def _contains_address(value):
    if isinstance(value, dict):
        return any(_contains_address(child) for child in value.values())
    if isinstance(value, list):
        return any(_contains_address(child) for child in value)
    return isinstance(value, str) and value.lower() == TGE_ADDRESS


def _decimal(value):
    if value in (None, ""):
        return None
    match = re.search(r"[0-9][0-9,]*(?:\.[0-9]+)?", str(value))
    if not match:
        return None
    try:
        return Decimal(match.group(0).replace(",", ""))
    except Exception:
        return None


def _integer(value):
    number = _decimal(value)
    return int(number) if number is not None else None


def _time(value):
    if value in (None, ""):
        return None
    try:
        if isinstance(value, (int, float)) or str(value).isdigit():
            stamp = float(value)
            if stamp > 10**12:
                stamp /= 1000
            return datetime.fromtimestamp(stamp, UTC).isoformat()
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC).isoformat()
    except (TypeError, ValueError, OSError):
        return None


def _status(value, start, end):
    # Verified schedule timestamps take precedence over potentially stale API status text.
    now = datetime.now(UTC)
    start_dt = datetime.fromisoformat(start) if start else None
    end_dt = datetime.fromisoformat(end) if end else None
    if end_dt and now >= end_dt:
        return "ended"
    if start_dt and now >= start_dt:
        return "active"
    if start_dt:
        return "upcoming"
    text = str(value or "").lower()
    if any(word in text for word in ("ended", "completed", "closed", "finished")):
        return "ended"
    if any(word in text for word in ("live", "active", "started", "ongoing")):
        return "active"
    return "upcoming"


class AlphaTgeCampaignParser:
    """Parses only PancakeSwap campaign records explicitly correlated to the watched TGE address."""

    def __init__(self, database, lifecycle, market_service):
        self.database = database
        self.lifecycle = lifecycle
        self.market_service = market_service
        self._bnb_usd = None
        self._bnb_checked_at = 0.0

    async def process_response(self, response_url, payload, notify=True):
        saved = 0
        seen = set()
        for row in _walk(payload):
            if not _contains_address(row):
                continue
            values = {key: _first(row, aliases) for key, aliases in ALIASES.items()}
            campaign_id = str(values["id"] or "")
            if not campaign_id or campaign_id in seen:
                continue
            seen.add(campaign_id)
            start, end = _time(values["start"]), _time(values["end"])
            token = str(values["token"] or "").strip()
            contract = str(values["contract"] or "").strip()
            offering = _decimal(values["offering"])
            price = _decimal(values["price"])
            target = _decimal(values["target"])
            raised = _decimal(values["raised"])
            cap = _decimal(values["cap"])
            points = _integer(values["points"])
            cost = _decimal(values["cost"])
            slots = _integer(values["slots"])
            participants = _integer(values["participants"])
            if not all((token, contract, start, end)):
                continue
            if not re.fullmatch(r"0x[a-fA-F0-9]{40}", contract):
                continue

            raw_type = str(values["type"] or "").upper().replace("_", " ")
            if "OVERSUBSCRIBED" in raw_type or (
                raised is not None and target is not None and raised > target
            ):
                campaign_type = "Oversubscribed"
            elif "FSFC" in raw_type or (slots is not None and slots > 0):
                campaign_type = "FSFC"
            else:
                continue

            loop_time = asyncio.get_running_loop().time()
            if self._bnb_usd is None or loop_time - self._bnb_checked_at >= 30:
                try:
                    snapshot = await self.market_service.spot("BNB")
                    self._bnb_usd = (
                        Decimal(str(snapshot.price))
                        if snapshot is not None and snapshot.price is not None
                        else None
                    )
                except Exception:
                    # Price enrichment is optional; never lose a verified campaign
                    # because a market-data provider is temporarily unavailable.
                    self._bnb_usd = None
                self._bnb_checked_at = loop_time
            tge = TGE(
                token=token,
                contract=contract,
                offering=offering,
                target_bnb=target,
                raised_bnb=raised,
                user_cap_bnb=cap,
                token_price_bnb=price,
                bnb_usd=self._bnb_usd,
                participants=participants,
                slots=slots,
                start_utc=start,
                end_utc=end,
                campaign_type=campaign_type,
                required_points=points,
                cost=cost,
            )
            status = _status(_first(row, ("status",)), start, end)
            if await self.lifecycle.ingest(campaign_id, tge, status, notify=notify):
                saved += 1
        return saved
