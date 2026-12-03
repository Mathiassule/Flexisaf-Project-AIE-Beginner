"""Automated CLI Demonstration for Exam Rubric Interpretation Assistant.

Demonstrates the 4 core steps:
1. Rubric Upload (CS Algorithms and History Essay)
2. Criteria Extraction & Mismatch Validation
3. Explanation Draft (Rule-Based and API-Integrated with Benchmark Evidence Grounding)
4. Reviewer Checklist & Human Sign-off (Enforcing anti-auto-grading)
"""

from __future__ import annotations

import os
import sys

# Ensure UTF-8 output encoding for Windows consoles
if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

# Ensure src is in python path
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, ".."))
src_dir = os.path.join(project_root, "src")
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

from exam_rubric_assistant.generators.api_generator import APIGenerator
from exam_rubric_assistant.generators.rule_based_generator import RuleBasedGenerator
from exam_rubric_assistant.models.schema import ChecklistItemStatus
from exam_rubric_assistant.parsers.rubric_parser import RubricParser
from exam_rubric_assistant.retrieval.evidence_retriever import EvidenceRetriever
from exam_rubric_assistant.review.checklist_service import ChecklistService
from exam_rubric_assistant.validators.rubric_validator import RubricValidator


def print_banner(text: str):
    print("\n" + "=" * 80)
    print(f" {text}")
    print("=" * 80)


def main():
    print_banner("EXAM RUBRIC INTERPRETATION ASSISTANT - E2E DEMO")
    print("Guiding Principle: Translate criteria into examples WITHOUT altering grading rules.")
    print("Safety Constraint: Never assign final student grades without human review.\n")

    # ---------------------------------------------------------
    # STEP 1: RUBRIC UPLOAD
    # ---------------------------------------------------------
    print_banner("STEP 1: RUBRIC UPLOAD")
    rubric_path = os.path.join(project_root, "data", "sample_rubrics", "cs_algorithms_rubric.json")
    print(f"Loading rubric from: {rubric_path}")
    with open(rubric_path, "r", encoding="utf-8") as f:
        content = f.read()

    rubric = RubricParser.parse_json(content)
    print(f"✓ Successfully Loaded Rubric: '{rubric.metadata.title}'")
    print(f"  Exam ID: {rubric.metadata.exam_id} | Subject: {rubric.metadata.subject} | Points: {rubric.metadata.total_points}")
    print(f"  Criteria Count: {len(rubric.criteria)}")

    # ---------------------------------------------------------
    # STEP 2: CRITERIA EXTRACTION & VALIDATION
    # ---------------------------------------------------------
    print_banner("STEP 2: CRITERIA EXTRACTION & VALIDATION")
    for i, crit in enumerate(rubric.criteria):
        print(f"\nCriterion {i+1}: {crit.title} (Weight: {crit.weight} pts)")
        print(f"  Threshold: {crit.item_quality_threshold or 'N/A'}")
        print(f"  Bands Count: {len(crit.bands)}")
        for b in crit.bands:
            print(f"    - Band [{b.band_id}] {b.label}: {b.min_score} - {b.max_score} pts")
            if b.qualifiers:
                print(f"      Qualifiers detected: {b.qualifiers}")

    # Validate Rubric
    flags = RubricValidator.validate_rubric(rubric)
    print(f"\nValidation Findings: {len(flags)} items detected.")
    for f in flags:
        print(f"  [{f.severity}] {f.category} in '{f.criterion_id}': {f.message}")

    # ---------------------------------------------------------
    # STEP 3: EXPLANATION DRAFT & EXEMPLIFICATION
    # ---------------------------------------------------------
    print_banner("STEP 3: EXPLANATION DRAFT & EXEMPLIFICATION")

    # Load benchmark evidence
    evidence_path = os.path.join(project_root, "data", "benchmark_evidence", "benchmark_samples.json")
    retriever = EvidenceRetriever()
    loaded_ev = retriever.load_from_json(evidence_path)
    print(f"Loaded {loaded_ev} benchmark evidence items into TF-IDF index.")

    explanations = {}
    for crit in rubric.criteria:
        # Retrieve benchmark evidence for this criterion
        retrieved = retriever.retrieve_for_criterion(crit, top_k=2)
        print(f"\nGenerating Guidance for Criterion: '{crit.title}'")
        print(f"  Retrieved {len(retrieved)} benchmark references:")
        for r in retrieved:
            print(f"    * [{r.source_type}] {r.title} (Score: {r.relevance_score})")

        # Generate Rule-Based Explanation
        draft = RuleBasedGenerator.generate_explanation(crit, retrieved)
        explanations[crit.criterion_id] = draft

        print(f"  Plain Summary: {draft.summary}")
        print(f"  Rule Preservation Guarantee: {draft.preservation_guarantee}")
        print("  Sample Band Example (Exemplary):")
        ex_band = draft.examples_by_band[0]
        print(f"    Positive Indicators: {ex_band.positive_indicators[:2]}")
        print(f"    Scenario: {ex_band.concrete_scenario}")
        print(f"    Boundary Distinction: {ex_band.distinction_from_adjacent}")

    # Also demonstrate API Generator with Mock/LLM fallback
    print("\n--- Demonstrating API Generator Mode ---")
    api_gen = APIGenerator()
    api_draft, logs = api_gen.generate_explanation(rubric.criteria[0], retrieved_evidence=[])
    print(f"API Generator Output Mode: {api_draft.generator_mode}")
    print(f"Summary: {api_draft.summary}")
    print(f"Preservation Guarantee: {api_draft.preservation_guarantee}")

    # ---------------------------------------------------------
    # STEP 4: REVIEWER CHECKLIST & HUMAN SIGN-OFF
    # ---------------------------------------------------------
    print_banner("STEP 4: REVIEWER CHECKLIST & HUMAN SIGN-OFF")
    checklist = ChecklistService.generate_checklist(rubric, explanations, flags)
    print(f"Generated Checklist ID: {checklist.checklist_id}")
    print(f"Total Checklist Items: {len(checklist.items)}")
    print(f"Final Grade Assignment Blocked: {checklist.final_grade_assignment_blocked} (SAFETY LOCK)")

    for item in checklist.items:
        print(f"  - [{item.status.value.upper()}] {item.category}: {item.prompt_for_reviewer[:65]}...")

    # Try to finalize without reviewing (Expect rejection)
    print("\nAttempting to finalize review without resolving items...")
    success, msg = ChecklistService.finalize_review(checklist, reviewer_name="Prof. Turing")
    print(f"  Result: Success={success} | Message='{msg}'")

    # Simulate Human Reviewer reviewing and signing off
    print("\nSimulating Human Reviewer completing checklist items...")
    for item in checklist.items:
        ChecklistService.update_item_status(
            checklist,
            item_id=item.item_id,
            new_status=ChecklistItemStatus.CONFIRMED,
            reviewer_notes="Verified against course syllabus standard.",
        )

    # Now finalize review
    success, msg = ChecklistService.finalize_review(checklist, reviewer_name="Prof. Alan Turing")
    print(f"  Final Sign-off Result: Success={success}")
    print(f"  Outcome: {msg}")
    print(f"  Sign-off Timestamp: {checklist.final_human_signoff_timestamp}")
    print(f"  Architectural Safety Lock (Anti-Auto-Grading): {checklist.final_grade_assignment_blocked}")

    print_banner("DEMO COMPLETED SUCCESSFULLY!")


if __name__ == "__main__":
    main()
