"""Read-only views for the platform pages: search, tender, company, institution, dashboard.

Nothing here computes a risk score or a network signal. It reads what the frozen risk
model v2 (``app/risk/v2``) and the company graph (``app/graph``) stored, and puts it
together for the pages. Results are risk indicators, not proof.
"""
