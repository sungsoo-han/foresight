"""S16. Decision Desk HQ polling averages: keyed/paid API, OFF by default (sources.yaml ddhq.enabled).
If Samuel adds a key (DDHQ_API_KEY) and switches it on, averages are shown only as a comparison line."""
from __future__ import annotations

from ..config_loader import api_key, sources_cfg
from .base import FetchError
from .records import ScrapeResult

SOURCE_ID = "ddhq"


def enabled() -> bool:
    return bool(sources_cfg().get("ddhq", {}).get("enabled")) and bool(api_key("DDHQ_API_KEY"))


def scrape() -> ScrapeResult:
    if not enabled():
        raise FetchError("Decision Desk HQ is switched off (needs a paid key)")
    # The endpoint layout is only documented to account holders; wire it here once a key exists.
    raise FetchError("DDHQ connector not configured")
