"""Unit and Integration Tests for Exam Rubric Interpretation Assistant.

Verifies:
1. JSON and Markdown Rubric Parsing
2. TF-IDF Benchmark Evidence Retrieval
3. Rule-Based and API-Integrated Explanation Generation
4. Validation and Mismatch Detection (gaps, overlaps, subjective qualifiers)
5. Reviewer Checklist and Safety Gate (no final grade assignment without human sign-off)
"""

import os
import sys
import pytest

# Add src to path
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, ".."))
src_dir = os.path.join(project_root, "src")
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

from exam_rubric_assistant.models.schema import (
    Criterion,
    GradeBand,
    Rubric,
    RubricMetadata,
    ChecklistItemStatus,
)
from exam_rubric_assistant.parsers.rubric_parser import RubricParser
from exam_rubric_assistant.retrieval.evidence_retriever import EvidenceRetriever
from exam_rubric_assistant.generators.rule_based_generator import RuleBasedGenerator
from exam_rubric_assistant.generators.api_generator import APIGenerator
from exam_rubric_assistant.validators.rubric_validator import RubricValidator
from exam_rubric_assistant.review.checklist_service import ChecklistService


@pytest.fixture
def sample_rubric() -> Rubric:
    """Provides a valid test rubric with 2 criteria and well-defined bands."""
    bands1 = [
        GradeBand(band_id="A", label="Exemplary", min_score=8.5, max_score=10.0, descriptor="Flawless code with optimal efficiency.", qualifiers=["flawless", "optimal"]),
        GradeBand(band_id="B", label="Proficient", min_score=6.5, max_score=8.4, descriptor="Good code with minor bugs.", qualifiers=["good", "minor"]),
        GradeBand(band_id="C", label="Developing", min_score=0.0, max_score=6.4, descriptor="Incomplete implementation with poor logic.", qualifiers=["poor"]),
    ]
    crit1 = Criterion(
        criterion_id="crit-1",
        title="Correctness",
        description="Evaluates accuracy of logic",
        weight=10.0,
        bands=bands1,
        item_quality_threshold="Proficient passes benchmark",
        answer_key_anchors=["Base case return 1"],
    )

    bands2 = [
        GradeBand(band_id="A", label="Exemplary", min_score=8.0, max_score=10.0, descriptor="Thorough documentation.", qualifiers=["thorough"]),
        GradeBand(band_id="B", label="Proficient", min_score=0.0, max_score=7.9, descriptor="Adequate comments.", qualifiers=["adequate"]),
    ]
    crit2 = Criterion(
        criterion_id="crit-2",
        title="Documentation",
        description="Evaluates inline commentary",
        weight=10.0,
        bands=bands2,
    )

    metadata = RubricMetadata(
        exam_id="TEST-101",
        title="Unit Test Rubric",
        subject="CS",
        total_points=20.0,
    )
    return Rubric(metadata=metadata, criteria=[crit1, crit2])


def test_rubric_json_parsing():
    sample_json = """
    {
      "metadata": {
        "exam_id": "MATH-200",
        "title": "Calculus Exam",
        "subject": "Mathematics",
        "total_points": 20.0
      },
      "criteria": [
        {
          "criterion_id": "calc-crit-1",
          "title": "Integration by Parts",
          "weight": 20.0,
          "bands": [
            {
              "band_id": "band-high",
              "label": "High",
              "min_score": 16.0,
              "max_score": 20.0,
              "descriptor": "Clean algebraic execution with correct constant."
            },
            {
              "band_id": "band-low",
              "label": "Low",
              "min_score": 0.0,
              "max_score": 15.9,
              "descriptor": "Failed substitution."
            }
          ]
        }
      ]
    }
    """
    rubric = RubricParser.parse_json(sample_json)
    assert rubric.metadata.exam_id == "MATH-200"
    assert len(rubric.criteria) == 1
    assert len(rubric.criteria[0].bands) == 2


