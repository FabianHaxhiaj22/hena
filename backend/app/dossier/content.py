"""What a tender dossier says, collected from the database.

Everything comes from the same stored outputs as the tender page: the tender's facts, the
app's frozen risk model, v3 when stored, otherwise v2 (level, score, SHAP reasons, the
eleven indicators and their evidence), the latest company-graph run, the document analyses
(rules and LLM) and the "Ma shpjego" explanation. Nothing is computed that the page does
not already show.

TABLES is the complete list of tables the dossier may read. Internal tables (users,
audit events, and analyst labels and notes) are not on it, and
tests/test_dossier.py fails if a dossier query touches any table outside it.
"""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.explain import facts as facts_mod
from app.explain import llm as explain_llm
from app.explain import template
from app.explore.evidence import FLAG_LABELS
from app.explore.evidence import num as _num
from app.explore.evidence import pct as _pct
from app.explore.levels import HIGH, LEVEL_LABELS, MEDIUM
from app.models import DocumentAnalysis, Tender, TenderDocument, TenderExplanation
from app.routers.explore import DISCLAIMER, tender_detail

TABLES = frozenset(
    {
        "tenders",
        "institutions",
        "companies",
        "bids",
        "appeals",
        "subsectors",
        "subsector_labels",
        "risk_scores",
        "red_flags",
        "network_runs",
        "network_tender_signals",
        "network_institution_signals",
        "network_rotation_pairs",
        "tender_documents",
        "document_analyses",
        "tender_explanations",
    }
)

FOOTER = "Të dhëna sintetike · " + DISCLAIMER
MONTHS = [
    "janar", "shkurt", "mars", "prill", "maj", "qershor",
    "korrik", "gusht", "shtator", "tetor", "nëntor", "dhjetor",
]  # fmt: skip
GROUP_LABELS = {"tender": "Tenderi", "ankesa": "Ankesat në KPP", "rrjeti": "Rrjeti i fituesve"}
MODE_LABELS = {"llm": "Model gjuhësor (LLM)", "rules": "Rregulla", "template": "Shabllon"}
SHARE_TEXT = {
    "larte": "Ndër 10% më të rrezikshmit",
    "mesem": "Ndër 30% më të rrezikshmit",
    "ulet": "Jo ndër 30% më të rrezikshmit",
}
MEANING = {
    "larte": "Ky tender ka më shumë sinjale rreziku se 9 në 10 tenderë të ngjashëm. "
    "Ia vlen të lexohet i pari.",
    "mesem": "Ky tender ka disa sinjale rreziku, më shumë se shumica e tenderëve të "
    "ngjashëm, por jo sa më të rrezikshmit.",
    "ulet": "Ky tender ka pak ose aspak sinjale rreziku krahasuar me tenderët e ngjashëm.",
}


# ------------------------------------------------------------------ formatting


def lek(v: float | None) -> str:
    return "—" if v is None else f"{_num(v)} lekë"


def num(v: float | None, decimals: int = 0) -> str:
    return _num(v, decimals)


def pct(v: float | None, decimals: int = 0) -> str:
    return _pct(v, decimals)


def day(d: date | datetime | None) -> str:
    if d is None:
        return "—"
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def moment(d: datetime | None) -> str:
    if d is None:
        return "—"
    return f"{day(d)}, {d:%H:%M}"


def _now() -> datetime:
    try:
        return datetime.now(ZoneInfo("Europe/Tirane"))
    except ZoneInfoNotFoundError:  # no time zone database: the date is still right
        return datetime.now(UTC)


# ------------------------------------------------------------------ sections


def _lede(d: dict) -> str | None:
    """One plain sentence: who bought from whom, for how much, with how much competition."""
    t = d["tender"]
    if not (t["institution"] and t["winner"]):
        return None
    s = f"{t['institution']['name']} bleu nga {t['winner']['name']}"
    if t["num_bidders"] == 1:
        s += ", e vetmja ofertuese,"
    elif t["num_bidders"]:
        s += f" ({t['num_bidders']} ofertues)"
    s += f" për {lek(t['value'])}"
    if t["value"] and t["ceiling"]:  # unrounded, so it matches the evidence sentence
        s += f", {pct(t['value'] / t['ceiling'], 1)} e fondit limit"
    days = next((f["observed"] for f in d["flags"] if f["code"] == "short_deadline"), None)
    if days is None and t["announced_on"] and t["submission_deadline"]:
        days = (t["submission_deadline"].date() - t["announced_on"]).days
    if days is not None:
        s += f", me {num(days)} ditë afat për oferta"
    return s + "."


