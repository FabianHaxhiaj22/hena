"""Run the risk model on the tenders in the database and store the results.

    python -m app.risk.run [--model v2|v1|v3] [--export /data/scores/<file>.json]

v2 is this command's default (unchanged, so the frozen benchmark steps keep working); v3,
stored next to v2, is the app's model once a v3 run exists (``app.explore.levels``); v1 is
kept unchanged so its frozen version can still be run for comparison. Writes, for every
synthetic tender:
* subsector_labels (label_source="rule"; v1 and v2 only, v3 uses the same rules)
* red_flags (every indicator of the model, triggered or not, with observed value,
  threshold and, for v2 and v3, the evidence and strength)
* risk_scores (score 0–100, components, SHAP-based reasons)

A v1 or v2 run replaces every earlier v1/v2 result and keeps v3's; a v3 run replaces only
earlier v3 results. The optional export holds only tender keys and model outputs, for
freezing and later blind evaluation.
"""

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import session_factory
from app.graph.run import load_owners
from app.models import (
    Appeal,
    Bid,
    Dataset,
    LabelSource,
    RedFlag,
    RiskScore,
    SubsectorLabel,
    Tender,
)
from app.risk.config import RiskConfig
from app.risk.flags import FLAGS
from app.risk.score import score
from app.risk.subsector import classify
from app.risk.v2.config import INDICATORS, RiskConfigV2
from app.risk.v2.score import score as score_v2
from app.risk.v3.config import MODEL_CODE_VERSION as V3_CODE
from app.risk.v3.config import RiskConfigV3
from app.risk.v3.score import score as score_v3

DATASET = Dataset.demo  # the synthetic dataset


def load_frames(db: Session) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows = db.execute(
        select(
            Tender.id,
            Tender.source_tender_id,
            Tender.institution_id,
            Tender.title,
            Tender.cpv_code,
            Tender.procedure_type,
            Tender.num_bidders,
            Tender.winning_bid,
            Tender.ceiling_value,
            Tender.announced_on,
            Tender.submission_deadline,
            Tender.winner_company_id,
        ).where(Tender.dataset == DATASET)
    ).all()
    df = pd.DataFrame(
        rows,
        columns=[
            "tender_id",
            "key",
            "institution_id",
            "title",
            "cpv",
            "procedure_type",
            "num_bidders",
            "winning_bid",
            "ceiling",
            "announced_on",
            "deadline",
            "winner_id",
        ],
    )
    for c in ("winning_bid", "ceiling"):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
    df["num_bidders"] = pd.to_numeric(df["num_bidders"], errors="coerce")
    df["procedure_type"] = df["procedure_type"].fillna("unknown")
    rule = [classify(t, c) for t, c in zip(df["title"], df["cpv"], strict=True)]
    df["subsector"] = [r[0] for r in rule]
    df["subsector_rule"] = [r[1] for r in rule]

    arows = db.execute(
        select(
            Appeal.tender_id,
            Appeal.institution_id,
            Appeal.decided_on,
            Appeal.upheld,
            Appeal.complainant_company_id,
        ).where(Appeal.dataset == DATASET)
    ).all()
    appeals = pd.DataFrame(
        arows, columns=["tender_id", "institution_id", "decided_on", "upheld", "complainant_id"]
    )
    return df, appeals


def load_bids(db: Session) -> pd.DataFrame:
    rows = db.execute(
        select(Bid.tender_id, Bid.company_id)
        .join(Tender, Tender.id == Bid.tender_id)
        .where(Tender.dataset == DATASET)
    ).all()
    return pd.DataFrame(rows, columns=["tender_id", "company_id"])


def _num(v) -> float | None:
    return None if v is None or pd.isna(v) else float(v)


Config = RiskConfig | RiskConfigV2 | RiskConfigV3
V3_ROWS = f"{V3_CODE}-%"


def _codes(cfg: Config) -> list[str]:
    return INDICATORS if isinstance(cfg, RiskConfigV2 | RiskConfigV3) else FLAGS


