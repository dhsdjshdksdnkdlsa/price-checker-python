import re
from datetime import UTC, datetime
from html.parser import HTMLParser

from app.trackers.alpha_airdrop import AlphaAirdrop


class _VisibleText(HTMLParser):
    BLOCK_TAGS = {"p", "div", "li", "br", "h1", "h2", "h3", "h4", "tr"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._hidden = 0

    def handle_starttag(self, tag, attrs) -> None:
        if tag.lower() in {"script", "style", "noscript"}:
            self._hidden += 1
        elif not self._hidden and tag.lower() in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag) -> None:
        if tag.lower() in {"script", "style", "noscript"} and self._hidden:
            self._hidden -= 1
        elif not self._hidden and tag.lower() in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data) -> None:
        if not self._hidden:
            self.parts.append(data)


def _text(html: str) -> str:
    parser = _VisibleText()
    parser.feed(html)
    lines = []
    for line in "".join(parser.parts).splitlines():
        cleaned = re.sub(r"[ \t]+", " ", line).strip()
        if cleaned:
            lines.append(cleaned)
    return "\n".join(lines)


def _field(text: str, labels: tuple[str, ...], pattern: str) -> str | None:
    label_pattern = "|".join(re.escape(label) for label in labels)
    match = re.search(
        rf"(?:{label_pattern})\s*[:：\-]\s*({pattern})",
        text,
        flags=re.IGNORECASE,
    )
    return match.group(1).strip() if match else None


def _start_time(value: str | None) -> str | None:
    if not value:
        return None
    normalized = value.replace("·", " ").replace("UTC", "UTC").strip()
    formats = (
        "%d %b %Y %H:%M UTC",
        "%d %B %Y %H:%M UTC",
        "%Y-%m-%d %H:%M UTC",
        "%b %d, %Y %H:%M UTC",
        "%Y-%m-%dT%H:%M:%SZ",
    )
    for fmt in formats:
        try:
            parsed = datetime.strptime(normalized, fmt).replace(tzinfo=UTC)
            return parsed.isoformat()
        except ValueError:
            continue
    try:
        parsed = datetime.fromisoformat(normalized.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC).isoformat()
    except ValueError:
        return None


def parse_alpha_airdrop_article(
    title: str, html: str, contract: str | None = None
) -> AlphaAirdrop | None:
    lowered = title.lower()
    if "alpha" not in lowered or "airdrop" not in lowered:
        return None
    text = _text(html)
    token = _field(
        text,
        ("Token", "Token Name", "Asset"),
        r"[A-Za-z0-9][A-Za-z0-9._-]{1,30}",
    )
    network = _field(
        text,
        ("Network", "Chain"),
        r"[^\n|]{2,50}",
    )
    points = _field(
        text,
        ("Required Alpha Points", "Alpha Points", "Points Required"),
        r"[0-9][0-9,]*",
    )
    cost = _field(text, ("Cost", "Claim Cost", "Fee"), r"[^\n|]{1,60}")
    campaign_type = _field(text, ("Type", "Airdrop Type"), r"FSFC|Priority")
    slots = _field(
        text,
        ("Total Slots", "Available Slots", "Slots"),
        r"[0-9][0-9,]*",
    )
    start_raw = _field(
        text,
        ("Airdrop Start", "Claim Start", "Start Time"),
        r"[^\n|]{8,60}",
    )
    parsed_start = _start_time(start_raw)
    postponed = bool(
        re.search(r"\b(postponed|delayed|rescheduled)\b", title + " " + text, re.IGNORECASE)
    )
    end_raw = _field(text, ("Airdrop End", "Claim End", "End Time"), r"[^\n|]{8,60}")
    parsed_end = _start_time(end_raw)
    contract_match = re.search(
        r"(?:Contract Address|Token Contract|Contract)\s*[:：]\s*(0x[a-fA-F0-9]{40})",
        text,
        flags=re.IGNORECASE,
    )
    return AlphaAirdrop(
        token=token,
        network=network,
        required_points=points,
        cost=cost,
        campaign_type=campaign_type,
        total_slots=slots,
        start_utc=parsed_start,
        contract=contract or (contract_match.group(1) if contract_match else None),
        postponed=postponed and parsed_start is None,
        end_utc=parsed_end,
    )


def campaign_status(item: AlphaAirdrop) -> str:
    if item.postponed:
        return "postponed"
    if not item.start_utc:
        return "pending"
    try:
        start = datetime.fromisoformat(item.start_utc)
    except ValueError:
        return "pending"
    if start.tzinfo is None:
        start = start.replace(tzinfo=UTC)
    return "upcoming" if start > datetime.now(UTC) else "active"
