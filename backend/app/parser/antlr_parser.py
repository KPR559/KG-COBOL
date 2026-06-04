"""ANTLR4-based COBOL parser — COPY lines preprocessed; merged with regex."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from app.parser.cobol_parser import (
    CobolEntity,
    CobolRelation,
    ParseResult,
    _nid,
    parse_copybook,
    parse_cobol_source as regex_parse_cobol,
)
from app.parser.merge import merge_parse_results

logger = logging.getLogger(__name__)
_GRAMMAR_DIR = Path(__file__).resolve().parents[2] / "grammars"
_GENERATED = _GRAMMAR_DIR / "generated"


def _load_antlr_classes():
    import sys

    if str(_GENERATED) not in sys.path:
        sys.path.insert(0, str(_GENERATED))
    from CobolLexer import CobolLexer  # type: ignore
    from CobolParser import CobolParser  # type: ignore

    return CobolLexer, CobolParser


def available() -> bool:
    try:
        _load_antlr_classes()
        return True
    except Exception:
        return False


def _preprocess_copy_lines(content: str) -> str:
    """Comment out COPY so ANTLR program rule can parse sample COBOL."""
    lines = []
    for line in content.splitlines():
        if re.match(r"^\s*COPY\s+", line, re.I):
            lines.append(re.sub(r"^(\s*)COPY", r"\1* COPY", line, count=1, flags=re.I))
        else:
            lines.append(line)
    return "\n".join(lines)


def parse_cobol_source(content: str, filename: str) -> ParseResult | None:
    if not available():
        return None
    regex_result = regex_parse_cobol(content, filename)
    try:
        from antlr4 import InputStream, CommonTokenStream
        from antlr4.tree.Tree import ParseTreeWalker

        CobolLexer, CobolParser = _load_antlr_classes()

        preprocessed = _preprocess_copy_lines(content)
        lexer = CobolLexer(InputStream(preprocessed))
        tokens = CommonTokenStream(lexer)
        parser = CobolParser(tokens)
        tree = parser.program()

        entities: list[CobolEntity] = []
        relations: list[CobolRelation] = []
        program_id: str | None = None
        prog_nid: str | None = None

        class Walker(ParseTreeWalker):
            def enterProgramIdStatement(self, ctx):
                nonlocal program_id, prog_nid
                program_id = ctx.ID().getText().rstrip(".")
                prog_nid = _nid(program_id, "program", filename)
                entities.append(CobolEntity(prog_nid, program_id, "program", filename))

            def enterDataDescriptionEntry(self, ctx):
                if prog_nid and ctx.ID():
                    var = ctx.ID().getText()
                    vid = _nid(var, "variable", filename)
                    entities.append(CobolEntity(vid, var, "variable", filename))
                    relations.append(CobolRelation(prog_nid, vid, "contains"))

            def enterMoveStatement(self, ctx):
                if prog_nid and ctx.ID():
                    ids = [i.getText() for i in ctx.ID()]
                    if len(ids) >= 2:
                        for v in ids:
                            vid = _nid(v, "variable", filename)
                            if not any(e.id == vid for e in entities):
                                entities.append(CobolEntity(vid, v, "variable", filename))
                            relations.append(CobolRelation(prog_nid, vid, "uses"))

            def enterCallStatement(self, ctx):
                if prog_nid and ctx.ID():
                    from app.parser.cobol_parser import _is_valid_identifier, _normalize_name

                    target = _normalize_name(ctx.ID(0).getText())
                    if _is_valid_identifier(target):
                        tid = _nid(target, "program", filename)
                        if not any(e.id == tid for e in entities):
                            entities.append(CobolEntity(tid, target, "program", filename))
                        relations.append(CobolRelation(prog_nid, tid, "calls"))

            def enterCopyStatement(self, ctx):
                if prog_nid and ctx.ID():
                    copy_name = ctx.ID().getText().rstrip(".")
                    cid = _nid(copy_name, "copybook", filename)
                    entities.append(CobolEntity(cid, copy_name, "copybook", filename))
                    relations.append(CobolRelation(prog_nid, cid, "copies"))

            def enterReadStatement(self, ctx):
                if prog_nid and ctx.ID():
                    fid = _nid(ctx.ID().getText(), "file", filename)
                    entities.append(CobolEntity(fid, ctx.ID().getText(), "file", filename))
                    relations.append(CobolRelation(prog_nid, fid, "reads"))

            def enterWriteStatement(self, ctx):
                if prog_nid and ctx.ID():
                    tid = _nid(ctx.ID().getText(), "table", filename)
                    entities.append(CobolEntity(tid, ctx.ID().getText(), "table", filename))
                    relations.append(CobolRelation(prog_nid, tid, "writes"))

        walker = Walker()
        ParseTreeWalker().walk(walker, tree)

        if not program_id:
            return merge_parse_results(regex_result)
        antlr_result = ParseResult(entities=entities, relations=relations, source_file=filename)
        return merge_parse_results(antlr_result, regex_result)
    except Exception as e:
        logger.debug("ANTLR parse failed for %s: %s", filename, e)
        return merge_parse_results(regex_result)


def parse_file(content: str, filename: str) -> ParseResult | None:
    suffix = Path(filename).suffix.lower()
    if suffix in (".cpy", ".copy"):
        return parse_copybook(content, filename)
    return parse_cobol_source(content, filename)