def store(db: Session, result: pd.DataFrame, cfg: Config) -> None:
    version = cfg.version
    graded = isinstance(cfg, RiskConfigV2 | RiskConfigV3)
    v3 = isinstance(cfg, RiskConfigV3)
    codes = _codes(cfg)
    ids = select(Tender.id).where(Tender.dataset == DATASET)
    for table in (RedFlag, RiskScore):
        own = table.model_version.like(V3_ROWS)
        db.execute(delete(table).where(table.tender_id.in_(ids), own if v3 else ~own))
    if not v3:
        db.execute(
            delete(SubsectorLabel).where(
                SubsectorLabel.tender_id.in_(ids), SubsectorLabel.label_source == LabelSource.rule
            )
        )
    for r in result.itertuples(index=False):
        tid = int(r.tender_id)
        if not v3:
            db.add(
                SubsectorLabel(
                    tender_id=tid,
                    subsector_code=r.subsector,
                    label_source=LabelSource.rule,
                    model_version=version,
                )
            )
        for f in codes:
            value = getattr(r, f)
            evidence = None
            if graded:
                ev = getattr(r, f"{f}_ev")
                evidence = {"strength": round(float(value), 4), **(ev or {})}
            db.add(
                RedFlag(
                    tender_id=tid,
                    flag_code=f,
                    triggered=bool(value > 0) if graded else bool(value),
                    observed_value=_num(getattr(r, f"{f}_obs")),
                    threshold=_num(getattr(r, f"{f}_thr")),
                    evidence=evidence,
                    model_version=version,
                )
            )
        db.add(
            RiskScore(
                tender_id=tid,
                subsector_code=r.subsector,
                score=float(r.score),
                rule_component=float(r.rule_component),
                anomaly_component=float(r.anomaly_component),
                reasons=r.reasons,
                model_version=version,
            )
        )
    db.commit()


def export(result: pd.DataFrame, cfg: Config, path: Path) -> str:
    codes = _codes(cfg)
    payload = {
        "model_version": cfg.version,
        "config": cfg.as_dict(),
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M"),
        "scores": [
            {
                "tender": r.key,
                "subsector": r.subsector,
                "score": float(r.score),
                "raw_score": round(float(r.raw_score), 6),
                "rule_component": round(float(r.rule_component), 6),
                "anomaly_component": round(float(r.anomaly_component), 6),
                "flags": [f for f in codes if bool(getattr(r, f))],
            }
            for r in result.sort_values("key").itertuples(index=False)
        ],
    }
    body = json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def run(db: Session, cfg: Config | None = None) -> pd.DataFrame:
    cfg = cfg or RiskConfigV2()
    df, appeals = load_frames(db)
    if df.empty:
        raise SystemExit("No synthetic tenders in the database. Load them first.")
    if isinstance(cfg, RiskConfigV3):
        result = score_v3(df, appeals, load_bids(db), load_owners(db), cfg)
    elif isinstance(cfg, RiskConfigV2):
        result = score_v2(df, appeals, load_bids(db), load_owners(db), cfg)
    else:
        result = score(df, appeals[["tender_id", "institution_id", "decided_on", "upheld"]], cfg)
    store(db, result, cfg)
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description="Run the Hëna risk model.")
    ap.add_argument("--model", choices=["v2", "v1", "v3"], default="v2", help="default: v2")
    ap.add_argument("--export", type=Path, help="write model outputs (JSON) for freezing")
    args = ap.parse_args()
    cfg = {"v1": RiskConfig, "v2": RiskConfigV2, "v3": RiskConfigV3}[args.model]()
    with session_factory()() as db:
        result = run(db, cfg)
    print(f"model {cfg.version}: scored {len(result)} tenders")
    print("indicators triggered:", {f: int((result[f] > 0).sum()) for f in _codes(cfg)})
    if args.export:
        digest = export(result, cfg, args.export)
        print(f"exported {args.export} sha256={digest}")


if __name__ == "__main__":
    main()
