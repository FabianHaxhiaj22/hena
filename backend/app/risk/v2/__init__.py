"""Hëna risk model v2: v1's red flags, graded repeat-winner evidence, a tender-level
"upheld appeal, same winner" flag and three network signals (bid rotation, shared-owner
co-bidding, buyer concentration), combined by noisy-OR, with the Isolation Forest as a
small secondary signal (10%) and SHAP-based reasons.

    python -m app.risk.run --model v2 --export /data/scores/<file>.json

v1 (app/risk/*.py) is untouched, so the frozen v1 can still be run for comparison.
See docs/explainers/risk-model.md.
"""
