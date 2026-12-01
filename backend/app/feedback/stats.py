"""Small statistics for the analysts' labels: consensus, Cohen's kappa, AUC.

Pure functions, no database, so they are easy to test by hand. Written out instead of
calling scikit-learn so every step can be read and explained; the tests check them
against scikit-learn.
"""

from collections import Counter
from collections.abc import Iterable, Sequence
from itertools import combinations

from app.models import FeedbackLabel

CATEGORIES = [m.value for m in FeedbackLabel]

# Below this many shared tenders a kappa says little (one disagreement moves it a lot).
MIN_SHARED = 10


def consensus(labels: Iterable[str]) -> str | None:
    """The tender's label when several analysts labelled it: the strict majority, else
    "unclear" (a tie means the analysts did not settle it). None for no labels."""
    counts = Counter(labels)
    if not counts:
        return None
    (top, n), *rest = counts.most_common()
    if rest and rest[0][1] == n:
        return FeedbackLabel.unclear.value
    return top


def cohen_kappa(a: Sequence[str], b: Sequence[str]) -> float | None:
    """Cohen's kappa of two raters over the same items.

    kappa = (p_o - p_e) / (1 - p_e), where p_o is how often they agree and p_e how often
    they would agree by chance, given how often each of them uses each label. 1 is
    perfect agreement, 0 is what chance alone gives, below 0 is worse than chance.

    None when it is undefined: no items, or p_e = 1 (both used one and the same label for
    everything, so chance already explains all agreement).
    """
    if len(a) != len(b):
        raise ValueError("both raters must label the same items")
    n = len(a)
    if n == 0:
        return None
    p_o = sum(x == y for x, y in zip(a, b, strict=True)) / n
    ca, cb = Counter(a), Counter(b)
    p_e = sum((ca[c] / n) * (cb[c] / n) for c in set(ca) | set(cb))
    if p_e >= 1.0:
        return None
    return (p_o - p_e) / (1 - p_e)


def kappa_words(k: float | None) -> str | None:
    """Landis and Koch (1977), the usual reading of kappa values."""
    if k is None:
        return None
    if k < 0:
        return "më keq se rastësia"
    for upper, words in (
        (0.20, "pajtim i dobët"),
        (0.40, "pajtim i pakët"),
        (0.60, "pajtim mesatar"),
        (0.80, "pajtim i mirë"),
    ):
        if k <= upper:
            return words
    return "pajtim pothuajse i plotë"


def pairwise_agreement(by_tender: dict[int, dict[int, str]]) -> list[dict]:
    """Kappa for every pair of raters on the tenders both of them labelled.

    ``by_tender`` maps tender id to {user id: label}. One row per pair that shares at
    least one tender.
    """
    shared: dict[tuple[int, int], list[tuple[str, str]]] = {}
    for labels in by_tender.values():
        for u, v in combinations(sorted(labels), 2):
            shared.setdefault((u, v), []).append((labels[u], labels[v]))
    rows = []
    for (u, v), pairs in sorted(shared.items()):
        a = [x for x, _ in pairs]
        b = [y for _, y in pairs]
        k = cohen_kappa(a, b)
        rows.append(
            {
                "a": u,
                "b": v,
                "n": len(pairs),
                "observed": sum(x == y for x, y in pairs) / len(pairs),
                "kappa": k,
                "few": len(pairs) < MIN_SHARED,
            }
        )
    return rows


def mean_kappa(rows: list[dict]) -> float | None:
    """One number for the team: with two analysts it is their Cohen's kappa; with more,
    the mean over all pairs (Light's kappa). Undefined pairs are left out."""
    ks = [r["kappa"] for r in rows if r["kappa"] is not None]
    return sum(ks) / len(ks) if ks else None


def auc(positive: Sequence[float], negative: Sequence[float]) -> float | None:
    """How often a confirmed tender has a higher score than a false alarm (ties count
    half): 1 means the model ranks every confirmed tender above every false alarm, 0.5
    is a coin flip. None if either group is empty."""
    if not positive or not negative:
        return None
    wins = 0.0
    for p in positive:
        for q in negative:
            wins += 1.0 if p > q else 0.5 if p == q else 0.0
    return wins / (len(positive) * len(negative))
