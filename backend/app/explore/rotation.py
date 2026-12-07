"""Possible bid rotation as risk model v3 judged it (graph 1.3), read from stored flags.

Graph 1.3 is not a separate run: risk model v3 calls it while scoring and stores, on each
tender whose winner belongs to a flagged group, a ``bid_rotation`` red flag whose evidence
describes the group (members, turns, p-values). This module gathers those rows back into
groups, one per buyer, market and set of companies, for the network page, the profiles and
the tender page. It reads ``red_flags`` of one stored version and writes nothing.

Graph 1.2's pair test (``network_rotation_pairs``) belongs to risk model v2 and is shown
only when the app runs on v2.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.explore.search import SUBSECTOR_NAMES
from app.models import Company, Dataset, Institution, RedFlag, RiskScore, Tender


def groups(
    db: Session,
    version: str | None,
    *,
    company_id: int | None = None,
    institution_id: int | None = None,
    tender_id: int | None = None,
) -> list[dict]:
    """Flagged turn-taking groups of a v3 run, strongest first.

    ``company_id`` keeps groups the company belongs to, ``institution_id`` groups at that
    buyer, ``tender_id`` the group whose win this tender is.
    """
    if version is None:
        return []
    q = (
        select(RedFlag, Tender.institution_id, Tender.source_tender_id, RiskScore.subsector_code)
        .join(Tender, Tender.id == RedFlag.tender_id)
        .outerjoin(
            RiskScore,
            (RiskScore.tender_id == Tender.id) & (RiskScore.model_version == version),
        )
        .where(
            Tender.dataset == Dataset.demo,
            RedFlag.model_version == version,
            RedFlag.flag_code == "bid_rotation",
            RedFlag.triggered.is_(True),
        )
        .order_by(Tender.announced_on, Tender.id)
    )
    if institution_id is not None:
        q = q.where(Tender.institution_id == institution_id)
    found: dict[tuple, dict] = {}
    for flag, iid, key, sub in db.execute(q).all():
        ev = flag.evidence or {}
        members = tuple(int(c) for c in ev.get("members") or [])
        if not members:
            continue
        k = (iid, sub, members)
        g = found.get(k)
        if g is None:
            g = found[k] = {
                "institution_id": iid,
                "subsector": sub,
                "members": members,
                "turns": [int(x) for x in ev.get("turns") or []],
                "changes": ev.get("changes"),
                "alternation": ev.get("alternation"),
                "group_share": ev.get("group_share"),
                "cover_bids": int(ev.get("cover_bids") or 0),
                "cell_tenders": ev.get("cell_tenders"),
                "p_turns": ev.get("p_turns"),
                "p_adjusted": ev.get("p_adjusted"),
                "strength": float(ev.get("strength") or 0.0),
                "tenders": [],
            }
        g["tenders"].append({"id": flag.tender_id, "key": key})
    rows = list(found.values())
    if company_id is not None:
        rows = [g for g in rows if company_id in g["members"]]
    if tender_id is not None:
        rows = [g for g in rows if any(t["id"] == tender_id for t in g["tenders"])]
    ids = {c for g in rows for c in g["members"]}
    names = (
        dict(db.execute(select(Company.id, Company.name).where(Company.id.in_(ids))).all())
        if ids
        else {}
    )
    iids = {g["institution_id"] for g in rows if g["institution_id"] is not None}
    inst = (
        dict(
            db.execute(
                select(Institution.id, Institution.name).where(Institution.id.in_(iids))
            ).all()
        )
        if iids
        else {}
    )
    out = []
    for g in rows:
        turns = g.pop("turns")
        members = g.pop("members")
        iid = g.pop("institution_id")
        sub = g.pop("subsector")
        out.append(
            {
                "id": f"{iid}-{sub}-{'-'.join(str(c) for c in members)}",
                "institution": {"id": iid, "name": inst.get(iid)},
                "subsector": {"code": sub, "name": SUBSECTOR_NAMES.get(sub, sub)},
                "members": [
                    {
                        "id": c,
                        "name": names.get(c),
                        "turns": turns[i] if i < len(turns) else None,
                    }
                    for i, c in enumerate(members)
                ],
                **g,
            }
        )
    out.sort(key=lambda g: (-g["strength"], g["p_adjusted"] or 1.0, g["id"]))
    return out
