"""Semantic analysis report generation for COBOL workspace insights."""

from __future__ import annotations

from datetime import datetime
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.graph.graph_store import get_graph_store
from app.services.dashboard_summary import build_dashboard_summary
from app.services.pipeline import get_reasoning_reports
from app.services.workspace import workspace_status


def _make_paragraph(text: str, style_name: str = "BodyText") -> Paragraph:
    styles = getSampleStyleSheet()
    return Paragraph(text, styles[style_name])


def _make_heading(text: str, level: int = 2) -> Paragraph:
    styles = getSampleStyleSheet()
    if level == 1:
        style = ParagraphStyle(
            "Title",
            parent=styles["Title"],
            alignment=TA_CENTER,
            spaceAfter=12,
        )
    else:
        style = ParagraphStyle(
            f"Heading{level}",
            parent=styles["Heading2"],
            spaceBefore=12,
            spaceAfter=6,
        )
    return Paragraph(text, style)


def _make_table(data: list[list[str]], column_widths: list[int] | None = None) -> Table:
    table = Table(data, colWidths=column_widths)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d3d3d3")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.black),
                ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#bbbbbb")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#bbbbbb")),
            ]
        )
    )
    return table


def _section_list(items: list[str]) -> list[Paragraph]:
    return [Paragraph(f"• {item}", getSampleStyleSheet()["BodyText"]) for item in items]


