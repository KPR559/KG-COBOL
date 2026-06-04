"""COBOL source parser — extracts programs, variables, and relationships."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

# Canonical graph IDs (no filename suffix) so cross-file CALL/COPY merge correctly.
RESERVED_SECTIONS = frozenset(
    {
        "WORKING-STORAGE",
        "LINKAGE",
        "LOCAL-STORAGE",
        "FILE",
        "REPORT",
        "SCREEN",
        "COMMUNICATION",
        "INPUT-OUTPUT",
        "CONFIGURATION",
        "PROGRAM",
    }
)

COBOL_KEYWORDS = frozenset(
    {
        "IF",
        "ELSE",
        "END-IF",
        "MOVE",
        "TO",
        "CALL",
        "PERFORM",
        "READ",
        "WRITE",
        "COPY",
        "USING",
        "GOBACK",
        "STOP",
        "RUN",
        "DISPLAY",
        "END",
        "EVALUATE",
        "WHEN",
        "NOT",
        "AND",
        "OR",
    }
)


@dataclass
class CobolEntity:
    id: str
    name: str
    type: str  # program | variable | copybook | section | file | table | condition_name
    source_file: str = ""
    properties: dict = field(default_factory=dict)


@dataclass
class CobolRelation:
    source: str
    target: str
    relation: str  # calls | contains | reads | writes | uses | depends | copies | performs | has_condition


@dataclass
class ParseResult:
    entities: list[CobolEntity]
    relations: list[CobolRelation]
    source_file: str


def _normalize_name(name: str) -> str:
    return name.strip().upper().rstrip(".").strip('"\'')


def _nid(name: str, etype: str, _source: str = "") -> str:
    """One graph node per logical name (programs/copybooks/variables are workspace-global)."""
    return f"{etype}:{_normalize_name(name)}"


def _is_valid_identifier(name: str) -> bool:
    n = _normalize_name(name)
    if not n or len(n) < 2:
        return False
    if n in COBOL_KEYWORDS:
        return False
    if not re.match(r"^[A-Z][A-Z0-9-]*$", n):
        return False
    return True


RE_PROGRAM = re.compile(r"PROGRAM-ID\.\s+(\S+)", re.I)
RE_COPY = re.compile(r"^\s*COPY\s+([A-Z][A-Z0-9-]*)", re.I)
RE_CALL = re.compile(
    r'CALL\s+(?:"([^"]+)"|\'([^\']+)\'|([A-Z][A-Z0-9-]*))',
    re.I,
)
RE_PERFORM = re.compile(r"PERFORM\s+([A-Z][A-Z0-9-]*)", re.I)
RE_MOVE = re.compile(r"MOVE\s+([A-Z][A-Z0-9-]+)\s+TO\s+([A-Z][A-Z0-9-]+)", re.I)
RE_READ = re.compile(r"READ\s+([A-Z][A-Z0-9-]+)", re.I)
RE_WRITE = re.compile(r"WRITE\s+([A-Z][A-Z0-9-]+)", re.I)
RE_IF = re.compile(
    r"IF\s+([A-Z][A-Z0-9-]+)\s*(=|<>|>=|<=|>|<)",
    re.I,
)
RE_VAR = re.compile(r"^\s*(?:0[1-9]|[1-9][0-9])\s+([A-Z][A-Z0-9-]+)\s+PIC", re.I)
RE_LEVEL88 = re.compile(r"^\s*88\s+([A-Z][A-Z0-9-]+)\s+VALUE[S]?\s+(.+?)\.?\s*$", re.I)
RE_SECTION = re.compile(r"^([A-Z][A-Z0-9-]+)\s+SECTION\.", re.I)


def _ensure_entity(
    entities: dict[str, CobolEntity],
    name: str,
    etype: str,
    filename: str,
    **props,
) -> str:
    if not _is_valid_identifier(name):
        return ""
    nid = _nid(name, etype)
    if nid not in entities:
        entities[nid] = CobolEntity(nid, _normalize_name(name), etype, filename, dict(props))
    else:
        existing = entities[nid]
        files = set(existing.properties.get("source_files", []))
        if filename:
            files.add(filename)
        existing.properties["source_files"] = sorted(files)
    return nid


def parse_cobol_source(content: str, filename: str) -> ParseResult:
    entities: dict[str, CobolEntity] = {}
    relations: list[CobolRelation] = []
    rel_keys: set[tuple[str, str, str]] = set()
    lines = content.splitlines()

    program_name: str | None = None
    for line in lines:
        m = RE_PROGRAM.search(line)
        if m:
            program_name = _normalize_name(m.group(1))
            break

    if not program_name:
        program_name = Path(filename).stem.upper()

    prog_id = _ensure_entity(entities, program_name, "program", filename)
    last_parsed_variable: str = ""  # Track parent variable for Level 88 conditions

    def add_rel(source: str, target: str, relation: str) -> None:
        if not source or not target:
            return
        key = (source, target, relation)
        if key not in rel_keys:
            rel_keys.add(key)
            relations.append(CobolRelation(source, target, relation))

    for line in lines:
        upper = line.upper()

        m = RE_COPY.search(line)
        if m:
            copy_name = _normalize_name(m.group(1))
            cid = _ensure_entity(entities, copy_name, "copybook", filename)
            if cid:
                add_rel(prog_id, cid, "copies")

        for m in RE_CALL.finditer(line):
            target = _normalize_name(m.group(1) or m.group(2) or m.group(3) or "")
            if not _is_valid_identifier(target):
                continue
            tid = _ensure_entity(entities, target, "program", filename)
            if tid:
                add_rel(prog_id, tid, "calls")

        for m in RE_PERFORM.finditer(line):
            target = _normalize_name(m.group(1))
            if not _is_valid_identifier(target) or target in RESERVED_SECTIONS:
                continue
            sid = _ensure_entity(
                entities,
                target,
                "section",
                filename,
                program=program_name,
            )
            if sid:
                add_rel(prog_id, sid, "performs")

        for m in RE_MOVE.finditer(line):
            src_var, tgt_var = _normalize_name(m.group(1)), _normalize_name(m.group(2))
            for var in (src_var, tgt_var):
                if not _is_valid_identifier(var):
                    continue
                vid = _ensure_entity(entities, var, "variable", filename)
                if vid:
                    add_rel(prog_id, vid, "uses")

        for m in RE_READ.finditer(line):
            fname = _normalize_name(m.group(1))
            if not _is_valid_identifier(fname):
                continue
            fid = _ensure_entity(entities, fname, "file", filename)
            if fid:
                add_rel(prog_id, fid, "reads")

        for m in RE_WRITE.finditer(line):
            tname = _normalize_name(m.group(1))
            if not _is_valid_identifier(tname):
                continue
            tid = _ensure_entity(entities, tname, "table", filename)
            if tid:
                add_rel(prog_id, tid, "writes")

        for m in RE_IF.finditer(line):
            cond_var = _normalize_name(m.group(1))
            if not _is_valid_identifier(cond_var):
                continue
            vid = _ensure_entity(entities, cond_var, "variable", filename)
            if vid:
                add_rel(prog_id, vid, "depends")

        m = RE_VAR.search(line)
        if m:
            var_name = _normalize_name(m.group(1))
            vid = _ensure_entity(entities, var_name, "variable", filename)
            if vid:
                add_rel(prog_id, vid, "contains")
                last_parsed_variable = var_name  # Track for Level 88 children

        # Parse Level 88 conditions and link to parent variable
        m = RE_LEVEL88.search(line)
        if m and last_parsed_variable:
            condition_name = _normalize_name(m.group(1))
            values_text = m.group(2).strip()
            if _is_valid_identifier(condition_name):
                cond_id = _ensure_entity(
                    entities,
                    condition_name,
                    "condition_name",
                    filename,
                    values=values_text,
                    parent_variable=last_parsed_variable,
                )
                if cond_id:
                    # Create relationship from parent variable to condition
                    parent_var_id = _nid(last_parsed_variable, "variable")
                    add_rel(parent_var_id, cond_id, "has_condition")

        m = RE_SECTION.search(line)
        if m:
            sec_name = _normalize_name(m.group(1))
            if sec_name in RESERVED_SECTIONS or not _is_valid_identifier(sec_name):
                continue
            sid = _ensure_entity(
                entities,
                sec_name,
                "section",
                filename,
                program=program_name,
            )
            if sid:
                add_rel(prog_id, sid, "contains")

    logger.info("parse_cobol_source details:")
    logger.info(f"Entity count: {len(entities)}")
    logger.info(f"Relation count: {len(relations)}")
    for ent in entities.values():
        logger.info(f"Entity: type={ent.type}, name={ent.name}")
    for rel in relations:
        logger.info(f"Relation: source={rel.source}, target={rel.target}, relation={rel.relation}")

    return ParseResult(
        entities=list(entities.values()),
        relations=relations,
        source_file=filename,
    )


def parse_copybook(content: str, filename: str) -> ParseResult:
    entities: dict[str, CobolEntity] = {}
    relations: list[CobolRelation] = []
    rel_keys: set[tuple[str, str, str]] = set()

    copy_name = Path(filename).stem.upper()
    cid = _ensure_entity(entities, copy_name, "copybook", filename)
    last_parsed_variable: str = ""  # Track parent variable for Level 88 conditions

    for line in content.splitlines():
        m = RE_VAR.search(line)
        if m:
            var_name = _normalize_name(m.group(1))
            vid = _ensure_entity(
                entities,
                var_name,
                "variable",
                filename,
                defined_in_copybook=copy_name,
            )
            if vid:
                key = (cid, vid, "contains")
                if key not in rel_keys:
                    rel_keys.add(key)
                    relations.append(CobolRelation(cid, vid, "contains"))
                last_parsed_variable = var_name  # Track for Level 88 children

        # Parse Level 88 conditions in copybook and link to parent variable
        m = RE_LEVEL88.search(line)
        if m and last_parsed_variable:
            condition_name = _normalize_name(m.group(1))
            values_text = m.group(2).strip()
            if _is_valid_identifier(condition_name):
                cond_id = _ensure_entity(
                    entities,
                    condition_name,
                    "condition_name",
                    filename,
                    values=values_text,
                    parent_variable=last_parsed_variable,
                    defined_in_copybook=copy_name,
                )
                if cond_id:
                    # Create relationship from parent variable to condition
                    parent_var_id = _nid(last_parsed_variable, "variable")
                    key = (parent_var_id, cond_id, "has_condition")
                    if key not in rel_keys:
                        rel_keys.add(key)
                        relations.append(CobolRelation(parent_var_id, cond_id, "has_condition"))

    return ParseResult(
        entities=list(entities.values()),
        relations=relations,
        source_file=filename,
    )


def parse_file(path: Path) -> ParseResult:
    content = path.read_text(encoding="utf-8", errors="replace")
    suffix = path.suffix.lower()
    if suffix in (".cpy", ".copy"):
        return parse_copybook(content, path.name)
    return parse_cobol_source(content, path.name)


def parse_directory(directory: Path) -> list[ParseResult]:
    results: list[ParseResult] = []
    for path in sorted(directory.glob("*")):
        if path.suffix.lower() in (".cob", ".cbl", ".cpy", ".copy"):
            results.append(parse_file(path))
    return results
