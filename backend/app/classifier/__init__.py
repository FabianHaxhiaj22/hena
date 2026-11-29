"""Subsector classifier from tender titles (Phase 3.3): TF-IDF + logistic regression.

The keyword rules in app/risk/subsector.py stay the risk model's subsector (frozen v2 is
not changed). The classifier is a second opinion, stored as subsector_labels with
label_source="model", and is evaluated against the rules on held-out title templates.
"""
