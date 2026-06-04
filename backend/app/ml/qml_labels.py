"""
Human / business semantic labels for QML evaluation and optional training.

Format: backend/data/qml_semantic_labels.json
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from app.config import get_settings

logger = logging.getLogger(__name__)


def labels_path() -> Path:
    settings = get_settings()
    if settings.qml_labels_path:
        return Path(settings.qml_labels_path)
    return Path(__file__).resolve().parents[2] / "data" / "qml_semantic_labels.json"


def load_labeled_pairs() -> list[dict[str, Any]]:
    path = labels_path()
    if not path.is_file():
        return []

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        logger.warning("Could not read QML labels (%s): %s", path, e)
        return []

    pairs = raw.get("pairs", raw if isinstance(raw, list) else [])
    return [p for p in pairs if isinstance(p, dict) and p.get("field")]


def teacher_probs_from_label(
    pair: dict[str, Any],
    candidate_labels: list[str],
) -> "np.ndarray | None":
    """Build a target probability vector aligned with candidate order."""
    import numpy as np

    probs_map = pair.get("meaning_probs") or {}
    dominant = (pair.get("dominant_label") or "").strip()

    if not probs_map and not dominant:
        return None

    vec = np.zeros(len(candidate_labels), dtype=float)
    for i, lbl in enumerate(candidate_labels):
        if lbl in probs_map:
            vec[i] = float(probs_map[lbl])
        elif dominant and lbl == dominant:
            vec[i] = 1.0

    if vec.sum() <= 0:
        return None
    return vec / vec.sum()
