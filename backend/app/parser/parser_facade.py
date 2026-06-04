"""Unified parser — tree-sitter + ANTLR + regex merged on every COBOL file."""

from __future__ import annotations

from pathlib import Path

from app.config import get_settings
from app.parser import antlr_parser, cobol_parser, tree_sitter_parser
from app.parser.cobol_parser import ParseResult
from app.parser.merge import merge_parse_results


def _parser_label(used: list[str]) -> str:
    if not used:
        return "regex-fallback"
    return "+".join(used)


def parse_file(content: str, filename: str) -> tuple[ParseResult, str]:
    settings = get_settings()
    suffix = Path(filename).suffix.lower()

    if suffix in (".cpy", ".copy"):
        return cobol_parser.parse_copybook(content, filename), "regex-copybook"

    regex_result = cobol_parser.parse_cobol_source(content, filename)
    merged: ParseResult | None = regex_result
    used: list[str] = []

    if settings.parser_prefer_tree_sitter and tree_sitter_parser.available():
        ts = tree_sitter_parser.parse_file(content, filename)
        merged = merge_parse_results(ts, merged)
        if ts and ts.entities:
            used.append("tree-sitter")

    if settings.parser_prefer_antlr and antlr_parser.available():
        an = antlr_parser.parse_file(content, filename)
        merged = merge_parse_results(an, merged)
        if an and an.entities:
            used.append("antlr4")

    if merged and merged.entities:
        label = _parser_label(used) if used else "regex-fallback"
        return merged, label

    return regex_result, "regex-fallback"


def parse_directory(directory: Path) -> list[tuple[ParseResult, str]]:
    outputs: list[tuple[ParseResult, str]] = []
    for path in sorted(directory.glob("*")):
        if path.suffix.lower() in (".cob", ".cbl", ".cpy", ".copy"):
            content = path.read_text(encoding="utf-8", errors="replace")
            outputs.append(parse_file(content, path.name))
    return outputs


def parser_status() -> dict:
    return {
        "tree_sitter": tree_sitter_parser.available(),
        "antlr4": antlr_parser.available(),
        "regex_fallback": True,
        "mode": "merge-all-available",
        "priority": ["tree-sitter", "antlr4", "regex-enrichment"],
    }
