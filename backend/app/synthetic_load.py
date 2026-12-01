"""Load the synthetic dataset (data/synthetic/dataset.json) into the database.

    python -m app.synthetic_load /data/synthetic/dataset.json

All rows go into the fictional dataset (Dataset.demo) and replace the previous
synthetic load. Only the dataset file is read. The benchmark answer key lives in a
separate folder that is not mounted into the backend container.
"""

import json
import re
import sys
import unicodedata
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import session_factory
from app.graph.run import clear as clear_graph
from app.models import (
    Appeal,
    Bid,
    Company,
    CompanyOwnerLink,
    Dataset,
    DocumentAnalysis,
    Institution,
    RedFlag,
    RiskScore,
    SubsectorLabel,
    Tender,
    TenderDocument,
    TenderExplanation,
    TenderLabel,
)

SYNTHETIC = Dataset.demo
SOURCE = "synthetic"


def _norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", name)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _d(v: str | None) -> date | None:
    return date.fromisoformat(v) if v else None


def _dt(v: str | None) -> datetime | None:
    return datetime.fromisoformat(v) if v else None


def _m(v: int | float | None) -> Decimal | None:
    return Decimal(str(v)) if v is not None else None


def clear(db: Session) -> None:
    clear_graph(db)  # the graph results point at these rows
    tender_ids = select(Tender.id).where(Tender.dataset == SYNTHETIC)
    # Explicit deletes: SQLite (tests) does not enforce ON DELETE CASCADE here.
    # Analysts' labels point at these tenders too: export them (Vlerësimet, CSV) before a
    # reload, since a new dataset has new tenders.
    for model in (
        TenderLabel,
        DocumentAnalysis,
        TenderExplanation,
        TenderDocument,
        RedFlag,
        RiskScore,
        SubsectorLabel,
        Bid,
    ):
        db.execute(delete(model).where(model.tender_id.in_(tender_ids)))
    db.execute(delete(Appeal).where(Appeal.dataset == SYNTHETIC))
    companies = select(Company.id).where(Company.dataset == SYNTHETIC)
    db.execute(delete(CompanyOwnerLink).where(CompanyOwnerLink.company_id.in_(companies)))
    db.execute(delete(Tender).where(Tender.dataset == SYNTHETIC))
    db.execute(delete(Company).where(Company.dataset == SYNTHETIC))
    db.execute(delete(Institution).where(Institution.dataset == SYNTHETIC))


def load(db: Session, data: dict) -> dict[str, int]:
    if "anomalies" in data or "subsector_truth" in data:
        raise ValueError("This looks like the benchmark answer key, not the dataset.")
    clear(db)
    inst = {}
    for i in data["institutions"]:
        obj = Institution(
            dataset=SYNTHETIC, name=i["name"], name_normalized=_norm(i["name"]), city=i.get("city")
        )
        db.add(obj)
        inst[i["key"]] = obj
    comp = {}
    for c in data["companies"]:
        obj = Company(
            dataset=SYNTHETIC, nipt=c["nipt"], name=c["name"], name_normalized=_norm(c["name"])
        )
        db.add(obj)
        comp[c["key"]] = obj
    db.flush()
    n_links = 0
    for c in data["companies"]:  # v2 only: anonymous owner codes such as "P-0047"
        for code in c.get("owners", []):
            db.add(CompanyOwnerLink(company_id=comp[c["key"]].id, owner_key=code, relation="owner"))
            n_links += 1

    tenders = {}
    n_bids = 0
    for t in data["tenders"]:
        obj = Tender(
            dataset=SYNTHETIC,
            source=SOURCE,
            source_tender_id=t["key"],
            title=t["title"],
            reference_number=t["reference"],
            institution_id=inst[t["institution"]].id,
            procedure_type=t["procedure_type"],
            procedure_type_raw=t["procedure_type_raw"],
            contract_type=t["contract_type"],
            status=t["status"],
            ceiling_value=_m(t["ceiling"]),
            winning_bid=_m(t["winning_bid"]),
            num_bidders=t["num_bidders"],
            winner_company_id=comp[t["winner"]].id,
            announced_on=_d(t["announced_on"]),
            submission_deadline=_dt(t["deadline"]),
            awarded_on=_d(t["awarded_on"]),
            contract_signed_on=_d(t["signed_on"]),
            cpv_code=t["cpv"],
        )
        for b in t["bids"]:
            obj.bids.append(
                Bid(
                    company_id=comp[b["company"]].id,
                    bid_value=_m(b["value"]),
                    rank=b["rank"],
                    is_winner=b["is_winner"],
                    is_disqualified=b["is_disqualified"],
                )
            )
            n_bids += 1
        db.add(obj)
        tenders[t["key"]] = obj
    db.flush()

    for a in data["appeals"]:
        db.add(
            Appeal(
                dataset=SYNTHETIC,
                source_ocid=a["key"],
                tender_id=tenders[a["tender"]].id,
                institution_id=inst[a["institution"]].id,
                complainant_company_id=comp[a["complainant"]].id,
                tender_reference=tenders[a["tender"]].reference_number,
                complaint_number=a["complaint_number"],
                filed_on=_d(a["filed_on"]),
                decided_on=_d(a["decided_on"]),
                decision_type=a["decision_type"],
                decision_raw=a["decision_raw"],
                upheld=a["upheld"],
            )
        )
    db.commit()
    return {
        "institutions": len(inst),
        "companies": len(comp),
        "tenders": len(tenders),
        "bids": n_bids,
        "appeals": len(data["appeals"]),
        "owner_links": n_links,
    }


def main(argv: list[str]) -> None:
    path = Path(argv[0] if argv else "/data/synthetic/dataset.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    with session_factory()() as db:
        counts = load(db, data)
    print("loaded synthetic dataset:", counts)


if __name__ == "__main__":
    main(sys.argv[1:])
