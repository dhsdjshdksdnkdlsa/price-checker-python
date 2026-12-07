import logging
import re


class _SecretRedactionFilter(logging.Filter):
    """Redact credentials embedded in HTTP request URLs before they reach logs."""

    PATTERNS = (
        (re.compile(r"(?i)(apikey=)[^&\\s]+"), r"\1[REDACTED]"),
        (re.compile(r"(?i)(/bot)[^/\\s]+(/)"), r"\1[REDACTED]\2"),
        (re.compile(r"(?i)(nodereal\\.io/v1/)[^/?\\s]+"), r"\1[REDACTED]"),
        (re.compile(r"(?i)(api[_-]?key=)[^&\\s]+"), r"\1[REDACTED]"),
    )

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            return True
        for pattern, replacement in self.PATTERNS:
            message = pattern.sub(replacement, message)
        record.msg = message
        record.args = ()
        return True


def configure_logging(level: str = "INFO") -> None:
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    root = logging.getLogger()
    if not any(isinstance(item, _SecretRedactionFilter) for item in root.filters):
        root.addFilter(_SecretRedactionFilter())
    for handler in root.handlers:
        if not any(isinstance(item, _SecretRedactionFilter) for item in handler.filters):
            handler.addFilter(_SecretRedactionFilter())
