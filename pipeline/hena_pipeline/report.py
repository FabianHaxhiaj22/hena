"""Data-quality report from the database.

Writes the statistics between the GENERATED markers of a Markdown file and keeps
everything outside them (the hand-written analysis) untouched, so the report can
be regenerated after every load.
"""

from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

from app.models import Appeal, Bid, Company, Dataset, Institution, PipelineRun, RawDocument, Tender
from sqlalchemy import func, select
from sqlalchemy.orm import Session

BEGIN = "<!-- BEGIN GENERATED: python -m hena_pipeline report -->"
END = "<!-- END GENERATED -->"

TENDER_FIELDS: list[tuple[str, str]] = [
    ("title", "Title / subject"),
    ("reference_number", "Reference number"),
    ("institution_id", "Contracting authority"),
    ("procedure_type_raw", "Procedure type"),
    ("contract_type", "Contract type"),
    ("ceiling_value", "Ceiling (fondi limit)"),
    ("winning_bid", "Winning bid"),
    ("num_bidders", "Number of bidders"),
    ("__bidders", "Bidder list"),
    ("winner_company_id", "Winner"),
    ("__winner_nipt", "Winner NIPT"),
    ("cpv_code", "CPV"),
    ("announced_on", "Announcement date"),
    ("submission_deadline", "Submission deadline"),
    ("awarded_on", "Award date"),
    ("announcement_document_url", "PDF link: announcement"),
    ("criteria_document_url", "PDF link: criteria"),
    ("winner_notice_document_url", "PDF link: winner notice"),
]


def _pct(part: int, whole: int) -> str:
    return "—" if whole == 0 else f"{100 * part / whole:.1f}%"


