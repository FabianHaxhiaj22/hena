""" "Ma shpjego": a plain-Albanian explanation of one tender's risk signals (Phase 3.3).

facts.py collects what the database says about the tender (risk reasons, flags, network
signals, document analysis). template.py turns those facts into sentences. llm.py asks
the LLM to write them more naturally and rejects any answer that mentions a number or a
name that is not in the facts; the template text is used instead.
"""
