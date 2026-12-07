"""Hëna risk model v3: v2's indicators with bid rotation judged by graph 1.3 (a small group
taking turns at one buyer), evidence grouped into families with corroboration across
families, and a score that combines the overall and the within-subsector ranking.

    python -m app.risk.run --model v3 --export /data/scores/<file>.json

v1 (app/risk/*.py) and v2 (app/risk/v2/) are untouched and stay reproducible; v3's scores
are stored next to v2's. See docs/explainers/risk-model.md, "Risk model v3".
"""
