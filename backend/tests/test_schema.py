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


def test_simulated_values_are_isolated():
    """Simulated values may only live in sandbox_values, never in real tables."""
    for name, table in Base.metadata.tables.items():
        if name == "sandbox_values":
            continue
        assert "simulated" not in {c.name for c in table.columns}
        assert "generator" not in {c.name for c in table.columns}, name
