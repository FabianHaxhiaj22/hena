"""Tenders saved by hand from openprocurement.al in a normal browser.

openprocurement.al refuses automated clients (Cloudflare challenge), so the team saves
pages manually. Folder layout (under the gitignored data dir):

    data/manual/openprocurement/<tender id>/tender.json   "Convert into json" output
    data/manual/openprocurement/<tender id>/page.html     the detail page (HTML only)

<tender id> is the number in https://openprocurement.al/en/htender/view/id/<id>.
Both files are registered as raw documents, unchanged. The JSON is preferred; the HTML
is used for document (PDF) links and as a fallback for fields the JSON lacks.

PROVISIONAL MAPPING: the JSON format hasn't been seen yet (the site can't be fetched
automatically). Fields are matched by candidate key names (FIELDS). Every run reports
which key matched each field (stats.field_keys), and `python -m hena_pipeline inspect`
prints the key structure of saved files, so the mapping can be confirmed or corrected
from the first real samples. Unmatched fields stay null. Nothing is guessed.
"""

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from app.models import Appeal, Bid, Dataset, Tender
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from hena_pipeline.clean import (
    clean_text,
    normalize_nipt,
    parse_amount,
    parse_date,
    parse_datetime,
)
from hena_pipeline.entities import EntityStats, upsert_company, upsert_institution
from hena_pipeline.store import RawStore

SOURCE = "openprocurement_manual"
BASE = "https://openprocurement.al"


def page_url(tender_id: str) -> str:
    return f"{BASE}/en/htender/view/id/{tender_id}"


def _k(key: str) -> str:
    return re.sub(r"[^a-z0-9]", "", key.lower())


# field -> candidate JSON keys (compared lower-case without punctuation).
FIELDS: dict[str, list[str]] = {
    "title": [
        "title",
        "tendertitle",
        "tendername",
        "name",
        "object",
        "objekti",
        "objektiiprokurimit",
        "subject",
        "description",
    ],
    "reference": [
        "referencenumber",
        "reference",
        "refnumber",
        "ref",
        "nrreference",
        "numrireferences",
        "procurementreference",
    ],
    "institution": [
        "contractingauthority",
        "authority",
        "autoritetikontraktues",
        "institution",
        "buyer",
        "procuringentity",
        "authorityname",
    ],
    "procedure": ["proceduretype", "procedure", "llojiiprocedures", "typeofprocedure"],
    "contract_type": ["contracttype", "llojiikontrates", "typeofcontract", "category"],
    "status": ["status", "statusi", "tenderstatus"],
    "ceiling": [
        "limitfund",
        "fondilimit",
        "fundlimit",
        "limitedfund",
        "estimatedvalue",
        "budget",
        "fondi",
    ],
    "winning_bid": [
        "winnervalue",
        "winningbid",
        "winnerbid",
        "winneroffer",
        "vlerafituese",
        "contractvalue",
        "valueofwinner",
        "winnerprice",
    ],
    "winner_name": ["winner", "winnername", "fituesi", "operatorifitues", "winnercompany"],
    "winner_nipt": ["winnernipt", "winnernuis", "niptifituesit", "winnertaxid"],
    "num_bidders": [
        "numberofbidders",
        "numbidders",
        "nrofertuesve",
        "bidderscount",
        "numberofoffers",
    ],
    "bidders": ["bidders", "offers", "operators", "ofertuesit", "participants", "bids"],
    "announced_on": [
        "publicationdate",
        "datepublished",
        "dataepublikimit",
        "announcementdate",
        "publishedon",
        "published",
    ],
    "deadline": [
        "deadline",
        "closingdate",
        "submissiondeadline",
        "dataembylljes",
        "openingdate",
        "dataehapjes",
    ],
    "awarded_on": ["awarddate", "winnerdate", "dataeshpalljesfitues"],
    "signed_on": ["contractdate", "signingdate", "dataelidhjeskontrates"],
    "cpv": ["cpv", "cpvcode", "kodicpv"],
}

DOC_HINTS = {
    "announcement": re.compile(r"(?i)njoftim(?!.*fitues)|announcement|notice of contract|shpallj"),
    "criteria": re.compile(r"(?i)kriter|criteria|dst|dokumentet e tenderit|tender doc"),
    "winner": re.compile(r"(?i)fitues|winner|award|klasifikim"),
}


@dataclass
class ManualStats:
    folders: int = 0
    loaded: int = 0
    skipped: int = 0
    stubs_filled: int = 0
    appeals_linked: int = 0
    bids: int = 0
    field_keys: dict = field(default_factory=dict)
    missing: dict = field(default_factory=dict)
    parse_errors: list = field(default_factory=list)
    entities: dict = field(default_factory=dict)


