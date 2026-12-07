"""The eleven indicators of one tender, with their evidence in plain Albanian.

Risk models v2 and v3 use the same eleven indicator codes; v3 judges bid rotation with
graph 1.3 (a small group taking turns) and groups the indicators into families.
Everything comes from the stored ``red_flags`` rows of the run shown (observed value,
threshold, evidence dict). Company ids in the evidence are turned into names; owner keys
are never part of the evidence and never shown.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.explore.levels import V3_PREFIX
from app.models import Company, RedFlag, Tender
from app.risk.v2.config import INDICATORS, RiskConfigV2
from app.risk.v2.indicators import LABELS_SQ
from app.risk.v3.config import FAMILY_OF, RiskConfigV3
from app.risk.v3.indicators import LABELS_SQ as LABELS_SQ_V3

FLAG_LABELS: dict[str, str] = {code: LABELS_SQ[code] for code in INDICATORS}
FLAG_LABELS_V3: dict[str, str] = {code: LABELS_SQ_V3[code] for code in INDICATORS}


def is_v3(version: str | None) -> bool:
    return bool(version) and version.startswith(V3_PREFIX)


def flag_labels(version: str | None) -> dict[str, str]:
    """The indicator labels of the model that stored ``version``."""
    return FLAG_LABELS_V3 if is_v3(version) else FLAG_LABELS


# Which part of the data each indicator looks at, for grouping on the page.
FLAG_GROUPS: dict[str, str] = {
    "single_bidder": "tender",
    "high_bid_ratio": "tender",
    "short_deadline": "tender",
    "non_open_procedure": "tender",
    "split_purchase": "tender",
    "upheld_appeal_institution": "ankesa",
    "upheld_appeal_same_winner": "ankesa",
    "repeat_winner": "rrjeti",
    "bid_rotation": "rrjeti",
    "shared_owner_cobid": "rrjeti",
    "buyer_concentration": "rrjeti",
}


def num(x: float | None, decimals: int = 0) -> str:
    """Albanian number: 1 234,5."""
    if x is None:
        return "—"
    s = f"{x:,.{decimals}f}"
    return s.replace(",", " ").replace(".", ",")


def pct(x: float | None, decimals: int = 0) -> str:
    return "—" if x is None else f"{num(x * 100, decimals)}%"


def weights(version: str | None) -> dict[str, float] | None:
    """Indicator weights, only when the stored version is the one in the code."""
    cfg = RiskConfigV3() if is_v3(version) else RiskConfigV2()
    return dict(cfg.weights) if version == cfg.version else None


def describe(
    code: str,
    observed: float | None,
    threshold: float | None,
    ev: dict | None,
    tender: Tender,
    names: dict[int, str],
) -> str | None:
    """One sentence of evidence for a fired indicator (None when it did not fire)."""
    ev = ev or {}
    flags = RiskConfigV2().flags
    if code == "single_bidder":
        return f"{num(observed)} ofertë e paraqitur (fiton kur ka ≤ {num(threshold)})."
    if code == "high_bid_ratio":
        return (
            f"Oferta fituese është {pct(observed, 1)} e fondit limit (pragu: ≥ {pct(threshold)})."
        )
    if code == "short_deadline":
        return (
            f"{num(observed)} ditë për ofertim; pragu për këtë procedurë është "
            f"< {num(threshold, 1)} ditë (gjysma e afatit mesatar)."
        )
    if code == "non_open_procedure":
        return f"Procedura: {tender.procedure_type_raw or tender.procedure_type}."
    if code == "split_purchase":
        return (
            f"{num(observed)} blerje me vlerë të vogël, pak nën pragun e "
            f"{num(flags.small_value_threshold)} lekëve, te i njëjti institucion dhe nënsektor "
            f"brenda ±{flags.split_window_days} ditëve (pragu: ≥ {num(threshold)})."
        )
    if code == "upheld_appeal_institution":
        return (
            f"{num(observed)} ankesë e pranuar nga KPP për këtë institucion në vitin para tenderit."
        )
    if code == "repeat_winner" and ev:
        return (
            f"Fituesi ka fituar {ev['wins']} nga {ev['cell_tenders']} tenderë "
            f"({pct(ev['share'])}) të këtij institucioni në këtë nënsektor; sinjali fillon "
            f"mbi {pct(threshold)}."
        )
    if code == "upheld_appeal_same_winner":
        return (
            f"{num(observed)} ankesë e pranuar nga KPP për këtë tender, por kontrata nuk "
            "shkoi te ankuesi."
        )
    if code == "bid_rotation" and ev and "members" in ev:
        # v3, graph 1.3: a small group taking turns at this buyer in this market.
        others = [names.get(c, "një kompani tjetër") for c in ev.get("partner_ids") or []]
        turns = ev.get("turns") or []
        text = (
            f"Fituesi dhe {' dhe '.join(others) or 'një kompani tjetër'} fitojnë me radhë te "
            f"ky institucion (radhë: {' + '.join(str(x) for x in turns)}, "
            f"{ev.get('changes')} ndërrime fituesi, p e korrigjuar = "
            f"{num(ev.get('p_adjusted'), 3)}"
        )
        if ev.get("cover_bids"):
            text += f", {ev['cover_bids']} oferta mbuluese"
        return text + ")."
    if code == "bid_rotation" and ev:
        partner = names.get(ev.get("partner_id"), "një kompani tjetër")
        wins = ev.get("wins") or []
        text = (
            f"Fituesi dhe {partner} fitojnë me radhë te ky institucion "
            f"(radhitje {pct(ev.get('alternation'))}, p = {num(ev.get('p_chance'), 3)}"
        )
        if len(wins) == 2:
            text += f", {wins[0]} + {wins[1]} fitore"
        if ev.get("cover_bids"):
            text += f", {ev['cover_bids']} oferta mbuluese"
        return text + ")."
    if code == "shared_owner_cobid" and ev:
        pairs = [f"{names.get(a, '?')} dhe {names.get(b, '?')}" for a, b in ev.get("pairs") or []]
        return "Ofertuan bashkë kompani me pronar të përbashkët: " + "; ".join(pairs) + "."
    if code == "buyer_concentration" and ev:
        return (
            f"HHI i institucionit {num(ev.get('hhi'), 2)} (i normalizuar "
            f"{num(ev.get('hhi_normalised'), 2)}) mbi {ev.get('n_tenders')} tenderë; fituesi "
            f"është furnitori nr. {ev.get('winner_rank')} sipas vlerës (pragu: "
            f"{num(threshold, 2)})."
        )
    return None


def evidence_company_ids(rows: list[RedFlag]) -> set[int]:
    ids: set[int] = set()
    for r in rows:
        ev = r.evidence or {}
        if r.flag_code == "bid_rotation" and ev.get("partner_id") is not None:
            ids.add(int(ev["partner_id"]))
        if r.flag_code == "bid_rotation":
            ids.update(int(x) for x in ev.get("partner_ids") or [])
        if r.flag_code == "shared_owner_cobid":
            for pair in ev.get("pairs") or []:
                ids.update(int(x) for x in pair)
    return ids


def tender_flags(db: Session, tender: Tender, version: str) -> list[dict]:
    rows = db.scalars(
        select(RedFlag).where(RedFlag.tender_id == tender.id, RedFlag.model_version == version)
    ).all()
    by_code = {r.flag_code: r for r in rows}
    ids = evidence_company_ids(rows)
    names = (
        dict(db.execute(select(Company.id, Company.name).where(Company.id.in_(ids))).all())
        if ids
        else {}
    )
    w = weights(version) or {}
    labels = flag_labels(version)
    v3 = is_v3(version)
    out = []
    for code in INDICATORS:
        r = by_code.get(code)
        if r is None:
            continue
        ev = r.evidence or {}
        strength = float(ev.get("strength", 1.0 if r.triggered else 0.0))
        out.append(
            {
                "code": code,
                "label": labels[code],
                "group": FLAG_GROUPS[code],
                "family": FAMILY_OF[code] if v3 else None,
                "triggered": bool(r.triggered),
                "strength": round(strength, 4),
                "weight": w.get(code),
                "observed": r.observed_value,
                "threshold": r.threshold,
                "evidence": describe(code, r.observed_value, r.threshold, ev, tender, names)
                if r.triggered
                else None,
            }
        )
    return out
