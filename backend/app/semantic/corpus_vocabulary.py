"""Vocabulary and semantics derived ONLY from the ingested COBOL corpus."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Structural tokens — naming patterns only, never domain terms (no AML/KYC/LOAN etc.)
STRUCTURAL_SEMANTICS: dict[str, tuple[str, str, float]] = {
    "STAT": ("Status / state code", "status", 0.75),
    "STATUS": ("Status / state code", "status", 0.75),
    "FLAG": ("Boolean flag / indicator", "control", 0.7),
    "FLG": ("Boolean flag / indicator", "control", 0.7),
    "SCORE": ("Numeric score / metric", "metric", 0.75),
    "CD": ("Coded value", "classification", 0.55),
    "CODE": ("Coded value", "classification", 0.55),
    "ID": ("Identifier", "identifier", 0.6),
    "NUM": ("Numeric value", "numeric", 0.55),
    "NBR": ("Numeric value", "numeric", 0.55),
    "AMT": ("Amount field", "numeric", 0.65),
    "AMOUNT": ("Amount field", "numeric", 0.65),
    "BAL": ("Balance field", "numeric", 0.65),
    "BALANCE": ("Balance field", "numeric", 0.65),
    "RATE": ("Rate / ratio", "numeric", 0.6),
    "DATE": ("Date", "temporal", 0.65),
    "DT": ("Date", "temporal", 0.55),
    "TIME": ("Time / timestamp", "temporal", 0.6),
    "TYPE": ("Type / classification", "classification", 0.6),
    "IND": ("Indicator", "control", 0.55),
    "CNT": ("Counter", "numeric", 0.5),
    "PCT": ("Percentage", "numeric", 0.55),
    "WS": ("Working storage", "technical", 0.7),
    "ERR": ("Error code", "control", 0.65),
    "NAME": ("Name / label text", "descriptive", 0.5),
    "ADDR": ("Address", "descriptive", 0.5),
}

# Explicitly ambiguous abbreviations should emit competing hypotheses
# so ambiguity scoring and QML routing can activate when appropriate.
AMBIGUOUS_SEMANTICS: dict[str, list[tuple[str, str, float]]] = {
    "STAT": [
        ("Status", "status", 0.75),
        ("State", "classification", 0.72),
        ("Statistics", "metric", 0.65),
    ],
    "STATUS": [
        ("Status", "status", 0.75),
        ("State", "classification", 0.70),
    ],
    "CD": [
        ("Code", "classification", 0.55),
        ("Category", "classification", 0.52),
        ("Classification", "classification", 0.50),
    ],
    "CODE": [
        ("Code", "classification", 0.55),
        ("Category", "classification", 0.50),
    ],
    "FLAG": [
        ("Boolean Flag", "control", 0.70),
        ("Status Flag", "status", 0.65),
        ("Error Flag", "control", 0.60),
    ],
    "FLG": [
        ("Boolean Flag", "control", 0.70),
        ("Status Flag", "status", 0.64),
        ("Error Flag", "control", 0.59),
    ],
    "IND": [
        ("Indicator", "control", 0.55),
        ("Industry Code", "classification", 0.52),
        ("Index Value", "numeric", 0.50),
    ],
    "TYPE": [
        ("Customer Type", "classification", 0.60),
        ("Account Type", "classification", 0.58),
        ("Transaction Type", "classification", 0.56),
    ],
    "BAL": [
        ("Balance", "numeric", 0.65),
        ("Allocation Limit", "numeric", 0.58),
        ("Branch Balance", "numeric", 0.55),
    ],
    "BALANCE": [
        ("Balance", "numeric", 0.65),
        ("Allocation Limit", "numeric", 0.56),
        ("Branch Balance", "numeric", 0.53),
    ],
}


@dataclass
class CorpusIndex:
    """All identifiers and tokens discovered in the current workspace."""

    identifiers: set[str] = field(default_factory=set)
    tokens: set[str] = field(default_factory=set)
    token_frequency: dict[str, int] = field(default_factory=dict)
    field_cooccurrence: dict[str, dict[str, int]] = field(default_factory=dict)

    def reset(self) -> None:
        self.identifiers.clear()
        self.tokens.clear()
        self.token_frequency.clear()
        self.field_cooccurrence.clear()


_corpus: CorpusIndex = CorpusIndex()


def get_corpus() -> CorpusIndex:
    return _corpus


def reset_corpus() -> None:
    _corpus.reset()


def _tokenize(name: str) -> list[str]:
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


def register_identifier(name: str) -> None:
    upper = name.upper()
    _corpus.identifiers.add(upper)
    for token in _tokenize(upper):
        _corpus.tokens.add(token)
        _corpus.token_frequency[token] = _corpus.token_frequency.get(token, 0) + 1


def register_source_cooccurrence(field_name: str, nearby_fields: dict[str, int]) -> None:
    field = field_name.upper()
    if field not in _corpus.field_cooccurrence:
        _corpus.field_cooccurrence[field] = {}
    for other, count in nearby_fields.items():
        if other.upper() != field:
            _corpus.field_cooccurrence[field][other.upper()] = (
                _corpus.field_cooccurrence[field].get(other.upper(), 0) + count
            )


def build_corpus_from_sources(source_files: dict[str, str], graph_identifiers: list[str]) -> None:
    """Rebuild vocabulary from parsed graph entities + MOVE/IF operands in source."""
    reset_corpus()
    for name in graph_identifiers:
        register_identifier(name)

    skip = frozenset(
        {
            "IF", "TO", "AND", "OR", "NOT", "PIC", "MOVE", "CALL", "READ", "WRITE",
            "DIVISION", "SECTION", "DATA", "WORKING", "STORAGE", "PROCEDURE",
            "IDENTIFICATION", "PROGRAM", "COPY", "END", "STOP", "RUN", "GOBACK",
            "PERFORM", "USING", "INTO", "FROM", "BY", "VALUE", "VALUES",
        }
    )
    operand_re = re.compile(
        r"(?:MOVE|IF|READ|WRITE|CALL|PERFORM)\s+([\w-]+)|"
        r"(?:MOVE\s+[\w-]+\s+TO\s+)([\w-]+)",
        re.I,
    )
    for content in source_files.values():
        for line in content.splitlines():
            upper = line.upper()
            for m in operand_re.finditer(line):
                for g in m.groups():
                    if g and g.upper() not in skip:
                        register_identifier(g)


def token_in_corpus(token: str) -> bool:
    return token.upper() in _corpus.tokens


def corpus_identifiers_matching_token(token: str) -> list[str]:
    token = token.upper()
    return sorted(i for i in _corpus.identifiers if token in _tokenize(i) or token in i)


def allowed_context_fields() -> set[str]:
    return set(_corpus.identifiers)
