"""Level 88 semantic analyzer — extracts semantic hints from condition names."""

from __future__ import annotations

import re
import numpy as np

from app.semantic.embeddings import embed_entity, embed_meaning, cosine_similarity, cosine_to_unit
from app.semantic.token_analyzer import tokenize_identifier

CONCEPTS = {
    "Status": ("Status", "status", 0.35),
    "State": ("State", "status", 0.35),
    "Classification": ("Classification", "classification", 0.10),
    "Category": ("Category", "classification", 0.10),
    "Control": ("Control", "control", 0.20),
    "Metric": ("Metric", "metric", 0.20),
    "Identifier": ("Identifier", "identifier", 0.15),
    "Temporal": ("Temporal", "temporal", 0.15),
}

STAGE2_KEYWORDS = {
    "status": {"ACTIVE", "OPEN", "CLOSED", "BLOCKED", "PENDING", "SUSPENDED"},
    "classification": {"GOLD", "SILVER", "BRONZE", "PREMIUM", "STANDARD"},
    "control": {"ERROR", "VALID", "INVALID", "SUCCESS", "FAILED"},
    "metric": {"LOW", "MEDIUM", "HIGH"},
}


def infer_semantic_hints_from_conditions(conditions: list[str]) -> dict[str, float]:
    boosts: dict[str, float] = {}
    if not conditions:
        return boosts

    # Stage 1: Embedding-based similarity
    stage1_success = False
    for cond in conditions:
        cond_upper = cond.upper()
        clean_cond = re.sub(r"-(ACCOUNT|CD|CODE|FLAG|FLG|CD)$", "", cond_upper)
        
        try:
            cond_vec = embed_entity(clean_cond, "condition_name")
            best_cat = None
            best_sim = 0.0
            best_boost = 0.0
            
            for concept_label, (lbl, cat, default_boost) in CONCEPTS.items():
                concept_vec = embed_meaning(lbl, cat)
                sim = cosine_to_unit(cosine_similarity(cond_vec, concept_vec))
                if sim > best_sim:
                    best_sim = sim
                    best_cat = cat
                    best_boost = default_boost
            
            if best_sim >= 0.72:
                stage1_success = True
                boosts[best_cat] = max(boosts.get(best_cat, 0.0), best_boost)
                
                if best_cat == "control":
                    boosts["status"] = max(boosts.get("status", 0.0), 0.20)
                elif best_cat == "metric":
                    boosts["classification"] = max(boosts.get("classification", 0.0), 0.15)
        except Exception:
            pass

    if stage1_success:
        return boosts

    # Stage 2: Keyword fallback
    for cond in conditions:
        tokens = tokenize_identifier(cond)
        for token in tokens:
            for cat, keywords in STAGE2_KEYWORDS.items():
                if token in keywords:
                    if cat == "status":
                        boosts["status"] = max(boosts.get("status", 0.0), 0.35)
                    elif cat == "classification":
                        boosts["classification"] = max(boosts.get("classification", 0.0), 0.10)
                    elif cat == "control":
                        boosts["control"] = max(boosts.get("control", 0.0), 0.20)
                        boosts["status"] = max(boosts.get("status", 0.0), 0.20)
                    elif cat == "metric":
                        boosts["metric"] = max(boosts.get("metric", 0.0), 0.20)
                        boosts["classification"] = max(boosts.get("classification", 0.0), 0.15)
                        
    return boosts
