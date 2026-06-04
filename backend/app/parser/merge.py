"""Merge parse results from multiple parsers (tree-sitter + regex enrich, etc.)."""

from __future__ import annotations

from app.parser.cobol_parser import CobolEntity, CobolRelation, ParseResult


def merge_parse_results(*results: ParseResult | None) -> ParseResult | None:
    entities_by_id: dict[str, CobolEntity] = {}
    relations: list[CobolRelation] = []
    rel_keys: set[tuple[str, str, str]] = set()
    source_file = ""

    for result in results:
        if result is None:
            continue
        source_file = source_file or result.source_file
        for entity in result.entities:
            entities_by_id[entity.id] = entity
        for rel in result.relations:
            key = (rel.source, rel.target, rel.relation)
            if key not in rel_keys:
                rel_keys.add(key)
                relations.append(rel)

    if not entities_by_id:
        return None

    return ParseResult(
        entities=list(entities_by_id.values()),
        relations=relations,
        source_file=source_file,
    )
