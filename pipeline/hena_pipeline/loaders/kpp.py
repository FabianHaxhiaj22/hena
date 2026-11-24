"""KPP (Public Procurement Commission) appeals from the Open Contracting Data Registry.

Source: https://data.open-contracting.org/en/publication/134 (OCDS, CC BY 4.0).
One gzip'd JSON-lines file holds all releases; each release is one complaint with
the tender it concerns (reference, title, buyer, estimated value) and the decision.

For health-sector buyers this loads, as origin "real":
* the contracting authority -> institutions
* the complainant (NIPT from party id "AL-QKB-<NIPT>") -> companies
* the appeal -> appeals (complaint number, dates, decision code/text, upheld)
* a tender stub per reference number -> tenders (source="kpp"), so appeals are
  matched to tenders by reference; a later openprocurement load fills the stub.

`upheld` is True only when the decision itself says the authority accepted the
complaint (VD-P fully, VD partially). For final decisions (VP) the outcome is only
in the decision document, so it stays null. Never guessed.
"""

import gzip
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, field

from app.models import Appeal, Dataset, Tender
from sqlalchemy import select
from sqlalchemy.orm import Session

from hena_pipeline.clean import clean_text, normalize_nipt, parse_amount, parse_date
from hena_pipeline.entities import EntityStats, upsert_company, upsert_institution
from hena_pipeline.health import is_health_buyer
from hena_pipeline.http import PoliteClient

SOURCE = "kpp_ocds"
PUBLICATION_URL = "https://data.open-contracting.org/en/publication/134"
DOWNLOAD_URL = f"{PUBLICATION_URL}/download?name=full.jsonl.gz"

REF_RE = re.compile(r"\bREF-\d{3,6}-\d{2}-\d{2}-\d{4}\b", re.I)
UPHELD_CODES = {"VD-P": True, "VD": True}


@dataclass
class KppStats:
    releases: int = 0
    ocids: int = 0
    health_appeals: int = 0
    appeals_new: int = 0
    appeals_updated: int = 0
    tender_stubs_new: int = 0
    linked_to_tender: int = 0
    without_reference: int = 0
    invalid_complainant_nipt: int = 0
    upheld_true: int = 0
    upheld_unknown: int = 0
    decision_codes: dict = field(default_factory=dict)
    per_year: dict = field(default_factory=dict)
    health_institutions: dict = field(default_factory=dict)
    parse_errors: list = field(default_factory=list)
    entities: dict = field(default_factory=dict)


def read_releases(content: bytes) -> list[dict]:
    text = gzip.decompress(content).decode("utf-8")
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        obj = json.loads(line)
        out.extend(obj.get("releases", [obj]))
        if n > 2_000_000:
            raise ValueError("unexpectedly large KPP file")
    return out


def latest_per_ocid(releases: list[dict]) -> list[dict]:
    best: dict[str, dict] = {}
    for r in releases:
        key = r.get("ocid") or r.get("id")
        if key and (key not in best or (r.get("date") or "") >= (best[key].get("date") or "")):
            best[key] = r
    return list(best.values())


def tender_reference(tender: dict) -> str | None:
    for candidate in (tender.get("id"), tender.get("identifiers")):
        text = json.dumps(candidate, ensure_ascii=False) if candidate is not None else ""
        if m := REF_RE.search(text):
            return m.group(0).upper()
    return None


def decision_code(result: str | None) -> str | None:
    s = clean_text(result)
    if not s:
        return None
    code = s.split(" - ", 1)[0].strip().upper()
    return code if re.fullmatch(r"[A-Z]{1,4}(-[A-Z])?", code) else None


def _tender_stub(db: Session, ref: str | None, key: str, release: dict, inst, raw_id, stats):
    """Return the tender for this reference: an existing full tender, or a KPP stub."""
    if ref:
        existing = db.scalar(
            select(Tender)
            .where(Tender.dataset == Dataset.real, Tender.reference_number == ref)
            .order_by(Tender.source.desc())  # prefer 'openprocurement' over 'kpp'
        )
        if existing:
            return existing
    sid = f"kpp:{ref or key}"[:64]
    stub = db.scalar(
        select(Tender).where(Tender.dataset == Dataset.real, Tender.source_tender_id == sid)
    )
    if stub:
        return stub
    t = release.get("tender") or {}
    value = t.get("value") or {}
    category = t.get("mainProcurementCategory")
    if isinstance(category, list):
        category = category[0] if category else None
    stub = Tender(
        dataset=Dataset.real,
        source="kpp",
        source_tender_id=sid,
        source_url=PUBLICATION_URL,
        raw_document_id=raw_id,
        title=clean_text(t.get("title")) or clean_text(t.get("description")),
        reference_number=ref,
        institution_id=inst.id if inst else None,
        contract_type=clean_text(category),
        # OCDS tender.value = estimated (upper) value of the procurement, i.e. fondi limit.
        ceiling_value=parse_amount(value.get("amount")),
        currency=(clean_text(value.get("currency")) or "ALL")[:3],
    )
    db.add(stub)
    db.flush()
    stats.tender_stubs_new += 1
    return stub