# ------------------------------------------------------------------ JSON helpers


def walk(obj: Any, path: str = ""):
    """Yield (path, key, value) for every key in nested dicts/lists."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else str(k)
            yield p, str(k), v
            yield from walk(v, p)
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:50]):
            yield from walk(v, f"{path}[{i}]")


def find(obj: Any, field_name: str) -> tuple[str | None, Any]:
    """First value whose key matches a candidate (in FIELDS order). Returns (path, value)."""
    candidates = FIELDS[field_name]
    hits = {}
    for path, key, value in walk(obj):
        ck = _k(key)
        if ck in candidates and ck not in hits and value not in (None, "", [], {}):
            hits[ck] = (path, value)
    for c in candidates:
        if c in hits:
            return hits[c]
    return None, None


def scalar(value: Any) -> Any:
    if isinstance(value, dict):
        for k in ("name", "value", "amount", "title", "text", "code"):
            if k in value:
                return value[k]
        return None
    if isinstance(value, list):
        return None
    return value


# ----------------------------------------------------------------- HTML helpers


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.links.append((self._href, " ".join("".join(self._text).split())))
            self._href = None


def document_links(html: str | None, data: Any, base: str) -> dict[str, str | None]:
    """Announcement / criteria / winner-notice PDF links (stored, not downloaded)."""
    candidates: list[tuple[str, str]] = []
    if html:
        p = _Links()
        p.feed(html)
        candidates += p.links
    for path, key, value in walk(data):
        if isinstance(value, str) and re.search(r"(?i)\.pdf\b|/download", value):
            candidates.append((value, f"{key} {path}"))
    out: dict[str, str | None] = {"announcement": None, "criteria": None, "winner": None}
    for href, text in candidates:
        if not href or not re.search(r"(?i)\.pdf\b|/download|/document", href):
            continue
        for kind in ("winner", "criteria", "announcement"):
            if out[kind] is None and DOC_HINTS[kind].search(f"{text} {href}"):
                out[kind] = urljoin(base, href)
                break
    return out


# ---------------------------------------------------------------------- loading


def discover(manual_dir: Path) -> list[Path]:
    root = manual_dir / "openprocurement"
    if not root.is_dir():
        return []
    return sorted(p for p in root.iterdir() if p.is_dir() and p.name.isdigit())


def _bidders(value: Any) -> list[dict]:
    if not isinstance(value, list):
        return []
    out = []
    for b in value:
        if not isinstance(b, dict):
            continue
        name = scalar(find(b, "winner_name")[1]) or b.get("name") or b.get("operator")
        nipt = next((v for _, k, v in walk(b) if _k(k) in {"nipt", "nuis", "taxid", "vat"}), None)
        val = next(
            (
                v
                for _, k, v in walk(b)
                if _k(k)
                in {"value", "offer", "amount", "price", "bid", "vleraeofertes", "offervalue"}
            ),
            None,
        )
        out.append({"name": name, "nipt": nipt, "value": val, "raw": b})
    return out


def load_folder(db: Session, store: RawStore, folder: Path, stats: ManualStats, keys: Counter):
    tid = folder.name
    url = page_url(tid)
    json_path = next(iter(sorted(folder.glob("*.json"))), None)
    html_path = next(iter(sorted(folder.glob("*.htm*"))), None)
    if not json_path and not html_path:
        stats.skipped += 1
        return

    data: Any = {}
    raw_json = raw_html = None
    if json_path:
        raw_json = store.register_file(SOURCE, f"{url}#json", json_path, "application/json")
        data = json.loads(json_path.read_text(encoding="utf-8-sig"))
    html = None
    if html_path:
        raw_html = store.register_file(SOURCE, url, html_path, "text/html")
        html = html_path.read_text(encoding="utf-8", errors="replace")
    raw = raw_json or raw_html

    values: dict[str, Any] = {}
    for name in FIELDS:
        path, value = find(data, name)
        values[name] = value
        if path:
            keys[f"{name} <- {re.sub(r'\[\d+\]', '[]', path)}"] += 1
        else:
            stats.missing[name] = stats.missing.get(name, 0) + 1

    ent = EntityStats()
    inst = upsert_institution(
        db, scalar(values["institution"]), source_url=url, raw_id=raw.raw.id, stats=ent
    )
    ref = clean_text(scalar(values["reference"]))
    winner = None
    winner_nipt = normalize_nipt(scalar(values["winner_nipt"]))
    if values["winner_name"] or winner_nipt:
        winner = upsert_company(
            db,
            scalar(values["winner_name"]),
            winner_nipt,
            source_url=url,
            raw_id=raw.raw.id,
            stats=ent,
        )

    tender = db.scalar(
        select(Tender).where(Tender.dataset == Dataset.real, Tender.source_tender_id == tid)
    )
    if tender is None and ref:
        tender = db.scalar(
            select(Tender).where(
                Tender.dataset == Dataset.real,
                Tender.source == "kpp",
                Tender.reference_number == ref,
            )
        )
        if tender is not None:
            stats.stubs_filled += 1
    if tender is None:
        tender = Tender(dataset=Dataset.real, source_tender_id=tid)
        db.add(tender)

    docs = document_links(html, data, url)
    bidders = _bidders(values["bidders"])
    tender.source = "openprocurement"
    tender.source_tender_id = tid
    tender.source_url = url
    tender.raw_document_id = raw.raw.id
    tender.title = clean_text(scalar(values["title"]))
    tender.reference_number = ref
    tender.institution_id = inst.id if inst else None
    tender.procedure_type_raw = clean_text(scalar(values["procedure"]))
    tender.contract_type = clean_text(scalar(values["contract_type"]))
    tender.status = clean_text(scalar(values["status"]))
    tender.ceiling_value = parse_amount(scalar(values["ceiling"]))
    tender.winning_bid = parse_amount(scalar(values["winning_bid"]))
    tender.winner_company_id = winner.id if winner else None
    n = scalar(values["num_bidders"])
    tender.num_bidders = int(n) if str(n or "").strip().isdigit() else (len(bidders) or None)
    tender.announced_on = parse_date(scalar(values["announced_on"]))
    tender.submission_deadline = parse_datetime(scalar(values["deadline"]))
    tender.awarded_on = parse_date(scalar(values["awarded_on"]))
    tender.contract_signed_on = parse_date(scalar(values["signed_on"]))
    tender.cpv_code = clean_text(scalar(values["cpv"]))
    tender.announcement_document_url = docs["announcement"]
    tender.criteria_document_url = docs["criteria"]
    tender.winner_notice_document_url = docs["winner"]
    tender.fetched_at = raw.raw.fetched_at
    db.flush()

    for b in bidders:
        company = upsert_company(
            db, b["name"], b["nipt"], source_url=url, raw_id=raw.raw.id, stats=ent
        )
        if company is None:
            continue
        bid = db.scalar(select(Bid).where(Bid.tender_id == tender.id, Bid.company_id == company.id))
        if bid is None:
            bid = Bid(tender_id=tender.id, company_id=company.id)
            db.add(bid)
            stats.bids += 1
        bid.bid_value = parse_amount(scalar(b["value"]))
        bid.is_winner = (company.id == tender.winner_company_id) if winner else None
        bid.source_url = url

    if ref:
        res = db.execute(
            update(Appeal)
            .where(Appeal.dataset == Dataset.real, Appeal.tender_reference == ref)
            .values(tender_id=tender.id)
        )
        stats.appeals_linked += res.rowcount or 0
    for k, v in vars(ent).items():
        if isinstance(v, int):
            stats.entities[k] = stats.entities.get(k, 0) + v
    stats.loaded += 1


def run(db: Session, store: RawStore, manual_dir: Path) -> ManualStats:
    stats = ManualStats()
    keys: Counter = Counter()
    for folder in discover(manual_dir):
        stats.folders += 1
        try:
            with db.begin_nested():
                load_folder(db, store, folder, stats, keys)
        except Exception as exc:  # noqa: BLE001 - recorded in the report
            if len(stats.parse_errors) < 50:
                stats.parse_errors.append(
                    {"tender": folder.name, "error": f"{type(exc).__name__}: {exc}"}
                )
    stats.field_keys = dict(keys.most_common())
    db.commit()
    return stats


def inspect(manual_dir: Path, limit: int = 3) -> str:
    """Key structure of the first saved JSON files, to confirm the mapping."""
    lines = []
    for folder in discover(manual_dir)[:limit]:
        for jp in sorted(folder.glob("*.json")):
            data = json.loads(jp.read_text(encoding="utf-8-sig"))
            lines.append(f"== {folder.name}/{jp.name}")
            seen = set()
            for path, _, value in walk(data):
                p = re.sub(r"\[\d+\]", "[]", path)
                if p in seen:
                    continue
                seen.add(p)
                kind = type(value).__name__
                lines.append(f"   {p}  ({kind})")
    return "\n".join(lines) or "No saved JSON files found."
