"""Extract execution context from ingested COBOL source only."""

from __future__ import annotations

import re
from collections import defaultdict

from app.semantic.corpus_vocabulary import allowed_context_fields, register_source_cooccurrence

RE_IF = re.compile(
    r"IF\s+([\w-]+)\s*(=|<>|>|<|>=|<=)\s*(?:[\"']([^\"']*)[\"']|(\S+))",
    re.I,
)
RE_MOVE = re.compile(r"MOVE\s+([\w-]+)\s+TO\s+([\w-]+)", re.I)
RE_IDENT = re.compile(r"\b([A-Z][A-Z0-9-]{2,})\b", re.I)
SKIP = frozenset(
    {"IF", "TO", "AND", "OR", "NOT", "PIC", "MOVE", "CALL", "READ", "WRITE", "PERFORM", "GOBACK", "STOP", "RUN", "END"}
)


def extract_conditions(source_files: dict[str, str]) -> list[dict]:
    allowed = allowed_context_fields()
    conditions: list[dict] = []
    for fname, content in source_files.items():
        for line_no, line in enumerate(content.splitlines(), 1):
            m = RE_IF.search(line)
            if m:
                field = m.group(1).upper()
                if allowed and field not in allowed:
                    continue
                conditions.append(
                    {
                        "file": fname,
                        "line": line_no,
                        "field": field,
                        "operator": m.group(2),
                        "value": (m.group(3) or m.group(4) or "").strip(),
                        "code": line.strip(),
                    }
                )
    return conditions


def lines_referencing_field(source_files: dict[str, str], field_name: str) -> list[dict]:
    name = field_name.upper()
    hits: list[dict] = []
    for fname, content in source_files.items():
        for line_no, line in enumerate(content.splitlines(), 1):
            if name in line.upper():
                hits.append({"file": fname, "line": line_no, "code": line.strip()})
    return hits


def co_occurring_fields(
    source_files: dict[str, str],
    field_name: str,
    window: int = 5,
) -> dict[str, int]:
    name = field_name.upper()
    allowed = allowed_context_fields()
    counts: dict[str, int] = defaultdict(int)

    for content in source_files.values():
        lines = content.splitlines()
        for i, line in enumerate(lines):
            if name not in line.upper():
                continue
            start = max(0, i - window)
            end = min(len(lines), i + window + 1)
            block = "\n".join(lines[start:end]).upper()
            for match in RE_IDENT.findall(block):
                m = match.upper()
                if m == name or m in SKIP:
                    continue
                if allowed and m not in allowed:
                    continue
                counts[m] += 1

    register_source_cooccurrence(name, dict(counts))
    return dict(counts)


def context_from_program_lines(lines: list[str]) -> dict:
    allowed = allowed_context_fields()
    ctx: dict = {}
    for line in lines:
        m = RE_IF.search(line)
        if not m:
            continue
        field = m.group(1).upper()
        if allowed and field not in allowed:
            continue
        op = m.group(2)
        val = (m.group(3) or m.group(4) or "").strip()
        if op in (">", ">=", "<", "<="):
            try:
                ctx[field] = int(val) if val.isdigit() else val
            except ValueError:
                ctx[field] = val
        else:
            ctx[field] = val
    return ctx


def index_cooccurrence_from_corpus(source_files: dict[str, str]) -> None:
    """Build co-occurrence index for all identifiers in workspace."""
    ids = allowed_context_fields()
    for ident in ids:
        co_occurring_fields(source_files, ident)


def context_signals_for_field(
    source_files: dict[str, str],
    field_name: str,
) -> list[dict]:
    name = field_name.upper()
    if name not in allowed_context_fields():
        return []

    signals: list[dict] = []
    seen: set[str] = set()

    for hit in lines_referencing_field(source_files, name):
        code = hit["code"]
        key = code[:120]
        if key in seen:
            continue
        seen.add(key)
        ctx = context_from_program_lines([code])
        if not ctx and "MOVE" not in code.upper():
            continue
        signals.append(
            {
                "label": f"{hit['file']}:{hit['line']}",
                "context": ctx,
                "program_lines": [code],
                "source": hit,
            }
        )

    for cond in extract_conditions(source_files):
        if cond["field"] == name or name in co_occurring_fields(source_files, name):
            ctx = {cond["field"]: cond["value"]}
            label = f"IF {cond['field']} {cond['operator']} {cond['value']}"
            if label not in seen:
                seen.add(label)
                signals.append(
                    {
                        "label": label,
                        "context": ctx,
                        "program_lines": [cond["code"]],
                        "source": cond,
                    }
                )

    return signals[:12]