def load_releases(db: Session, releases: list[dict], *, raw_id: int | None) -> KppStats:
    stats = KppStats(releases=len(releases))
    ent = EntityStats()
    unique = latest_per_ocid(releases)
    stats.ocids = len(unique)
    codes: Counter = Counter()
    years: Counter = Counter()
    institutions: Counter = Counter()

    for r in unique:
        ocid = r.get("ocid") or r.get("id")
        try:
            with db.begin_nested():  # one savepoint per release
                tender = r.get("tender") or {}
                buyer = (tender.get("procuringEntity") or {}).get("name")
                if not is_health_buyer(buyer):
                    continue  # leaves the (empty) savepoint
                stats.health_appeals += 1
                complaint = r.get("complaints") or {}
                if isinstance(complaint, list):
                    complaint = complaint[0] if complaint else {}
                decision = complaint.get("decision") or {}

                inst = upsert_institution(
                    db, buyer, source_url=PUBLICATION_URL, raw_id=raw_id, stats=ent
                )
                institutions[inst.name if inst else "(pa emër)"] += 1

                author = complaint.get("author") or {}
                if author and not normalize_nipt(author.get("id")):
                    stats.invalid_complainant_nipt += 1
                company = upsert_company(
                    db,
                    author.get("name"),
                    author.get("id"),
                    source_url=PUBLICATION_URL,
                    raw_id=raw_id,
                    stats=ent,
                )

                ref = tender_reference(tender)
                if not ref:
                    stats.without_reference += 1
                t = _tender_stub(db, ref, ocid, r, inst, raw_id, stats)

                code = decision_code(decision.get("result") or decision.get("type"))
                codes[code or "(pa kod)"] += 1
                upheld = UPHELD_CODES.get(code) if code else None
                stats.upheld_true += upheld is True
                stats.upheld_unknown += upheld is None
                filed = parse_date(complaint.get("date"))
                years[str(filed.year) if filed else "(pa datë)"] += 1

                appeal = db.scalar(
                    select(Appeal).where(Appeal.dataset == Dataset.real, Appeal.source_ocid == ocid)
                )
                if appeal is None:
                    appeal = Appeal(dataset=Dataset.real, source_ocid=ocid)
                    db.add(appeal)
                    stats.appeals_new += 1
                else:
                    stats.appeals_updated += 1
                appeal.source_url = PUBLICATION_URL
                appeal.raw_document_id = raw_id
                appeal.institution_id = inst.id if inst else None
                appeal.complainant_company_id = company.id if company else None
                appeal.tender_reference = ref
                appeal.tender_id = t.id if t else None
                appeal.complaint_number = clean_text(complaint.get("id"))
                appeal.filed_on = filed
                appeal.decided_on = parse_date(decision.get("date"))
                appeal.decision_type = code
                appeal.decision_raw = clean_text(decision.get("result") or decision.get("type"))
                appeal.upheld = upheld
                stats.linked_to_tender += appeal.tender_id is not None
                db.flush()
        except Exception as exc:  # noqa: BLE001 - record and continue, reported later
            if len(stats.parse_errors) < 20:
                stats.parse_errors.append({"ocid": ocid, "error": f"{type(exc).__name__}: {exc}"})

    stats.decision_codes = dict(codes.most_common())
    stats.per_year = dict(sorted(years.items()))
    stats.health_institutions = dict(institutions.most_common())
    stats.entities = asdict(ent)
    return stats


def run(db: Session, client: PoliteClient, *, refresh: bool = False) -> KppStats:
    cached = client.get(DOWNLOAD_URL, source=SOURCE, refresh=refresh)
    releases = read_releases(cached.read_bytes())
    stats = load_releases(db, releases, raw_id=cached.raw.id)
    db.commit()
    return stats
