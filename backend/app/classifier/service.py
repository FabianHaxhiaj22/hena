"""The trained classifier for ad-hoc predictions (API), trained once per process.

Training takes a few seconds and is deterministic, so instead of storing a pickled
model the API retrains from the same corpus file the run used and checks that it gets
the same model version. No model file is ever unpickled.
"""

import json
import threading
from pathlib import Path

from app.classifier.model import ClassifierConfig, TrainedClassifier, train
from app.config import get_settings

_lock = threading.Lock()
_cache: dict[tuple[str, float], TrainedClassifier] = {}


def get_model() -> TrainedClassifier | None:
    path = Path(get_settings().title_corpus_path)
    if not path.is_file():
        return None
    key = (str(path), path.stat().st_mtime)
    with _lock:
        if key not in _cache:
            corpus = json.loads(path.read_text(encoding="utf-8"))
            _cache.clear()
            _cache[key] = train(corpus["records"], ClassifierConfig())
        return _cache[key]


def reset() -> None:
    with _lock:
        _cache.clear()
