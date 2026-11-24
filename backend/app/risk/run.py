"""Run the risk model on the tenders in the database and store the results.

    python -m app.risk.run [--export /data/scores/scores.json]

Writes, for every synthetic tender:
* subsector_labels (label_source="rule")
* red_flags (all seven flags, triggered or not, with observed value and threshold)
* risk_scores (score 0–100 within subsector, components, SHAP-based reasons)

Previous results are replaced. The optional export holds only tender keys and model
outputs, for freezing and later blind evaluation.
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
from app.models import (
    Appeal,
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
        select(Appeal.tender_id, Appeal.institution_id, Appeal.decided_on, Appeal.upheld).where(
            Appeal.dataset == DATASET
        )
    ).all()
    appeals = pd.DataFrame(arows, columns=["tender_id", "institution_id", "decided_on", "upheld"])
    return df, appeals


def _num(v) -> float | None:
    return None if v is None or pd.isna(v) else float(v)


def store(db: Session, result: pd.DataFrame, cfg: RiskConfig) -> None:
    version = cfg.version
    ids = select(Tender.id).where(Tender.dataset == DATASET)
    db.execute(delete(RedFlag).where(RedFlag.tender_id.in_(ids)))
    db.execute(delete(RiskScore).where(RiskScore.tender_id.in_(ids)))
    db.execute(
        delete(SubsectorLabel).where(
            SubsectorLabel.tender_id.in_(ids), SubsectorLabel.label_source == LabelSource.rule
        )
    )
    for r in result.itertuples(index=False):
        tid = int(r.tender_id)
        db.add(
            SubsectorLabel(
                tender_id=tid,
                subsector_code=r.subsector,
                label_source=LabelSource.rule,
                model_version=version,
            )
        )
        for f in FLAGS:
            db.add(
                RedFlag(
                    tender_id=tid,
                    flag_code=f,
                    triggered=bool(getattr(r, f)),
                    observed_value=_num(getattr(r, f"{f}_obs")),
                    threshold=_num(getattr(r, f"{f}_thr")),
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


def export(result: pd.DataFrame, cfg: RiskConfig, path: Path) -> str:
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
                "flags": [f for f in FLAGS if bool(getattr(r, f))],
            }
            for r in result.sort_values("key").itertuples(index=False)
        ],
    }
    body = json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def run(db: Session, cfg: RiskConfig | None = None) -> pd.DataFrame:
    cfg = cfg or RiskConfig()
    df, appeals = load_frames(db)
    if df.empty:
        raise SystemExit("No synthetic tenders in the database. Load them first.")
    result = score(df, appeals, cfg)
    store(db, result, cfg)
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description="Run the Hëna risk model.")
    ap.add_argument("--export", type=Path, help="write model outputs (JSON) for freezing")
    args = ap.parse_args()
    cfg = RiskConfig()
    with session_factory()() as db:
        result = run(db, cfg)
    print(f"model {cfg.version}: scored {len(result)} tenders")
    print("flags triggered:", {f: int(result[f].sum()) for f in FLAGS})
    if args.export:
        digest = export(result, cfg, args.export)
        print(f"exported {args.export} sha256={digest}")


if __name__ == "__main__":
    main()
