"""Load the synthetic criteria documents and analyse them.

    python -m app.documents.run load /data/synthetic/documents_v3.1.json
    python -m app.documents.run analyze [--mode auto|rules|llm] [--workers 4]
                                        [--export /data/scores/<file>.json]
    python -m app.documents.run retry /data/scores/<llm export>.json [--workers 1]

``load`` replaces the synthetic documents (and their analyses). It refuses the document
truth file. ``analyze`` writes one document_analyses row per document and mode (an
earlier result of the same mode is replaced, the other mode's is kept) and one ai_runs
row with a summary. The export holds only document keys and extracted values, for
freezing and later evaluation outside the backend.
"""

import argparse
import hashlib
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import session_factory
from app.documents.analyze import Analysis, analyze_text, unit_price
from app.llm.client import get_client, llm_status
from app.models import AiRun, Dataset, DocumentAnalysis, Tender, TenderDocument

DATASET = Dataset.demo
KIND = "document_analysis"


def load(db: Session, data: dict) -> int:
    docs = data.get("documents")
    if not isinstance(docs, list) or "warning" in data:
        raise ValueError("This looks like the document truth file, not the documents.")
    tenders = dict(
        db.execute(
            select(Tender.source_tender_id, Tender.id).where(Tender.dataset == DATASET)
        ).all()
    )
    ids = select(TenderDocument.id).join(Tender).where(Tender.dataset == DATASET)
    db.execute(delete(DocumentAnalysis).where(DocumentAnalysis.document_id.in_(ids)))
    db.execute(
        delete(TenderDocument).where(
            TenderDocument.tender_id.in_(select(Tender.id).where(Tender.dataset == DATASET))
        )
    )
    n = 0
    for d in docs:
        tid = tenders.get(d["tender"])
        if tid is None:
            raise ValueError(f"{d['key']}: tender {d['tender']} is not in the loaded dataset")
        title = d["text"].splitlines()[1] if "\n" in d["text"] else None
        db.add(
            TenderDocument(
                tender_id=tid,
                doc_key=d["key"],
                kind=d.get("kind", "kriteret"),
                title=title,
                text=d["text"],
                source="synthetic",
            )
        )
        n += 1
    db.commit()
    return n


def _requirements(a: Analysis) -> list[dict]:
    return [
        {"text": r.text, "brand": r.brand, "reason": r.reason}
        for r in a.extraction.tailored_requirements
    ]


def analyze(db: Session, mode: str = "auto", workers: int = 4, limit: int | None = None) -> dict:
    rows = db.execute(
        select(TenderDocument, Tender.winning_bid)
        .join(Tender, Tender.id == TenderDocument.tender_id)
        .where(Tender.dataset == DATASET)
        .order_by(TenderDocument.doc_key)
    ).all()
    if limit:
        rows = rows[:limit]
    client = get_client() if mode != "rules" else None
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        results = list(pool.map(lambda r: analyze_text(r[0].text, mode, client), rows))
    stored_mode = "rules" if mode == "rules" or client is None else "llm"
    doc_ids = [doc.id for doc, _ in rows]
    # "rules" and "llm" replace only their own rows, so both can be compared side by side;
    # "auto" with a key may store LLM rows and rule fallbacks, so it replaces both.
    replace = {stored_mode} if mode != "auto" or stored_mode == "rules" else {"llm", "rules"}
    db.execute(
        delete(DocumentAnalysis).where(
            DocumentAnalysis.document_id.in_(doc_ids), DocumentAnalysis.mode.in_(replace)
        )
    )
    exported = _store(db, rows, results)
    status = llm_status()
    summary = _summary(len(rows), mode, [x["mode"] for x in exported], results, status)
    versions = sorted({a.model_version for a in results})
    db.add(
        AiRun(
            dataset=DATASET,
            kind=KIND,
            mode=stored_mode,
            model_version=",".join(versions) or "none",
            config={"requested_mode": mode, "workers": workers},
            report=summary,
        )
    )
    db.commit()
    return {"summary": summary, "versions": versions, "analyses": exported}


def _summary(n: int, mode: str, modes: list[str], results: list[Analysis], status) -> dict:
    return {
        "documents": n,
        "requested_mode": mode,
        "modes": dict(Counter(modes)),
        "fallback_reasons": dict(Counter(a.fallback_reason for a in results if a.fallback_reason)),
        "with_quantity": sum(a.extraction.quantity is not None for a in results),
        "tailored": sum(a.extraction.tailored for a in results),
        "llm": status.as_dict(),
    }