def test_rubric_markdown_parsing():
    sample_md = """
# Physics 101 Midterm (PHYS-101)
Subject: Physics
Total Points: 30

## 1. Kinematics Problem Solving
Calculates trajectory and velocity vectors.
Threshold: Proficient (15-20 pts)
Answer Key: Terminal velocity equation v_t = sqrt(2mg/rhoAC_d)

| Score | Band | Descriptor |
| 21-30 | Advanced | Excellent derivation with no arithmetic errors |
| 15-20 | Proficient | Accurate methodology with minor rounding error |
| 0-14 | Beginning | Misapplied kinematic equation |
    """
    rubric = RubricParser.parse_markdown(sample_md)
    assert rubric.metadata.exam_id == "PHYS-101"
    assert len(rubric.criteria) == 1
    crit = rubric.criteria[0]
    assert len(crit.bands) == 3
    assert crit.item_quality_threshold is not None


def test_evidence_retriever():
    retriever = EvidenceRetriever()
    evidence_path = os.path.join(project_root, "data", "benchmark_evidence", "benchmark_samples.json")
    loaded = retriever.load_from_json(evidence_path)
    assert loaded > 0

    results = retriever.search("graph cycle visited dfs", top_k=2)
    assert len(results) > 0
    assert results[0].relevance_score > 0.0


def test_rule_based_generator(sample_rubric):
    crit = sample_rubric.criteria[0]
    draft = RuleBasedGenerator.generate_explanation(crit)

    assert draft.criterion_id == crit.criterion_id
    assert draft.generator_mode == "rule_based"
    assert len(draft.examples_by_band) == len(crit.bands)
    assert "Grading rules" in draft.preservation_guarantee

    # Verify observable indicators are created
    ex = draft.examples_by_band[0]
    assert len(ex.positive_indicators) > 0
    assert len(ex.negative_indicators) > 0
    assert len(ex.concrete_scenario) > 0
    assert len(ex.distinction_from_adjacent) > 0


def test_api_generator_mock_mode(sample_rubric):
    crit = sample_rubric.criteria[0]
    gen = APIGenerator()
    draft, logs = gen.generate_explanation(crit, force_mock=True)

    assert draft.criterion_id == crit.criterion_id
    assert draft.generator_mode == "api_integrated"
    assert len(draft.examples_by_band) == len(crit.bands)
    assert len(logs) > 0


def test_validator_detects_scoring_gap():
    # Intentionally introduce a gap between 6.0 and 8.0
    gap_bands = [
        GradeBand(band_id="A", label="High", min_score=8.0, max_score=10.0, descriptor="High tier"),
        GradeBand(band_id="B", label="Low", min_score=0.0, max_score=6.0, descriptor="Low tier"),
    ]
    crit = Criterion(criterion_id="gap-crit", title="Gap Test", weight=10.0, bands=gap_bands)
    rubric = Rubric(metadata=RubricMetadata(exam_id="GAP-1", title="Gap Rubric", total_points=10.0), criteria=[crit])

    flags = RubricValidator.validate_rubric(rubric)
    gap_flags = [f for f in flags if f.category == "gap_overlap"]
    assert len(gap_flags) > 0
    assert "Scoring Gap detected" in gap_flags[0].message


def test_checklist_service_blocks_premature_finalization(sample_rubric):
    drafts = {c.criterion_id: RuleBasedGenerator.generate_explanation(c) for c in sample_rubric.criteria}
    checklist = ChecklistService.generate_checklist(sample_rubric, drafts)

    assert checklist.final_grade_assignment_blocked is True
    assert checklist.is_fully_reviewed is False

    # Attempting to finalize should fail
    success, msg = ChecklistService.finalize_review(checklist, reviewer_name="Dr. Smith")
    assert success is False
    assert "pending" in msg.lower()

    # Confirm all items
    for item in checklist.items:
        ChecklistService.update_item_status(checklist, item.item_id, ChecklistItemStatus.CONFIRMED)

    # Now finalize should succeed
    success, msg = ChecklistService.finalize_review(checklist, reviewer_name="Dr. Smith")
    assert success is True
    assert checklist.is_fully_reviewed is True
    assert checklist.reviewer_name == "Dr. Smith"
