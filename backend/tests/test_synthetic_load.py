"""Loading the synthetic dataset into the database."""

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import session_factory
from app.models import Appeal, Bid, Company, Dataset, Institution, Tender
from app.synthetic_load import load

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, for `synthetic`
from synthetic.generate import generate  # noqa: E402


@pytest.fixture(scope="module")
def small():
    return generate("backend-test-seed", scale=0.02)


def _count(db, model) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


def test_load_counts_and_replace(small):
    dataset, _ = small
    with session_factory()() as db:
        counts = load(db, dataset)
        assert counts["tenders"] == len(dataset["tenders"])
        assert _count(db, Tender) == counts["tenders"]
        assert _count(db, Bid) == counts["bids"]
        assert _count(db, Appeal) == counts["appeals"]
        # Loading again replaces the synthetic data instead of duplicating it.
        load(db, dataset)
        assert _count(db, Tender) == counts["tenders"]
        assert _count(db, Company) == counts["companies"]
        assert _count(db, Institution) == counts["institutions"]
        t = db.scalar(select(Tender).limit(1))
        assert t.dataset == Dataset.demo and t.source == "synthetic"
        assert t.winning_bid <= t.ceiling_value


def test_refuses_the_answer_key(small):
    _, answer_key = small
    with session_factory()() as db, pytest.raises(ValueError, match="answer key"):
        load(db, answer_key)


def test_dashboard_counts_synthetic_data(small, admin_client: TestClient):
    dataset, _ = small
    with session_factory()() as db:
        load(db, dataset)
    overview = admin_client.get("/api/stats/overview").json()
    assert overview["tenders"] == len(dataset["tenders"])
    assert overview["institutions"] == len(dataset["institutions"])