def _verdict(d: dict) -> dict | None:
    r = d["risk"]
    if r is None:
        return None
    sub = (d["subsector"]["rules"] or {}).get("name") or "—"
    fired = [f for f in d["flags"] if f["triggered"]]
    return {
        "level": r["level"],
        "label": f"Rrezik {LEVEL_LABELS[r['level']]}",
        "score": r["score"],
        "score_text": f"Rezultati {num(r['score'])} nga 100",
        "share": f"{SHARE_TEXT[r['level']]} të nënsektorit «{sub}».",
        "meaning": MEANING[r["level"]],
        "fired": f"{len(fired)} nga {len(d['flags'])} treguesit u ndezën.",
        "model_version": r["model_version"],
    }


def _reasons(d: dict) -> list[dict]:
    r = d["risk"]
    if r is None:
        return []
    items = [x for x in r["reasons"] if x.get("kind") != "none"]
    total = sum(float(x.get("contribution") or 0) for x in items)
    return [
        {
            "label": x.get("label") or x.get("code"),
            "display": x.get("display"),
            "kind": "tregues" if x.get("kind") == "flag" else "modeli (SHAP)",
            "is_flag": x.get("kind") == "flag",
            "contribution": float(x.get("contribution") or 0),
            "share": (float(x.get("contribution") or 0) / total) if total > 0 else None,
        }
        for x in items
    ]


def _evidence(d: dict) -> dict:
    fired = [
        {
            "label": f["label"],
            "evidence": f["evidence"],
            "meta": " · ".join(
                [GROUP_LABELS.get(f["group"], f["group"])]
                + ([f"forca {num(f['strength'], 2)}"] if f["strength"] < 1 else [])
                + ([f"pesha {num(f['weight'], 2)}"] if f["weight"] is not None else [])
            ),
        }
        for f in d["flags"]
        if f["triggered"]
    ]
    quiet = [f["label"] for f in d["flags"] if not f["triggered"]]
    return {"fired": fired, "quiet": quiet}


def _network(d: dict) -> dict | None:
    n = d["network"]
    if n is None:
        return None
    rot = n["rotation"]
    pair = rot.get("pair")
    group = rot.get("group")
    rotation = None
    if rot["flag"] and group:
        others = [
            m["name"] or "—"
            for m in group["members"]
            if m["id"] != ((d["tender"]["winner"] or {}).get("id"))
        ]
        rotation = (
            f"Rotacion i mundshëm me {' dhe '.join(others) or 'një kompani tjetër'}: "
            f"radhë {' + '.join(str(m['turns']) for m in group['members'])} te ky institucion, "
            f"{group['changes']} ndërrime fituesi, p e korrigjuar = "
            f"{num(group['p_adjusted'], 3)}"
        )
        if group.get("cover_bids"):
            rotation += f", {group['cover_bids']} oferta mbuluese"
        rotation += "."
    elif rot["flag"]:
        rotation = "Rotacion i mundshëm me " + (
            rot["partner"]["name"] if rot.get("partner") else "një kompani tjetër"
        )
        if pair:
            rotation += (
                f": {pair['wins_a']} + {pair['wins_b']} fitore te ky institucion, radhitje "
                f"{pct(pair['alternation'])}, p = {num(pair['p_chance'], 3)}"
            )
        rotation += "."
    owners = [
        f"{a['name']} dhe {b['name']} kanë një pronar të përbashkët dhe ofertuan të dyja."
        for a, b in n["shared_owner"]["pairs"]
    ]
    c = n["concentration"]
    return {
        "rotation": rotation,
        "shared_owner": owners,
        "concentration": [
            ("HHI i blerësit", num(c["buyer_hhi"], 2)),
            (f"{c['top_k'] or 3} furnitorët kryesorë", pct(c["buyer_topk_share"])),
            ("Pjesa e fituesit", pct(c["winner_share_value"], 1)),
            ("Furnitorë efektivë", num(c["effective_suppliers"], 1)),
        ],
        "model_version": n["model_version"],
    }