def generate_semantic_analysis_report_pdf() -> bytes:
    summary = build_dashboard_summary()
    reasoning = get_reasoning_reports()
    workspace = workspace_status()
    graph_store = get_graph_store()
    graph_response = graph_store.to_response()

    story: list = []
    story.append(_make_heading("COBOL Semantic Analysis Report", level=1))
    story.append(_make_paragraph(f"Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC"))
    story.append(_make_paragraph("This executive report summarizes the current ingested COBOL workspace, knowledge graph metrics, discovered business rules, semantic ambiguity handling, QML resolution performance, risk score, and modernization candidates."))
    story.append(Spacer(1, 14))

    # Project Summary
    story.append(_make_heading("Project Summary", level=2))
    story.append(_make_paragraph(f"Files uploaded: {workspace.get('file_count', 0)}"))
    story.append(_make_paragraph(f"Last ingest: {workspace.get('last_ingest', 'N/A')}"))
    story.append(_make_paragraph(f"Workspace status: {workspace.get('status', 'unknown')}"))
    story.append(_make_paragraph(f"Ingested files: {', '.join(workspace.get('files', [])) or 'none'}"))
    story.append(_make_paragraph(f"Neo4j connected: {workspace.get('stack', {}).get('neo4j', False)}"))
    story.append(_make_paragraph(f"Milvus connected: {workspace.get('stack', {}).get('milvus', False)}"))
    story.append(_make_paragraph(f"Kafka enabled: {workspace.get('stack', {}).get('kafka', False)}"))
    story.append(Spacer(1, 12))

    # Knowledge Graph Statistics
    story.append(_make_heading("Knowledge Graph Statistics", level=2))
    business = summary.get("business_impact", {})
    table_data = [
        ["Metric", "Value"],
        ["Programs", str(business.get("programs", 0))],
        ["Copybooks", str(business.get("copybooks", 0))],
        ["Variables", str(business.get("variables", 0))],
        ["Discovered business rules", str(business.get("rules", 0))],
        ["Graph dependencies", str(business.get("dependencies", 0))],
        ["Risk score", str(summary.get("risk_score", 0))],
        ["Modernization candidates", str(summary.get("modernization_count", 0))],
    ]
    story.append(_make_table(table_data, column_widths=[180, 180]))
    story.append(Spacer(1, 12))

    if graph_response.edges:
        edge_types = {}
        for edge in graph_response.edges:
            relation = edge.relation if hasattr(edge, "relation") else edge.get("relation", "unknown")
            edge_types[relation] = edge_types.get(relation, 0) + 1
        rows = [["Relation", "Count"]]
        for rel, count in sorted(edge_types.items(), key=lambda item: -item[1]):
            rows.append([rel, str(count)])
        story.append(_make_paragraph("Dependency relation breakdown:"))
        story.append(_make_table(rows, column_widths=[180, 180]))
        story.append(Spacer(1, 12))

    # Business Rules
    story.append(_make_heading("Business Rules", level=2))
    hidden_rules = reasoning.get("hidden_rules", [])
    if hidden_rules:
        top_rules = hidden_rules[:12]
        for rule in top_rules:
            story.append(
                _make_paragraph(
                    f"{rule.get('file')}:{rule.get('line')} — {rule.get('code')} ({rule.get('rule_type')})"
                )
            )
        if len(hidden_rules) > len(top_rules):
            story.append(_make_paragraph(f"... plus {len(hidden_rules) - len(top_rules)} more discovered rules."))
    else:
        story.append(_make_paragraph("No business rules were discovered in the ingested workspace."))
    story.append(Spacer(1, 12))

    # Ambiguous Entities
    story.append(_make_heading("Ambiguous Entities", level=2))
    semantic = summary.get("semantic_intelligence", {})
    story.append(_make_paragraph(f"Total semantic entities analyzed: {semantic.get('semantic_entities', 0)}"))
    story.append(_make_paragraph(f"Ambiguous entities: {semantic.get('ambiguous_entities', 0)}"))
    story.append(_make_paragraph(f"Average confidence: {semantic.get('confidence_average', 0.0)}"))
    story.append(_make_paragraph(f"Average ambiguity score: {semantic.get('avg_ambiguity_score', 0.0)}"))
    most_ambiguous = semantic.get("most_ambiguous_entity", {})
    story.append(_make_paragraph(f"Most ambiguous entity: {most_ambiguous.get('name', 'N/A')} ({most_ambiguous.get('ambiguity_score', 0.0)})"))
    story.append(Spacer(1, 12))

    # QML Resolutions
    story.append(_make_heading("QML Resolutions", level=2))
    story.append(_make_paragraph(f"QML-assisted resolutions: {semantic.get('resolved_by_qml', 0)}"))
    story.append(_make_paragraph(f"QML trigger rate: {semantic.get('qml_trigger_rate_pct', 0.0)}%"))
    story.append(_make_paragraph(f"Average QML confidence gain: {semantic.get('qml_avg_confidence_gain_pct', 0.0)}%"))
    story.append(_make_paragraph(f"QML backend: {workspace.get('stack', {}).get('qml_backend', 'N/A')}"))
    story.append(Spacer(1, 12))

    # Risk Analysis
    story.append(_make_heading("Risk Analysis", level=2))
    executive = summary.get("executive_summary", {})
    story.append(_make_paragraph(f"Calculated risk score: {summary.get('risk_score', 0)}"))
    story.append(_make_paragraph(f"High-risk modules identified: {executive.get('high_risk_modules', 0)}"))
    story.append(_make_paragraph(f"Top recommended services: {', '.join(executive.get('recommended_services', [])) or 'N/A'}"))
    story.append(Spacer(1, 12))

    # Modernization Candidates
    story.append(_make_heading("Modernization Candidates", level=2))
    modernization = reasoning.get("modernization", [])
    if modernization:
        table_data = [["Program", "Priority", "Suggestion"]]
        for candidate in modernization[:10]:
            table_data.append(
                [
                    candidate.get("program", ""),
                    candidate.get("priority", ""),
                    candidate.get("suggestion", ""),
                ]
            )
        story.append(_make_table(table_data, column_widths=[130, 80, 170]))
    else:
        story.append(_make_paragraph("No modernization candidates were identified from the current graph."))
    story.append(Spacer(1, 12))

    story.append(PageBreak())
    story.append(_make_heading("Additional Notes", level=2))
    story.append(
        _make_paragraph(
            "This report is generated from the currently ingested COBOL corpus and reflects graph-based dependencies, semantic entity analysis, and modernization considerations derived from the platform's knowledge graph and QML-enabled ambiguity resolution pipeline."
        )
    )

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
    doc.build(story)
    return buffer.getvalue()
