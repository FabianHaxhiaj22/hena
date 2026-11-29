"""Shared owners ("pronar i përbashkët") and companies with a shared owner bidding in the
same tender.

Owner links come from ``company_owner_links`` (company_id, owner_key). Two companies are
*sister companies* when they have at least one owner key in common. When sister companies
both bid in one tender, the tender only looks competitive: a classic red flag (the OECD
bid-rigging guidelines list bids from related companies as a warning sign).

The owner key is only used to match; it is never shown in the app.
"""

from itertools import combinations

import pandas as pd


def sister_pairs(owners: pd.DataFrame) -> set[tuple[int, int]]:
    """All (a, b) with a < b that share at least one owner key."""
    pairs: set[tuple[int, int]] = set()
    if owners.empty:
        return pairs
    for comps in owners.groupby("owner_key")["company_id"].agg(lambda s: sorted(set(s))):
        pairs.update(combinations(comps, 2))
    return {(int(a), int(b)) for a, b in pairs}


def shared_owner_bidding(
    part: pd.DataFrame, pairs: set[tuple[int, int]]
) -> dict[int, list[list[int]]]:
    """tender_id → sister pairs that both bid in it. ``part``: tender_id, company_id."""
    if not pairs:
        return {}
    out: dict[int, list[list[int]]] = {}
    for tid, comps in part.groupby("tender_id")["company_id"].agg(lambda s: sorted(set(s))).items():
        hits = [[a, b] for a, b in combinations(comps, 2) if (a, b) in pairs]
        if hits:
            out[int(tid)] = hits
    return out