def _diagram(d: dict) -> dict | None:
    """The tender's companies around its buyer: bids, rotation and shared owners."""
    t = d["tender"]
    if not t["institution"] or not d["bids"]:
        return None
    companies = [
        {
            "id": b["company"]["id"],
            "name": b["company"]["name"] or "—",
            "winner": bool(b["is_winner"]),
            "bid": True,
        }
        for b in d["bids"]
    ]
    ids = {c["id"] for c in companies}
    n = d["network"] or {}
    rot = n.get("rotation") or {}
    rotation = None
    if rot.get("flag") and rot.get("partner") and t["winner"]:
        partner = rot["partner"]
        if partner["id"] not in ids:
            companies.append(
                {"id": partner["id"], "name": partner["name"] or "—", "winner": False, "bid": False}
            )
            ids.add(partner["id"])
        rotation = (t["winner"]["id"], partner["id"])
    owners = [
        (a["id"], b["id"])
        for a, b in (n.get("shared_owner") or {}).get("pairs", [])
        if a["id"] in ids and b["id"] in ids
    ]
    return {
        "institution": t["institution"]["name"],
        "companies": companies,
        "rotation": rotation,
        "shared_owner": owners,
    }


def _analysis(a: DocumentAnalysis) -> dict:
    return {
        "mode": a.mode,
        "llm_model": a.llm_model,
        "model_version": a.model_version,
        "item": a.item,
        "quantity": float(a.quantity) if a.quantity is not None else None,
        "unit": a.unit,
        "quantity_evidence": a.quantity_evidence,
        "unit_price": float(a.unit_price) if a.unit_price is not None else None,
        "tailored": [
            {"text": r.get("text"), "brand": r.get("brand"), "reason": r.get("reason")}
            for r in (a.tailored_requirements or [])
            if r.get("text")
        ],
        "fallback_reason": a.fallback_reason,
    }


def _documents(db: Session, tender_id: int) -> dict:
    doc = db.scalars(select(TenderDocument).where(TenderDocument.tender_id == tender_id)).first()
    if doc is None:
        return {"available": False}
    rows = db.scalars(
        select(DocumentAnalysis)
        .where(DocumentAnalysis.document_id == doc.id)
        .order_by(DocumentAnalysis.computed_at.desc(), DocumentAnalysis.id.desc())
    ).all()
    by_mode: dict[str, dict] = {}
    for a in rows:  # newest first: keep the latest analysis per method
        by_mode.setdefault(a.mode, _analysis(a))
    llm, rules = by_mode.get("llm"), by_mode.get("rules")
    tailored: list[dict] = []
    for a, who in ((llm, "LLM"), (rules, "rregullat")):
        for r in (a or {}).get("tailored", []):
            hit = next((x for x in tailored if x["text"] == r["text"]), None)
            if hit:
                hit["found_by"].append(who)
            else:
                tailored.append({**r, "found_by": [who]})
    return {
        "available": True,
        "key": doc.doc_key,
        "llm": llm,
        "rules": rules,
        "tailored": tailored,
    }


def _explanation(db: Session, tender) -> dict:
    """The guarded LLM text cached for the current facts, otherwise the template.

    The cached text passed the grounding check when it was stored; it is checked again
    here, so a dossier never prints an LLM sentence the guard would reject today.
    """
    facts = facts_mod.gather(db, tender)
    digest = facts_mod.digest(facts)
    base = template.paragraphs(facts)
    cached = db.scalars(
        select(TenderExplanation)
        .where(
            TenderExplanation.tender_id == tender.id,
            TenderExplanation.facts_sha256 == digest,
            TenderExplanation.mode == "llm",
        )
        .order_by(TenderExplanation.created_at.desc(), TenderExplanation.id.desc())
        .limit(1)
    ).first()
    if cached is not None:
        paras = [p for p in cached.text.split("\n\n") if p.strip() and p != template.DISCLAIMER]
        if paras and explain_llm.check(paras, facts, "\n".join(base)) is None:
            return {
                "mode": "llm",
                "llm_model": cached.llm_model,
                "paragraphs": paras,
                "note": f"Shkruar nga modeli gjuhësor ({cached.llm_model}) vetëm nga faktet e "
                "tenderit dhe e kontrolluar nga kodi: çdo numër dhe emër duhet të jetë te "
                "faktet.",
            }
    return {
        "mode": "template",
        "llm_model": None,
        "paragraphs": base,
        "note": "Shpjegim me shabllon: fjali të fiksuara, të plotësuara vetëm me faktet e "
        "tenderit. Nuk ka tekst të kontrolluar nga modeli gjuhësor për këto fakte.",
    }


