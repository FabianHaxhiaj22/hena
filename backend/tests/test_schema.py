"""Structural privacy/provenance guarantees of the schema."""

from app.db import Base

# Columns that would hold personal contact details or individual people's names.
FORBIDDEN_COLUMN_FRAGMENTS = (
    "email",
    "phone",
    "telefon",
    "address",
    "adresa",
    "owner_name",
    "person",
    "official",
    "first_name",
    "last_name",
)


def test_no_personal_data_columns():
    for table in Base.metadata.tables.values():
        for col in table.columns:
            for frag in FORBIDDEN_COLUMN_FRAGMENTS:
                assert frag not in col.name.lower(), f"{table.name}.{col.name}"


def test_real_tables_have_source_provenance():
    for name in ("tenders", "companies", "institutions", "appeals", "company_owner_links"):
        cols = Base.metadata.tables[name].columns
        assert "source_url" in cols, name
        assert "raw_document_id" in cols, name


def test_derived_values_store_evidence():
    cols = Base.metadata.tables["derived_values"].columns
    for c in ("method", "evidence_url", "evidence_page", "evidence_text"):
        assert c in cols


def test_sandbox_tables_are_gone():
    """The Sandbox design was replaced by the synthetic dataset (migration 0003)."""
    assert not {"sandbox_aliases", "sandbox_values"} & set(Base.metadata.tables)
    for table in Base.metadata.tables.values():
        assert "generator" not in {c.name for c in table.columns}, table.name
