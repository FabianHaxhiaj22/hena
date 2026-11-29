"""How concentrated each institution's spending is on its suppliers.

For each institution, over all its tenders with a winner:

* ``top1_share``  share of the total value won by its biggest supplier
* ``topk_share``  share won by its k biggest suppliers (k = GraphConfig.top_k, default 3)
* ``hhi``         Herfindahl–Hirschman index: the sum of squared supplier shares, 0–1.
                  1 = one supplier gets everything; 1/n = n suppliers with equal shares.
* ``effective_suppliers`` = 1 / hhi, "as if it bought from this many equal suppliers"
* ``top1_share_count``    biggest supplier's share of the *number* of tenders

Shares are by value (the winning bid), the usual choice for spending concentration.
"""

import pandas as pd


def institution_concentration(edges: pd.DataFrame, top_k: int = 3) -> pd.DataFrame:
    """Edges: institution_id, company_id, wins, value (from network.win_edges)."""
    rows = []
    for inst, e in edges.groupby("institution_id", sort=True):
        e = e.sort_values(["value", "wins", "company_id"], ascending=[False, False, True])
        total = float(e["value"].sum())
        n_tenders = int(e["wins"].sum())
        if total > 0:
            shares = e["value"] / total
            top1 = float(shares.iloc[0])
            topk = float(shares.iloc[:top_k].sum())
            hhi = float((shares**2).sum())
        else:  # no values recorded: fall back to counts
            shares = e["wins"] / n_tenders
            top1, topk, hhi = (
                float(shares.iloc[0]),
                float(shares.iloc[:top_k].sum()),
                float((shares**2).sum()),
            )
        rows.append(
            {
                "institution_id": int(inst),
                "n_tenders": n_tenders,
                "total_value": total,
                "n_suppliers": len(e),
                "top1_company_id": int(e["company_id"].iloc[0]),
                "top1_share": top1,
                "topk_share": topk,
                "hhi": hhi,
                "effective_suppliers": 1.0 / hhi if hhi > 0 else None,
                "top1_share_count": float(e["wins"].max() / n_tenders),
            }
        )
    cols = [
        "institution_id",
        "n_tenders",
        "total_value",
        "n_suppliers",
        "top1_company_id",
        "top1_share",
        "topk_share",
        "hhi",
        "effective_suppliers",
        "top1_share_count",
    ]
    return pd.DataFrame(rows, columns=cols)
