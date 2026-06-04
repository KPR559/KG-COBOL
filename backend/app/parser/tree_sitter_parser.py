"""Tree-sitter COBOL parser — AST walk + regex enrichment (grammar often partial)."""

from __future__ import annotations

import logging
from pathlib import Path

from app.parser.cobol_parser import (
    CobolEntity,
    CobolRelation,
    ParseResult,
    parse_cobol_source as regex_parse_cobol,
    parse_copybook,
)
from app.parser.merge import merge_parse_results

logger = logging.getLogger(__name__)


def _get_language():
    try:
        from tree_sitter import Language

        lib_path = "/tmp/cobol.so"
        if not Path(lib_path).exists():
            grammar_repo = "/opt/tree-sitter-cobol"
            if Path(grammar_repo).exists():
                Language.build_library(lib_path, [grammar_repo])
        if Path(lib_path).exists():
            return Language(lib_path, "COBOL")
    except Exception as e:
        logger.warning("Tree-sitter language load failed: %s", e)
    return None


def available() -> bool:
    return _get_language() is not None


def _walk(node, content: bytes, entities: list, relations: list, filename: str, prog_nid: str | None):
    text = content[node.start_byte : node.end_byte].decode("utf-8", errors="replace").strip()
    ntype = node.type

    if ntype in ("program_id", "program-id", "PROGRAM_ID") and text:
        from app.parser.cobol_parser import _nid

        name = text.split()[-1].rstrip(".")
        pid = _nid(name, "program", filename)
        entities.append(CobolEntity(pid, name, "program", filename))
        prog_nid = pid

    if ntype in ("data_description", "variable") and prog_nid:
        from app.parser.cobol_parser import _nid

        parts = text.split()
        for p in parts:
            if p.isidentifier() or (p.replace("-", "").isalnum() and "-" in p):
                vid = _nid(p, "variable", filename)
                if not any(e.id == vid for e in entities):
                    entities.append(CobolEntity(vid, p, "variable", filename))
                    relations.append(CobolRelation(prog_nid, vid, "contains"))
                break

    for child in node.children:
        _walk(child, content, entities, relations, filename, prog_nid)


def _tree_extract(content: str, filename: str) -> ParseResult | None:
    lang = _get_language()
    if lang is None:
        return None

    entities: list[CobolEntity] = []
    relations: list[CobolRelation] = []
    try:
        from tree_sitter import Parser

        parser = Parser()
        parser.set_language(lang)
        source = content.encode("utf-8")
        tree = parser.parse(source)
        _walk(tree.root_node, source, entities, relations, filename, None)
    except Exception as e:
        logger.debug("Tree-sitter AST walk skipped: %s", e)

    if not entities and not relations:
        return None
    return ParseResult(entities=entities, relations=relations, source_file=filename)


def parse_cobol_source(content: str, filename: str) -> ParseResult | None:
    regex_result = regex_parse_cobol(content, filename)
    tree_result = _tree_extract(content, filename)
    return merge_parse_results(tree_result, regex_result)


def parse_file(content: str, filename: str) -> ParseResult | None:
    suffix = Path(filename).suffix.lower()
    if suffix in (".cpy", ".copy"):
        return parse_copybook(content, filename)
    return parse_cobol_source(content, filename)
