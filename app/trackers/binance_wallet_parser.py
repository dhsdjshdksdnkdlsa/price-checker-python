import json
import re
from datetime import UTC, datetime
from decimal import Decimal
from urllib.parse import urlparse

from app.trackers.alpha_tge import TGE
from app.trackers.binance_wallet import ALLOWED_CAMPAIGN_TYPES, WalletCampaign

ALIASES = {
    "campaign_id": ("campaignId", "campaign_id", "projectId", "id", "slug"),
    "name": ("campaignName", "projectName", "name", "title"),
    "campaign_type": ("campaignType", "saleType", "type", "category"),
    "tge_mode": (
        "tgeType",
        "allocationType",
        "saleMode",
        "subscriptionType",
        "allocationMode",
        "type",
        "saleType",
    ),
    "token": ("tokenSymbol", "symbol", "assetSymbol", "token"),
    "contract": ("tokenAddress", "contractAddress", "tokenContract", "address"),
    "allocation": (
        "totalAllocation",
        "allocation",
        "offering",
        "totalTokens",
        "totalTokenAmount",
        "offeringAmount",
    ),
    "price": (
        "tokenPrice",
        "pricePerToken",
        "price",
        "salePrice",
        "priceInBnb",
        "salePriceBnb",
        "priceBnb",
    ),
    "target_raise": (
        "targetRaise",
        "targetRaised",
        "hardCap",
        "targetAmount",
        "targetRaiseBnb",
        "targetRaiseAmount",
    ),
    "raised": (
        "totalRaised",
        "raised",
        "totalSubscribed",
        "raisedAmount",
        "totalRaisedBnb",
        "raisedAmountBnb",
    ),
    "user_cap": (
        "userCap",
        "maxAllocation",
        "maxSubscription",
        "perUserCap",
        "maxPerUser",
        "maxUserContribution",
        "maxPerWallet",
    ),
    "points": (
        "requiredPoints",
        "alphaPoints",
        "pointsRequirement",
        "requiredAlphaPoints",
        "alphaPointsRequired",
    ),
    "cost": ("cost", "fee", "subscriptionCost", "costBnb"),
    "slots": (
        "totalSlots",
        "availableSlots",
        "slots",
        "quota",
        "totalSlot",
        "totalQuota",
        "availableQuota",
    ),
    "participants": (
        "totalParticipants",
        "participants",
        "joinedUsers",
        "totalJoined",
        "participantCount",
    ),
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
            return datetime.fromtimestamp(stamp, UTC).isoformat()
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC).isoformat()
    except (ValueError, TypeError, OSError):
        return None


def _status(value: object, start: str | None, end: str | None) -> str:
    text = str(value or "").lower()
    if any(word in text for word in ("ended", "completed", "closed", "finished")):
        return "ended"
    if any(word in text for word in ("live", "active", "started", "ongoing")):
        return "active"
    now = datetime.now(UTC)
    start_dt = datetime.fromisoformat(start) if start else None
    end_dt = datetime.fromisoformat(end) if end else None
    if end_dt and now >= end_dt:
        return "ended"
    if start_dt and now >= start_dt:
        return "active"
    return "upcoming"


def _decimal(value) -> Decimal | None:
    if value in (None, ""):
        return None
    match = re.search(r"[0-9][0-9,]*(?:\.[0-9]+)?", str(value))
    if not match:
        return None
    try:
        return Decimal(match.group(0).replace(",", ""))
    except Exception:
        return None


def _integer(value) -> int | None:
    number = _decimal(value)
    return int(number) if number is not None else None


def _verified_wallet_campaign(campaign: WalletCampaign, tge_mode: str) -> bool:
    if not campaign.is_supported() or campaign.name.strip().upper() in {"", "N/A", "TBA"}:
        return False
    if not campaign.token or campaign.token.strip().upper() in {"N/A", "TBA"}:
        return False
    if not campaign.contract or not re.fullmatch(r"0x[a-fA-F0-9]{40}", campaign.contract):
        return False
    if not campaign.url or not campaign.url.startswith(("https://", "http://")):
        return False
    numeric = (
        _decimal(campaign.allocation),
        _decimal(campaign.price),
        _decimal(campaign.target_raise),
        _decimal(campaign.user_cap),
        _decimal(campaign.points),
        _decimal(campaign.cost),
    )
    if any(value is None for value in numeric):
        return False
    allocation, price, target, cap, points, cost = numeric
    if min(allocation, price, target, cap) <= 0 or points < 0 or cost < 0:
        return False
    if tge_mode != "OVERSUBSCRIBED" and (campaign.slots is None or campaign.slots <= 0):
        return False
    start = _time(campaign.start_utc)
    end = _time(campaign.end_utc)
    if start is None or end is None or end <= start:
        return False
    if tge_mode == "OVERSUBSCRIBED":
        raised = _decimal(campaign.raised)
        if raised is None or raised <= target:
            return False
    return True


