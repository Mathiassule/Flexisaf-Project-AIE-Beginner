"""Core data models for Exam Rubric Interpretation Assistant.

Guiding principle:
- Converts marking criteria into clarifying examples and guidance WITHOUT changing grading rules.
- Strictly guards against automatic final grade assignment: human review is required.
"""

from __future__ import annotations

import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, model_validator


class GradeBand(BaseModel):
    """Represents a score band / performance level within a criterion."""
    band_id: str = Field(..., description="Unique identifier for the band, e.g. 'A', 'Proficient', '3-4'")
    label: str = Field(..., description="Descriptive label e.g. 'Excellent', 'Developing'")
    min_score: float = Field(..., description="Minimum points or percentage for this band")
    max_score: float = Field(..., description="Maximum points or percentage for this band")
    descriptor: str = Field(..., description="Official descriptor text from the rubric")
    qualifiers: List[str] = Field(default_factory=list, description="Extracted qualifiers such as 'thoroughly', 'partially', 'consistently'")

    @model_validator(mode="after")
    def validate_score_range(self) -> GradeBand:
        if self.min_score > self.max_score:
            raise ValueError(f"min_score ({self.min_score}) cannot exceed max_score ({self.max_score}) in band {self.band_id}")
        return self


class Criterion(BaseModel):
    """A distinct assessment criterion / dimension of evaluation."""
    criterion_id: str = Field(..., description="Unique criterion ID, e.g. 'crit-1'")
    title: str = Field(..., description="Title of the criterion, e.g. 'Code Correctness & Edge Cases'")
    description: str = Field(default="", description="Detailed scope of what is assessed")
    weight: float = Field(default=1.0, description="Weighting factor or max points for this criterion")
    bands: List[GradeBand] = Field(default_factory=list, description="Performance levels / score bands")
    item_quality_threshold: Optional[str] = Field(
        default=None,
        description="Minimum acceptable threshold / standard to pass or achieve benchmark"
    )
    answer_key_anchors: List[str] = Field(
        default_factory=list,
        description="Official key facts, reference formulas, or test cases that must hold true"
    )


class RubricMetadata(BaseModel):
    """Metadata regarding exam course, author, and version."""
    exam_id: str = Field(..., description="Course code or exam identifier, e.g. 'CS101-Midterm'")
    title: str = Field(..., description="Human-readable title")
    subject: str = Field(default="General", description="Discipline / Subject area")
    total_points: float = Field(default=100.0, description="Total possible points")
    author: Optional[str] = Field(default=None, description="Instructor or rubric author")
    version: str = Field(default="1.0", description="Rubric version")
    strict_rule_preservation: bool = Field(
        default=True,
        description="Enforces that AI explanations cannot modify or relax scoring standards"
    )


class Rubric(BaseModel):
    """Top-level rubric container representing the uploaded document."""
    metadata: RubricMetadata
    criteria: List[Criterion] = Field(default_factory=list)
    general_guidance: Optional[str] = Field(
        default=None,
        description="General instructions, academic integrity policies, or grading conventions"
    )

    def get_criterion(self, criterion_id: str) -> Optional[Criterion]:
        for c in self.criteria:
            if c.criterion_id == criterion_id:
                return c
        return None


class RetrievedEvidence(BaseModel):
    """Historical benchmark example, past marking note, or syllabus anchor retrieved for grounding."""
    evidence_id: str
    source_type: str = Field(..., description="'past_exam', 'course_notes', 'exemplar_answer', 'marking_standard'")
    title: str
    content: str
    relevance_score: float = Field(default=0.0)
    matched_criterion_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ClarifyingExample(BaseModel):
    """A concrete example illustrating how a descriptor maps to observable student work."""
    band_id: str
    band_label: str
    positive_indicators: List[str] = Field(
        default_factory=list,
        description="Concrete things markers should look for in student work"
    )
    negative_indicators: List[str] = Field(
        default_factory=list,
        description="Common pitfalls or omissions that lower the score to this band"
    )
    concrete_scenario: str = Field(
        ...,
        description="Realistic student response snippet or work sample illustrating this band"
    )
    distinction_from_adjacent: str = Field(
        ...,
        description="Specific boundary differentiator explaining why this is not one band higher or lower"
    )


class DraftExplanation(BaseModel):
    """AI or Rule-based generated explanation for a specific criterion."""
    criterion_id: str
    criterion_title: str
    generator_mode: str = Field(..., description="'rule_based' or 'api_integrated'")
    summary: str = Field(..., description="Plain-language breakdown of the marking standard")
    examples_by_band: List[ClarifyingExample] = Field(default_factory=list)
    retrieved_evidence_used: List[RetrievedEvidence] = Field(default_factory=list)
    preservation_guarantee: str = Field(
        default="Grading rules, thresholds, and score ranges remain strictly unaltered.",
        description="Explicit guarantee that scoring standards have not been changed"
    )
    flagged_ambiguities: List[str] = Field(
        default_factory=list,
        description="Ambiguities or subjective wording detected in original rubric that need human reviewer care"
    )
    created_at: datetime.datetime = Field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc))


class MismatchFlag(BaseModel):
    """Flags detected discrepancies between descriptors, bands, evidence, or thresholds."""
    severity: str = Field(..., description="'HIGH', 'MEDIUM', 'LOW'")
    category: str = Field(..., description="'gap_overlap', 'threshold_mismatch', 'ambiguous_qualifier', 'safety_rule'")
    criterion_id: str
    message: str
    suggested_action: str


class ChecklistItemStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    OVERRIDDEN = "overridden"


class ReviewerChecklistItem(BaseModel):
    """An individual check item requiring human marker sign-off."""
    item_id: str
    criterion_id: str
    category: str = Field(..., description="'descriptor_clarity', 'band_boundary', 'evidence_grounding', 'no_auto_grade_enforcement'")
    prompt_for_reviewer: str
    guidance: str
    status: ChecklistItemStatus = ChecklistItemStatus.PENDING
    reviewer_notes: Optional[str] = None
    reviewer_override: Optional[str] = None


class HumanReviewChecklist(BaseModel):
    """The mandatory human review checklist. Final grades cannot be finalized without completing this."""
    checklist_id: str
    rubric_id: str
    items: List[ReviewerChecklistItem] = Field(default_factory=list)
    is_fully_reviewed: bool = False
    reviewer_name: Optional[str] = None
    final_human_signoff_timestamp: Optional[datetime.datetime] = None
    final_grade_assignment_blocked: bool = Field(
        default=True,
        description="Safety lock: True prevents any automated grading pipeline from finalizing grades."
    )

    def check_completion(self) -> bool:
        """Returns True if every checklist item has been reviewed (not pending)."""
        if not self.items:
            return False
        all_done = all(item.status != ChecklistItemStatus.PENDING for item in self.items)
        self.is_fully_reviewed = all_done
        return all_done


class AuditLogEntry(BaseModel):
    """Audit trail logging AI generation, validation results, and human overrides."""
    log_id: str
    timestamp: datetime.datetime = Field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc))
    event_type: str = Field(..., description="'rubric_uploaded', 'criteria_extracted', 'explanation_drafted', 'validation_failed', 'human_override'")
    details: Dict[str, Any] = Field(default_factory=dict)
    actor: str = Field(default="system", description="'system', 'rule_engine', 'api_generator', or reviewer name")
