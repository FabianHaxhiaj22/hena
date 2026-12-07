"""Analysts' labels: store them, compare them with the model, pick what to review next.

Read-only towards the model: this module reads ``risk_scores`` of the app's frozen model
version (v3 when stored, otherwise v2) and never writes to ``risk_scores`` or
``red_flags``. Labels are kept for a future model.
"""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.explore.levels import HIGH, LEVELS, level
from app.explore.search import TenderFilters, base_query, fired_flags, item
from app.feedback.stats import (
    CATEGORIES,
    auc,
    consensus,
    kappa_words,
    mean_kappa,
    pairwise_agreement,
)
from app.models import Dataset, FeedbackLabel, RiskScore, Tender, TenderLabel, User

LABEL_TEXT = {
    FeedbackLabel.confirmed.value: "E konfirmuar si e dyshimtë",
    FeedbackLabel.false_alarm.value: "Alarm i rremë",
    FeedbackLabel.unclear.value: "E paqartë",
}
TOP_K = (50, 200)
NEXT_LIMIT_MAX = 50
# A tender with this many labels already has its agreement data; send analysts elsewhere.
ENOUGH_LABELS = 2


def _name(u: User) -> str:
    return u.display_name or u.username


def _score(db: Session, version: str | None, tender_id: int) -> float | None:
    if version is None:
        return None
    return db.scalar(
        select(RiskScore.score).where(
            RiskScore.tender_id == tender_id, RiskScore.model_version == version
        )
    )


def _label_out(lab: TenderLabel, user: User) -> dict:
    return {
        "user": {"id": user.id, "name": _name(user)},
        "label": lab.label.value,
        "note": lab.note,
        "model_version": lab.model_version,
        "score_at_label": None if lab.score_at_label is None else round(lab.score_at_label, 1),
        "created_at": lab.created_at,
        "updated_at": lab.updated_at,
    }


def tender_labels(db: Session, tender_id: int, me: User) -> dict:
    rows = db.execute(
        select(TenderLabel, User)
        .join(User, User.id == TenderLabel.user_id)
        .where(TenderLabel.tender_id == tender_id)
        .order_by(TenderLabel.updated_at.desc(), TenderLabel.id.desc())
    ).all()
    mine = next((_label_out(lab, u) for lab, u in rows if u.id == me.id), None)
    others = [_label_out(lab, u) for lab, u in rows if u.id != me.id]
    return {"tender_id": tender_id, "mine": mine, "others": others}


def save_label(
    db: Session,
    tender: Tender,
    me: User,
    label: FeedbackLabel,
    note: str | None,
    version: str | None,
) -> None:
    """Create or replace the user's own label. Records the score the analyst saw."""
    lab = db.scalar(
        select(TenderLabel).where(TenderLabel.tender_id == tender.id, TenderLabel.user_id == me.id)
    )
    score = _score(db, version, tender.id)
    if lab is None:
        lab = TenderLabel(tender_id=tender.id, user_id=me.id)
        db.add(lab)
    else:
        lab.updated_at = datetime.now(UTC)
    lab.label = label
    lab.note = note
    lab.model_version = version
    lab.score_at_label = score
    db.commit()


def delete_label(db: Session, tender_id: int, me: User) -> bool:
    lab = db.scalar(
        select(TenderLabel).where(TenderLabel.tender_id == tender_id, TenderLabel.user_id == me.id)
    )
    if lab is None:
        return False
    db.delete(lab)
    db.commit()
    return True


# ------------------------------------------------------------------ summary


def _counts(values) -> dict[str, int]:
    out = dict.fromkeys(CATEGORIES, 0)
    for v in values:
        out[v] += 1
    return out


