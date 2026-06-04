import sys
from pathlib import Path

# Add backend directory to path
sys.path.insert(0, str(Path(__file__).parent))

from app.graph.graph_store import get_graph_store
from app.parser.parser_facade import parse_file
from app.semantic.level88_semantics import infer_semantic_hints_from_conditions
from app.semantic.confidence_engine import resolve_with_confidence
from app.reasoning.impact_analysis import extract_business_rules_from_level88
from app.ml.level88_label_generator import generate_labels_from_level88
from app.semantic.quantum_semantic import get_superposition

def main():
    print("--- 1. PARSING TEST FILE ---")
    l88_path = Path(__file__).parent.parent / "Test" / "l88.cob"
    if not l88_path.exists():
        print(f"ERROR: {l88_path} not found.")
        sys.exit(1)
        
    content = l88_path.read_text(encoding="utf-8")
    result, label = parse_file(content, "l88.cob")
    print(f"Parser type used: {label}")
    print(f"Parsed Entities: {[e.id for e in result.entities]}")
    print(f"Parsed Relations: {[(r.source, r.relation, r.target) for r in result.relations]}")
    
    # Verify conditions and relationship exist in ParseResult
    entities_by_type = [e.type for e in result.entities]
    relations_by_type = [r.relation for r in result.relations]
    
    assert "condition_name" in entities_by_type, "No condition_name entities extracted!"
    assert "has_condition" in relations_by_type, "No has_condition relationships extracted!"
    print("OK: Parser check: Level 88 conditions and relations successfully extracted!")

    print("\n--- 2. INGESTING INTO GRAPH STORE ---")
    kg = get_graph_store()
    kg.clear()
    kg.ingest(result)
    
    conditions = kg.get_conditions_for_variable("ACCT-STAT-CD")
    print(f"Conditions found for ACCT-STAT-CD: {conditions}")
    assert len(conditions) == 2, f"Expected 2 conditions, found {len(conditions)}"
    assert "ACTIVE-ACCOUNT" in conditions, "ACTIVE-ACCOUNT condition missing!"
    assert "CLOSED-ACCOUNT" in conditions, "CLOSED-ACCOUNT condition missing!"
    print("OK: Graph Helper check: get_conditions_for_variable successfully returned Level 88 conditions!")

    print("\n--- 3. SEMANTIC EVIDENCE & BOOST GENERATION ---")
    boosts = infer_semantic_hints_from_conditions(conditions)
    print(f"Inferred boosts: {boosts}")
    assert "status" in boosts, "Category 'status' was not boosted!"
    assert boosts["status"] == 0.35, f"Expected Status boost of 0.35, got {boosts['status']}"
    print("OK: Semantic Analyzer check: Level 88 semantic evidence successfully generated with correct boosts!")

    print("\n--- 4. CONFIDENCE ENGINE INTEGRATION ---")
    normalized, breakdown, qml_applied, trace = resolve_with_confidence("ACCT-STAT-CD")
    print(f"Confidence breakdown: {breakdown}")
    assert breakdown.level88_similarity > 0.0, "level88_similarity is 0.0!"
    assert breakdown.level88_evidence_count == 2, f"Expected evidence count of 2, got {breakdown.level88_evidence_count}"
    assert breakdown.weights.get("level88") == 0.15, f"Expected level88 weight of 0.15, got {breakdown.weights.get('level88')}"
    print(f"Combined confidence: {breakdown.combined_confidence}")
    print("OK: Confidence Engine check: level88_similarity populated and combined weights applied correctly!")

    print("\n--- 5. BUSINESS RULE EXTRACTION ---")
    rules = extract_business_rules_from_level88()
    print(f"Extracted Level 88 rules: {rules}")
    assert len(rules) > 0, "No business rules extracted from Level 88!"
    rule_codes = [r["code"] for r in rules if r["field"] == "ACCT-STAT-CD"]
    assert any("Account Status may be" in c for c in rule_codes), "Expected bulleted business rule description!"
    print("OK: Business Rule check: Level 88 definition successfully transformed into formatted Business Rule!")

    print("\n--- 6. QML LABEL GENERATION ---")
    labels = generate_labels_from_level88()
    print(f"Generated QML labels: {labels}")
    assert len(labels) > 0, "No QML labels generated!"
    acct_labels = [l for l in labels if l["field"] == "ACCT-STAT-CD"]
    assert len(acct_labels) == 1, "ACCT-STAT-CD label missing!"
    assert acct_labels[0]["dominant_label"] == "Status", f"Expected dominant label 'Status', got {acct_labels[0]['dominant_label']}"
    print("OK: QML Label check: Level 88 definition successfully transformed into dominant QML label!")

    print("\n--- 7. FRONTEND PAYLOAD ---")
    state = get_superposition("ACCT-STAT-CD")
    print(f"SemanticState level88_conditions: {state.level88_conditions}")
    print(f"SemanticState level88_boosts: {state.level88_boosts}")
    assert "ACTIVE-ACCOUNT" in state.level88_conditions, "level88_conditions not exposed in SemanticState!"
    assert state.level88_boosts.get("status") == 0.35, "level88_boosts not exposed in SemanticState!"
    print("OK: Frontend Payload check: SemanticState successfully exposes Level 88 conditions and boosts!")
    
    print("\n==============================")
    print(" ALL LEVEL 88 TESTS PASSED! ")
    print("==============================")

if __name__ == "__main__":
    main()
