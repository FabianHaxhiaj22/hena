"""TF-IDF + logistic regression on tender titles.

Features: word uni- and bigrams plus character 2–5-grams within words, both TF-IDF on
the normalised title (lower case, no diacritics, punctuation as spaces). The character
n-grams are what make the model robust to typos, abbreviations ("lab.") and inflection
("reagentësh" / "reagentëve"), which whole-word keyword rules miss.

The regularisation strength C is the only setting chosen from data, and only from the
training templates: cross-validation grouped by template, so each fold is scored on
templates it did not train on, as the real test is. The held-out templates are never
used for any choice.
"""

import hashlib
import json
import re
import unicodedata
from dataclasses import asdict, dataclass

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import FeatureUnion, Pipeline

CODE_VERSION = "1.0"


def normalize_title(text: object) -> str:
    """Same normalisation as the keyword rules: lower case, no diacritics, a-z0-9 only."""
    s = text if isinstance(text, str) else ""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


@dataclass(frozen=True)
class ClassifierConfig:
    word_ngrams: tuple[int, int] = (1, 2)
    char_ngrams: tuple[int, int] = (2, 5)
    char_min_df: int = 2
    c_grid: tuple[float, ...] = (0.5, 2.0, 8.0, 32.0)
    cv_folds: int = 5
    max_iter: int = 5000

    def as_dict(self) -> dict:
        return asdict(self)

    @property
    def version(self) -> str:
        body = json.dumps({"code": CODE_VERSION, **self.as_dict()}, sort_keys=True)
        return f"clf-{CODE_VERSION}-{hashlib.sha256(body.encode()).hexdigest()[:10]}"


def build_pipeline(cfg: ClassifierConfig, c: float) -> Pipeline:
    features = FeatureUnion(
        [
            (
                "word",
                TfidfVectorizer(
                    preprocessor=normalize_title,
                    analyzer="word",
                    ngram_range=cfg.word_ngrams,
                    sublinear_tf=True,
                    token_pattern=r"(?u)\b\w+\b",  # noqa: S106 - a regex, not a password
                ),
            ),
            (
                "char",
                TfidfVectorizer(
                    preprocessor=normalize_title,
                    analyzer="char_wb",
                    ngram_range=cfg.char_ngrams,
                    min_df=cfg.char_min_df,
                    sublinear_tf=True,
                ),
            ),
        ]
    )
    return Pipeline(
        [("features", features), ("lr", LogisticRegression(C=c, max_iter=cfg.max_iter))]
    )


def select_c(
    titles: list[str], labels: list[str], groups: list[str], cfg: ClassifierConfig
) -> tuple[float, dict[str, float]]:
    """Pick C by accuracy in cross-validation grouped by template (training data only)."""
    n_groups = len(set(groups))
    folds = GroupKFold(n_splits=min(cfg.cv_folds, n_groups))
    x, y = np.array(titles, dtype=object), np.array(labels, dtype=object)
    scores = {}
    for c in cfg.c_grid:
        acc = []
        for tr, te in folds.split(x, y, groups):
            model = build_pipeline(cfg, c).fit(x[tr], y[tr])
            acc.append(float((model.predict(x[te]) == y[te]).mean()))
        scores[str(c)] = round(float(np.mean(acc)), 4)
    best = max(cfg.c_grid, key=lambda c: (scores[str(c)], -c))  # ties: the simpler model
    return best, scores


@dataclass
class TrainedClassifier:
    pipeline: Pipeline
    c: float
    cv_accuracy: dict[str, float]
    version: str
    n_train: int

    @property
    def classes(self) -> list[str]:
        return [str(c) for c in self.pipeline.classes_]

    def predict(self, titles: list[str]) -> list[dict]:
        """For each title: the subsector, its probability and the top three."""
        if not titles:
            return []
        proba = self.pipeline.predict_proba(titles)
        classes = self.classes
        out = []
        for row in proba:
            order = np.argsort(-row)[:3]
            out.append(
                {
                    "subsector": classes[order[0]],
                    "confidence": round(float(row[order[0]]), 4),
                    "top": [
                        {"subsector": classes[i], "probability": round(float(row[i]), 4)}
                        for i in order
                    ],
                }
            )
        return out


def train(records: list[dict], cfg: ClassifierConfig | None = None) -> TrainedClassifier:
    """Train on the corpus records whose split is "train" (held-out templates untouched)."""
    cfg = cfg or ClassifierConfig()
    train_recs = [r for r in records if r["split"] == "train"]
    titles = [r["title"] for r in train_recs]
    labels = [r["subsector"] for r in train_recs]
    groups = [r["template"] for r in train_recs]
    c, cv = select_c(titles, labels, groups, cfg)
    pipeline = build_pipeline(cfg, c).fit(titles, labels)
    return TrainedClassifier(pipeline, c, cv, cfg.version, len(train_recs))
