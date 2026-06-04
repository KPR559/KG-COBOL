"""Identifier analysis using corpus + structural patterns only."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.semantic.corpus_vocabulary import (
    AMBIGUOUS_SEMANTICS,
    STRUCTURAL_SEMANTICS,
    corpus_identifiers_matching_token,
    get_corpus,
    token_in_corpus,
)


@dataclass
class MeaningCandidate:
    label: str
    category: str
    weight: float


def tokenize_identifier(name: str) -> list[str]:
    parts = re.split(r"[-_]+", name.upper())
    tokens: list[str] = []
    for part in parts:
        if not part:
            continue
        if len(part) > 1 and part[0] == "L" and part[1:].isalpha() and len(part[1:]) > 2:
            tokens.append("L")
            tokens.append(part[1:])
        else:
            tokens.append(part)
    return tokens


def infer_meanings_from_name(name: str) -> list[MeaningCandidate]:
    """
    Meanings from:
    1) structural tokens in the field name (STAT, FLAG, CD — not domain terms)
    2) other corpus identifiers that share tokens with this field
    """
    tokens = tokenize_identifier(name)
    candidates: dict[str, MeaningCandidate] = {}
    corpus = get_corpus()

    for token in tokens:
        if token in AMBIGUOUS_SEMANTICS:
            for label, cat, w in AMBIGUOUS_SEMANTICS[token]:
                key = f"{cat}:{label}"
                if key in candidates:
                    candidates[key].weight += w * 0.45
                else:
                    candidates[key] = MeaningCandidate(label=label, category=cat, weight=w)
        elif token in STRUCTURAL_SEMANTICS:
            label, cat, w = STRUCTURAL_SEMANTICS[token]
            key = f"{cat}:{label}"
            if key in candidates:
                candidates[key].weight += w * 0.5
            else:
                candidates[key] = MeaningCandidate(label=label, category=cat, weight=w)

        # Corpus-backed: token appears elsewhere in workspace
        if token_in_corpus(token) and token not in STRUCTURAL_SEMANTICS and token not in AMBIGUOUS_SEMANTICS:
            related = corpus_identifiers_matching_token(token)
            if related:
                label = f"Related to {', '.join(related[:3])}"
                key = f"corpus:{token}"
                candidates[key] = MeaningCandidate(
                    label=label,
                    category="corpus-linked",
                    weight=0.4 + min(0.3, len(related) * 0.05),
                )

    upper = name.upper()
    if upper.startswith("WS-"):
        candidates["technical:ws"] = MeaningCandidate(
            label="Working storage (WS- prefix)",
            category="technical",
            weight=0.65,
        )
    if upper.startswith("L-"):
        candidates["technical:link"] = MeaningCandidate(
            label="Linkage parameter (L- prefix)",
            category="technical",
            weight=0.6,
        )

    if not candidates:
        candidates["general:data"] = MeaningCandidate(
            label=f"Data element: {name}",
            category="general",
            weight=0.55,
        )
        if corpus.identifiers:
            candidates["corpus:member"] = MeaningCandidate(
                label="Member of ingested COBOL corpus",
                category="corpus",
                weight=0.45,
            )

    return sorted(candidates.values(), key=lambda c: c.weight, reverse=True)[:6]


def normalize_probabilities(candidates: list[MeaningCandidate]) -> list[tuple[str, float, str]]:
    total = sum(c.weight for c in candidates) or 1.0
    return [(c.label, round(c.weight / total, 4), c.category) for c in candidates]