class BinanceWalletCampaignParser:
    def __init__(self, database, tge_lifecycle=None, market_service=None) -> None:
        self.database = database
        self.tge_lifecycle = tge_lifecycle
        self.market_service = market_service
        self._bnb_price: Decimal | None = None
        self._bnb_price_checked_at = 0.0

    async def process_response(
        self, response_url: str, page_url: str, payload: object, notify: bool = True
    ) -> int:
        saved = 0
        processed_ids: set[str] = set()
        for row in _walk(payload):
            raw = json.dumps(row, ensure_ascii=False, default=str).lower()
            page_path = page_url.lower()
            page_host = urlparse(page_url).netloc.lower()
            is_preaccess_portal = page_host == "pi.pancakeswap.finance"
            # The Pre-Access portal can host unrelated sales. Accept a record only
            # when its payload or route explicitly identifies Binance Wallet.
            associated = (
                "binance wallet" in raw
                or "binancewallet" in raw
                or "binance_wallet" in raw
                or "trencher badge" in raw
                or "/binance-wallet" in page_path
                or "/binancewallet" in page_path
            )
            if not associated:
                continue

            values = {key: _first(row, aliases) for key, aliases in ALIASES.items()}
            campaign_type_raw = str(values["campaign_type"] or "").upper().replace("_", "-")
            if is_preaccess_portal and campaign_type_raw in {"FSFC", "OVERSUBSCRIBED"}:
                campaign_type_raw = "PRE-ACCESS"
            if "PREACCESS" in campaign_type_raw or "PRE-ACCESS" in campaign_type_raw:
                campaign_type_raw = "PRE-ACCESS"
            elif "PRIMESALE" in campaign_type_raw:
                campaign_type_raw = "PRIME SALE"
            elif "PRETGE" in campaign_type_raw:
                campaign_type_raw = "PRE-TGE"
            if not campaign_type_raw and (
                is_preaccess_portal or "pre-access" in page_path or "preaccess" in page_path
            ):
                campaign_type_raw = "PRE-ACCESS"
            campaign_type = next(
                (
                    allowed
                    for allowed in ALLOWED_CAMPAIGN_TYPES
                    if allowed == campaign_type_raw or allowed in campaign_type_raw
                ),
                None,
            )
            if campaign_type is None:
                continue

            campaign_id = str(values["campaign_id"] or "")
            if not campaign_id or campaign_id in processed_ids:
                continue
            processed_ids.add(campaign_id)
            start, end = _time(values["start"]), _time(values["end"])
            campaign = WalletCampaign(
                name=str(values["name"] or "N/A"),
                campaign_type=campaign_type,
                token=str(values["token"]) if values["token"] is not None else None,
                contract=str(values["contract"]) if values["contract"] is not None else None,
                allocation=str(values["allocation"]) if values["allocation"] is not None else None,
                price=str(values["price"]) if values["price"] is not None else None,
                target_raise=str(values["target_raise"])
                if values["target_raise"] is not None
                else None,
                user_cap=str(values["user_cap"]) if values["user_cap"] is not None else None,
                points=str(values["points"]) if values["points"] is not None else None,
                cost=str(values["cost"]) if values["cost"] is not None else None,
                slots=_integer(values["slots"]),
                participants=_integer(values["participants"]),
                raised=str(values["raised"]) if values["raised"] is not None else None,
                start_utc=start,
                end_utc=end,
                url=str(values["url"] or page_url),
            )
            tge_mode = str(values["tge_mode"] or "").upper().replace("_", " ")
            if "OVERSUBSCRIBED" in tge_mode:
                tge_mode = "OVERSUBSCRIBED"
            elif "FSFC" in tge_mode:
                tge_mode = "FSFC"
            verified = _verified_wallet_campaign(campaign, tge_mode)
            status = _status(row.get("status"), start, end)
            data = {
                "name": campaign.name,
                "campaign_type": campaign.campaign_type,
                "token": campaign.token,
                "contract": campaign.contract,
                "allocation": campaign.allocation,
                "price": campaign.price,
                "target_raise": campaign.target_raise,
                "user_cap": campaign.user_cap,
                "points": campaign.points,
                "cost": campaign.cost,
                "slots": campaign.slots,
                "participants": campaign.participants,
                "raised": campaign.raised,
                "start_utc": campaign.start_utc,
                "end_utc": campaign.end_utc,
                "url": campaign.url,
                "source_url": response_url,
            }
            await self.database.save_campaign(
                "binance_wallet",
                campaign_id,
                status if verified else "pending",
                verified,
                data,
            )
            saved += 1

            if (
                campaign_type in {"PRE-ACCESS", "PRE-TGE", "TGE"}
                and self.tge_lifecycle is not None
                and self.market_service is not None
            ):
                if tge_mode not in {"FSFC", "OVERSUBSCRIBED"}:
                    continue
                import asyncio

                now = asyncio.get_running_loop().time()
                if self._bnb_price is None or now - self._bnb_price_checked_at >= 30:
                    bnb_snapshot = await self.market_service.spot("BNB")
                    self._bnb_price = _decimal(bnb_snapshot.price) if bnb_snapshot else None
                    self._bnb_price_checked_at = now
                tge = TGE(
                    token=campaign.token or campaign.name,
                    contract=campaign.contract or "",
                    offering=_decimal(campaign.allocation),
                    target_bnb=_decimal(campaign.target_raise),
                    raised_bnb=_decimal(values["raised"]),
                    user_cap_bnb=_decimal(campaign.user_cap),
                    token_price_bnb=_decimal(campaign.price),
                    bnb_usd=self._bnb_price,
                    participants=_integer(values["participants"]),
                    slots=_integer(values["slots"]),
                    start_utc=campaign.start_utc,
                    end_utc=campaign.end_utc,
                    campaign_type="Oversubscribed" if tge_mode == "OVERSUBSCRIBED" else "FSFC",
                    required_points=_integer(campaign.points),
                    cost=_decimal(values["cost"]),
                )
                await self.tge_lifecycle.ingest(campaign_id, tge, status, notify=notify)
        return saved