def _facts_table(d: dict) -> list[tuple[str, str]]:
    t = d["tender"]
    sub = d["subsector"]
    return [
        ("Kodi", t["key"] or "—"),
        ("Referenca", t["reference"] or "—"),
        ("Blerësi", (t["institution"] or {}).get("name") or "—"),
        ("Fituesi", (t["winner"] or {}).get("name") or "—"),
        ("NIPT i fituesit", (t["winner"] or {}).get("nipt") or "—"),
        ("Oferta fituese", lek(t["value"])),
        ("Fondi limit", lek(t["ceiling"])),
        (
            "Oferta / fondi limit",
            pct(t["value"] / t["ceiling"], 1) if t["value"] and t["ceiling"] else "—",
        ),
        ("Ofertues", num(t["num_bidders"])),
        ("Procedura", t["procedure"] or "—"),
        ("Kontrata", t["contract_type"] or "—"),
        ("Nënsektori", (sub["rules"] or {}).get("name") or "—"),
        ("Shpallur", day(t["announced_on"])),
        ("Afati i ofertave", moment(t["submission_deadline"])),
        ("Fituesi u shpall", day(t["awarded_on"])),
        ("Statusi", t["status"] or "—"),
    ]


def _bids(d: dict) -> list[dict]:
    return [
        {
            "rank": "—" if b["rank"] is None else str(b["rank"]),
            "name": b["company"]["name"] or "—",
            "nipt": b["company"]["nipt"] or "—",
            "value": lek(b["value"]),
            "note": "fitues" if b["is_winner"] else "skualifikuar" if b["is_disqualified"] else "",
        }
        for b in d["bids"]
    ]


def _appeals(d: dict) -> list[str]:
    out = []
    for a in d["appeals"]:
        s = f"{a['complaint_number'] or 'Ankesë'}, {day(a['filed_on'])}"
        if a["complainant"]:
            s += f", ankues: {a['complainant']['name']}"
        s += ": " + (
            "e pranuar"
            if a["upheld"] is True
            else "e refuzuar"
            if a["upheld"] is False
            else "pa vendim të qartë"
        )
        out.append(s + ".")
    return out


# ------------------------------------------------------------------ the dossier


def build(db: Session, tender_id: int, now: datetime | None = None) -> dict:
    """Everything the PDF prints, as plain data. Raises 404 like the tender page."""
    d = tender_detail(tender_id=tender_id, db=db, _=None)
    t = d["tender"]

    tender = db.get(Tender, tender_id)
    documents = _documents(db, tender_id)
    doc_versions = sorted(
        {a["model_version"] for a in (documents.get("llm"), documents.get("rules")) if a}
    )
    clf = d["subsector"]["classifier"]
    year = t["announced_on"].year if t["announced_on"] else None
    return {
        "generated_at": now or _now(),
        "tender": {
            "id": t["id"],
            "key": t["key"],
            "title": t["title"] or t["key"],
            "kicker": " · ".join(
                x
                for x in (
                    t["key"],
                    (d["subsector"]["rules"] or {}).get("name"),
                    str(year) if year else None,
                )
                if x
            ),
            "lede": _lede(d),
        },
        "model": d.get("model", "v2"),
        "versions": {
            "risk": (d["risk"] or {}).get("model_version"),
            "graph": (d["network"] or {}).get("model_version"),
            "documents": ", ".join(doc_versions) or None,
            "classifier": clf["model_version"] if clf else None,
        },
        "verdict": _verdict(d),
        "reasons": _reasons(d),
        "evidence": _evidence(d),
        "network": _network(d),
        "diagram": _diagram(d),
        "documents": documents,
        "explanation": _explanation(db, tender),
        "facts": _facts_table(d),
        "bids": _bids(d),
        "appeals": _appeals(d),
        "subsector": {
            "rules": (d["subsector"]["rules"] or {}).get("name"),
            "classifier": clf["name"] if clf else None,
            "confidence": clf["confidence"] if clf else None,
            "agree": d["subsector"]["agree"],
        },
        "levels": {"high": HIGH, "medium": MEDIUM},
        "flag_count": len(FLAG_LABELS),
        "disclaimer": DISCLAIMER,
        "footer": FOOTER,
    }


def filename(content: dict) -> str:
    key = "".join(ch for ch in (content["tender"]["key"] or "tender") if ch.isalnum() or ch == "-")
    return f"hena-dosja-{key}.pdf"