def _table(headers: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def build(db: Session) -> str:
    real = Dataset.real
    tenders = list(db.scalars(select(Tender).where(Tender.dataset == real)))
    with_bids = set(db.scalars(select(Bid.tender_id).distinct()))
    winner_nipt = {c.id: c.nipt for c in db.scalars(select(Company).where(Company.dataset == real))}
    appeals = list(db.scalars(select(Appeal).where(Appeal.dataset == real)))
    first_appeal_year: dict[int, int] = {}
    for a in appeals:
        if a.tender_id and a.filed_on:
            y = a.filed_on.year
            first_appeal_year[a.tender_id] = min(y, first_appeal_year.get(a.tender_id, y))

    by_source = Counter(t.source for t in tenders)
    lines = [
        BEGIN,
        f"_Generated {datetime.now(UTC):%d.%m.%Y %H:%M} UTC from the database._",
        "",
        "### Tenders loaded",
        "",
        _table(
            ["Source", "Tenders"],
            [
                ["openprocurement (pages saved by hand)", by_source.get("openprocurement", 0)],
                [
                    "KPP stub (from an appeal: reference, title, buyer, value)",
                    by_source.get("kpp", 0),
                ],
                ["**Total**", len(tenders)],
            ],
        ),
        "",
        "**Per year.** Announcement year; for KPP stubs the year of the first appeal "
        "(the KPP data has no announcement date).",
        "",
    ]
    years: dict[str, Counter] = defaultdict(Counter)
    for t in tenders:
        y = t.announced_on.year if t.announced_on else first_appeal_year.get(t.id)
        years[str(y) if y else "(no year)"][t.source] += 1
    lines.append(
        _table(
            ["Year", "openprocurement", "KPP stub", "Total"],
            [
                [y, c.get("openprocurement", 0), c.get("kpp", 0), sum(c.values())]
                for y, c in sorted(years.items())
            ],
        )
    )

    lines += ["", "### Missing values per field (% of tenders without a value)", ""]
    rows = []
    for attr, label in TENDER_FIELDS:
        cells = [label]
        for src in ("openprocurement", "kpp"):
            group = [t for t in tenders if t.source == src]
            if attr == "__bidders":
                missing = sum(t.id not in with_bids for t in group)
            elif attr == "__winner_nipt":
                missing = sum(not winner_nipt.get(t.winner_company_id) for t in group)
            else:
                missing = sum(getattr(t, attr) is None for t in group)
            cells.append(_pct(missing, len(group)))
        rows.append(cells)
    lines.append(_table(["Field", "openprocurement", "KPP stub"], rows))

    lines += ["", "### KPP appeals (health sector)", ""]
    n = len(appeals)
    ay = Counter(str(a.filed_on.year) if a.filed_on else "(no date)" for a in appeals)
    full = {t.id for t in tenders if t.source == "openprocurement"}
    with_nipt = sum(bool(winner_nipt.get(a.complainant_company_id)) for a in appeals)
    lines.append(
        _table(
            ["Measure", "Value"],
            [
                ["Appeals", n],
                [
                    "With a reference number (REF-…)",
                    f"{sum(bool(a.tender_reference) for a in appeals)} "
                    f"({_pct(sum(bool(a.tender_reference) for a in appeals), n)})",
                ],
                [
                    "Linked to a tender (stub or full)",
                    f"{sum(a.tender_id is not None for a in appeals)} "
                    f"({_pct(sum(a.tender_id is not None for a in appeals), n)})",
                ],
                [
                    "Linked to a full openprocurement tender",
                    f"{sum(a.tender_id in full for a in appeals)}",
                ],
                [
                    "Complainant with a valid NIPT",
                    f"{with_nipt} ({_pct(with_nipt, n)})",
                ],
                ["`upheld` = true (VD-P / VD)", sum(a.upheld is True for a in appeals)],
                ["`upheld` = unknown (null)", sum(a.upheld is None for a in appeals)],
            ],
        )
    )
    lines += [
        "",
        "Appeals per filing year: " + ", ".join(f"{y}: {c}" for y, c in sorted(ay.items())),
        "",
    ]
    codes = Counter(a.decision_type or "(no code)" for a in appeals)
    lines.append("Decision codes: " + ", ".join(f"`{k}` {v}" for k, v in codes.most_common()))

    companies = list(db.scalars(select(Company).where(Company.dataset == real)))
    oc_docs = (
        db.scalar(
            select(func.count())
            .select_from(RawDocument)
            .where(RawDocument.source.like("opencorporates%"))
        )
        or 0
    )
    lines += [
        "",
        "### Companies and institutions",
        "",
        _table(
            ["Measure", "Value"],
            [
                ["Companies", len(companies)],
                ["With NIPT", sum(bool(c.nipt) for c in companies)],
                [
                    "Name replaced (may be a natural person)",
                    sum(c.name.startswith("Operator ekonomik") for c in companies),
                ],
                ["Winners found on opencorporates.al", oc_docs],
                [
                    "Institutions",
                    db.scalar(
                        select(func.count())
                        .select_from(Institution)
                        .where(Institution.dataset == real)
                    )
                    or 0,
                ],
            ],
        ),
        "",
        "<details><summary>Institutions counted as health sector (appeals)</summary>",
        "",
    ]
    inst_counts = Counter(a.institution_id for a in appeals)
    names = {
        i.id: i.name for i in db.scalars(select(Institution).where(Institution.dataset == real))
    }
    lines.append(
        _table(
            ["Institution", "Appeals"],
            [[names.get(i, "?"), c] for i, c in inst_counts.most_common()],
        )
    )
    lines += ["", "</details>", ""]

    raw = db.execute(
        select(RawDocument.source, func.count(), func.sum(RawDocument.size_bytes)).group_by(
            RawDocument.source
        )
    ).all()
    lines += [
        "### Cached raw source files",
        "",
        _table(
            ["Source", "Files", "Size"], [[s, c, f"{(b or 0) / 1e6:.2f} MB"] for s, c, b in raw]
        ),
        "",
    ]

    runs = list(db.scalars(select(PipelineRun).order_by(PipelineRun.id.desc()).limit(10)))
    lines += ["### Recent runs and parsing errors", ""]
    run_rows = []
    for r in runs:
        errs = (r.stats or {}).get("parse_errors") or []
        err = (r.stats or {}).get("error")
        run_rows.append(
            [
                r.id,
                r.kind,
                r.status,
                f"{r.started_at:%d.%m.%Y %H:%M}",
                len(errs) + (1 if err else 0),
            ]
        )
    lines.append(_table(["#", "Kind", "Status", "Started", "Errors"], run_rows))
    examples = [e for r in runs for e in ((r.stats or {}).get("parse_errors") or [])][:10]
    examples += [
        {"run": r.id, "error": r.stats["error"]} for r in runs if (r.stats or {}).get("error")
    ]
    if examples:
        lines += ["", "Error examples:", ""] + [f"- `{e}`" for e in examples[:10]]
    else:
        lines += ["", "No parsing errors in the recorded runs."]
    lines += ["", END]
    return "\n".join(lines)


def write(db: Session, path: Path) -> None:
    generated = build(db)
    if path.exists():
        text = path.read_text(encoding="utf-8")
        if BEGIN in text and END in text:
            head, rest = text.split(BEGIN, 1)
            tail = rest.split(END, 1)[1]
            path.write_text(head + generated + tail, encoding="utf-8", newline="\n")
            return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# Data quality\n\n{generated}\n", encoding="utf-8", newline="\n")
