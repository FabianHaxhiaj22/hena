"""Hëna data pipeline (Phase 2): openprocurement.al health tenders, KPP appeals
(OCDS) and company registry data, cached raw and loaded into Postgres with
provenance."""

__version__ = "0.1.0"

USER_AGENT = (
    "HenaResearchBot/0.1 (university AI course project; "
    "contact: see https://github.com/FabianHaxhiaj22/hena)"
)
MAX_REQUESTS_PER_SECOND = 1.0
