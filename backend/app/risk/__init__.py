"""Hëna risk model: red flags + Isolation Forest -> 0–100 score with SHAP-based reasons.

Run on the data in the database (the synthetic dataset):

    python -m app.risk.run --export /data/scores/scores.json

See docs/explainers/risk-model.md.
"""