def summary(db: Session, version: str | None) -> dict:
    rows = db.execute(
        select(TenderLabel.tender_id, TenderLabel.user_id, TenderLabel.label)
        .join(Tender, Tender.id == TenderLabel.tender_id)
        .where(Tender.dataset == Dataset.demo)
    ).all()
    by_tender: dict[int, dict[int, str]] = {}
    for tid, uid, lab in rows:
        by_tender.setdefault(tid, {})[uid] = lab.value
    user_ids = {uid for _, uid, _ in rows}
    users = (
        {u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids)))} if user_ids else {}
    )
    agreed = {tid: consensus(labels.values()) for tid, labels in by_tender.items()}

    # The model's ranking: the order of the Tenderët list (score, then key).
    ranking = (
        db.execute(
            select(RiskScore.tender_id, RiskScore.score)
            .join(Tender, Tender.id == RiskScore.tender_id)
            .where(RiskScore.model_version == version, Tender.dataset == Dataset.demo)
            .order_by(RiskScore.score.desc(), Tender.source_tender_id)
        ).all()
        if version
        else []
    )
    score = {tid: s for tid, s in ranking}
    rank = {tid: i for i, (tid, _) in enumerate(ranking, start=1)}

    def block(tids) -> dict:
        c = _counts(agreed[t] for t in tids)
        return {"labelled": len(tids), **c}

    by_level = []
    for code, text, _ in LEVELS:
        tids = [t for t in agreed if level(score.get(t)) == code]
        by_level.append({"code": code, "label": text, **block(tids)})
    top = [
        {"k": k, **block([t for t in agreed if rank.get(t, k + 1) <= k])}
        for k in TOP_K
        if len(ranking) >= k
    ]
    pos = [score[t] for t, lab in agreed.items() if lab == "confirmed" and t in score]
    neg = [score[t] for t, lab in agreed.items() if lab == "false_alarm" and t in score]

    pairs = pairwise_agreement(by_tender)
    k = mean_kappa(pairs)
    n_raters_in_pairs = len({r["a"] for r in pairs} | {r["b"] for r in pairs})
    per_user = _counts_by_user(rows)

    def ref(uid: int) -> dict:
        u = users.get(uid)
        return {"id": uid, "name": _name(u) if u else f"#{uid}"}

    return {
        "model_version": version,
        "totals": {
            "labels": len(rows),
            "tenders": len(by_tender),
            "labelers": len(user_ids),
            "by_label": _counts(lab.value for _, _, lab in rows),
            "by_consensus": _counts(agreed.values()),
            "scored_tenders": len(ranking),
        },
        "labelers": [
            {**ref(uid), "labels": n}
            for uid, n in sorted(per_user.items(), key=lambda x: (-x[1], ref(x[0])["name"]))
        ],
        "by_level": by_level,
        "top": top,
        "separation": {
            "auc": None if auc(pos, neg) is None else round(auc(pos, neg), 3),
            "n_confirmed": len(pos),
            "n_false_alarm": len(neg),
            "mean_confirmed": round(sum(pos) / len(pos), 1) if pos else None,
            "mean_false_alarm": round(sum(neg) / len(neg), 1) if neg else None,
        },
        "agreement": {
            "tenders_multi": sum(1 for labels in by_tender.values() if len(labels) >= 2),
            "kappa": None if k is None else round(k, 3),
            "words": kappa_words(k),
            "method": None if not pairs else ("cohen" if n_raters_in_pairs == 2 else "light"),
            "pairs": [
                {
                    "a": ref(r["a"]),
                    "b": ref(r["b"]),
                    "n": r["n"],
                    "observed": round(r["observed"], 3),
                    "kappa": None if r["kappa"] is None else round(r["kappa"], 3),
                    "words": kappa_words(r["kappa"]),
                    "few": r["few"],
                }
                for r in pairs
            ],
        },
    }


def _counts_by_user(rows) -> dict[int, int]:
    out: dict[int, int] = {}
    for _, uid, _ in rows:
        out[uid] = out.get(uid, 0) + 1
    return out


# ------------------------------------------------------------------ active learning


def next_to_review(db: Session, version: str | None, me: User, limit: int) -> list[dict]:
    """Uncertainty sampling: tenders closest to the "i lartë" threshold (score 90), where
    the model's high / not-high decision is least firm, that this user has not labelled
    yet and that do not already have enough labels."""
    if version is None:
        return []
    mine = select(TenderLabel.tender_id).where(TenderLabel.user_id == me.id)
    n_labels = (
        select(func.count())
        .select_from(TenderLabel)
        .where(TenderLabel.tender_id == Tender.id)
        .scalar_subquery()
    )
    distance = func.abs(RiskScore.score - HIGH)
    q = (
        base_query(version, TenderFilters())
        .add_columns(n_labels.label("n_labels"))
        .where(RiskScore.score.is_not(None), Tender.id.not_in(mine), n_labels < ENOUGH_LABELS)
        .order_by(distance, Tender.source_tender_id)
        .limit(limit)
    )
    rows = db.execute(q).all()
    flags = fired_flags(db, version, [r[0].id for r in rows])
    out = []
    for r in rows:
        d = item(r, flags.get(r[0].id, []))
        d["distance"] = round(abs(r.score - HIGH), 1)
        d["side"] = "mbi" if r.score >= HIGH else "nen"
        d["n_labels"] = int(r.n_labels or 0)
        out.append(d)
    return out


# ------------------------------------------------------------------ export


def export_rows(db: Session, version: str | None) -> list[dict]:
    rows = db.execute(
        select(TenderLabel, Tender, User, RiskScore.score)
        .join(Tender, Tender.id == TenderLabel.tender_id)
        .join(User, User.id == TenderLabel.user_id)
        .outerjoin(
            RiskScore,
            (RiskScore.tender_id == Tender.id) & (RiskScore.model_version == version),
        )
        .where(Tender.dataset == Dataset.demo)
        .order_by(Tender.source_tender_id, User.username)
    ).all()
    return [
        {
            "tender_key": t.source_tender_id,
            "title": t.title,
            "label": lab.label.value,
            "label_text": LABEL_TEXT[lab.label.value],
            "note": lab.note,
            "user": u.username,
            "model_version": lab.model_version,
            "score_at_label": lab.score_at_label,
            "score_now": score,
            "level_now": level(score),
            "created_at": lab.created_at,
            "updated_at": lab.updated_at,
        }
        for lab, t, u, score in rows
    ]