def _store(db: Session, rows, results: list[Analysis]) -> list[dict]:
    exported = []
    for (doc, winning_bid), a in zip(rows, results, strict=True):
        ex = a.extraction
        price = unit_price(winning_bid, ex.quantity)
        reason = "; ".join([*([a.fallback_reason] if a.fallback_reason else []), *a.notes]) or None
        db.add(
            DocumentAnalysis(
                document_id=doc.id,
                tender_id=doc.tender_id,
                mode="llm" if a.mode == "none" else a.mode,
                provider=a.provider,
                llm_model=a.llm_model,
                model_version=a.model_version,
                item=ex.item,
                quantity=ex.quantity,
                unit=ex.unit,
                quantity_evidence=ex.quantity_evidence,
                unit_price=price,
                tailored=ex.tailored,
                tailored_requirements=_requirements(a),
                fallback_reason=reason,
            )
        )
        exported.append(
            {
                "document": doc.doc_key,
                "mode": a.mode,
                "item": ex.item,
                "quantity": ex.quantity,
                "unit": ex.unit,
                "unit_price": float(price) if price is not None else None,
                "tailored": ex.tailored,
                "brands": sorted({r.brand for r in ex.tailored_requirements if r.brand}),
                "tailored_texts": [r.text for r in ex.tailored_requirements],
                "fallback": a.fallback_reason,
            }
        )
    return exported


def retry_failed(db: Session, previous: dict, workers: int = 1) -> dict:
    """Re-run the LLM on the documents whose call failed in a previous ``--mode llm`` export
    (rate limits, timeouts), keep the others, and return the merged result.

    Same model and instructions; only the failed calls are repeated, so nothing is chosen by
    looking at results.
    """
    client = get_client()
    if client is None:
        raise SystemExit("No LLM is configured, nothing to retry.")
    failed = {a["document"] for a in previous["analyses"] if a["mode"] == "none"}
    rows = db.execute(
        select(TenderDocument, Tender.winning_bid)
        .join(Tender, Tender.id == TenderDocument.tender_id)
        .where(Tender.dataset == DATASET, TenderDocument.doc_key.in_(failed))
        .order_by(TenderDocument.doc_key)
    ).all()
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        results = list(pool.map(lambda r: analyze_text(r[0].text, "llm", client), rows))
    db.execute(
        delete(DocumentAnalysis).where(
            DocumentAnalysis.document_id.in_([doc.id for doc, _ in rows]),
            DocumentAnalysis.mode == "llm",
        )
    )
    new = {x["document"]: x for x in _store(db, rows, results)}
    merged = [new.get(a["document"], a) for a in previous["analyses"]]
    attempts = previous["summary"].get("attempts", 1) + 1
    summary = {
        **previous["summary"],
        "modes": dict(Counter(a["mode"] for a in merged)),
        "fallback_reasons": dict(Counter(a["fallback"] for a in merged if a["fallback"])),
        "with_quantity": sum(a["quantity"] is not None for a in merged),
        "tailored": sum(bool(a["tailored"]) for a in merged),
        "attempts": attempts,
        "retried": len(rows),
    }
    versions = sorted(set(previous["model_versions"]) | {a.model_version for a in results})
    db.add(
        AiRun(
            dataset=DATASET,
            kind=KIND,
            mode="llm",
            model_version=",".join(versions),
            config={"requested_mode": "llm", "retry_of_failed": len(rows), "workers": workers},
            report=summary,
        )
    )
    db.commit()
    return {"summary": summary, "versions": versions, "analyses": merged}


def export(result: dict, path: Path) -> str:
    payload = {
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M"),
        "model_versions": result["versions"],
        "summary": result["summary"],
        "analyses": sorted(result["analyses"], key=lambda a: a["document"]),
    }
    body = json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser(description="Load and analyse the synthetic tender documents.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    lp = sub.add_parser("load")
    lp.add_argument("path", type=Path)
    an = sub.add_parser("analyze")
    an.add_argument("--mode", choices=["auto", "rules", "llm"], default="auto")
    an.add_argument("--workers", type=int, default=4)
    an.add_argument("--limit", type=int)
    an.add_argument("--export", type=Path)
    rt = sub.add_parser("retry", help="repeat the failed LLM calls of an llm export")
    rt.add_argument("export", type=Path, help="the --mode llm export; rewritten in place")
    rt.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    with session_factory()() as db:
        if args.cmd == "load":
            data = json.loads(args.path.read_text(encoding="utf-8"))
            print(f"loaded {load(db, data)} documents")
            return
        if args.cmd == "retry":
            previous = json.loads(args.export.read_text(encoding="utf-8"))
            result = retry_failed(db, previous, args.workers)
        else:
            result = analyze(db, args.mode, args.workers, args.limit)
    print(json.dumps(result["summary"], ensure_ascii=False))
    if args.export:
        print(f"exported {args.export} sha256={export(result, args.export)}")


if __name__ == "__main__":
    main()
