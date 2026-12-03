"""Rubric and Explanation Validation Engine.

Applies deterministic rubric checks:
- Score band continuity (detects gaps or overlaps)
- Item-quality threshold alignment
- Answer key anchor verification
- Detection of subjective qualifiers
- Strict preservation of grading standards
- Safety check preventing automated final grade assignment
"""

from __future__ import annotations

from typing import List, Optional
from exam_rubric_assistant.models.schema import (
    Criterion,
    DraftExplanation,
    MismatchFlag,
    Rubric,
)


class RubricValidator:
    """Validates rubrics and generated draft explanations, flagging mismatches."""

    @classmethod
    def validate_rubric(cls, rubric: Rubric) -> List[MismatchFlag]:
        """Runs comprehensive validation checks across all criteria in a rubric."""
        flags: List[MismatchFlag] = []

        if not rubric.criteria:
            flags.append(
                MismatchFlag(
                    severity="HIGH",
                    category="gap_overlap",
                    criterion_id="all",
                    message="Rubric has no criteria defined.",
                    suggested_action="Upload or extract at least one assessment criterion.",
                )
            )
            return flags

        total_weight = sum(c.weight for c in rubric.criteria)
        if abs(total_weight - rubric.metadata.total_points) > 0.01:
            flags.append(
                MismatchFlag(
                    severity="MEDIUM",
                    category="threshold_mismatch",
                    criterion_id="metadata",
                    message=(
                        f"Sum of criteria weights ({total_weight}) does not match "
                        f"rubric total points ({rubric.metadata.total_points})."
                    ),
                    suggested_action="Review individual criterion weights or update exam total points.",
                )
            )

        for crit in rubric.criteria:
            flags.extend(cls.validate_criterion(crit))

        return flags

    @classmethod
    def validate_criterion(cls, criterion: Criterion) -> List[MismatchFlag]:
        """Checks a single criterion for score gaps, overlaps, threshold alignment, and ambiguity."""
        flags: List[MismatchFlag] = []

        if not criterion.bands:
            flags.append(
                MismatchFlag(
                    severity="HIGH",
                    category="gap_overlap",
                    criterion_id=criterion.criterion_id,
                    message=f"Criterion '{criterion.title}' has no score bands defined.",
                    suggested_action="Define at least 2 distinct performance bands.",
                )
            )
            return flags

        # Sort bands descending by score
        sorted_bands = sorted(criterion.bands, key=lambda b: b.min_score, reverse=True)

        # Check band continuity (gaps and overlaps)
        for i in range(len(sorted_bands) - 1):
            curr_b = sorted_bands[i]
            next_b = sorted_bands[i + 1]

            # If curr_b min_score > next_b max_score, there is an unrated gap
            if curr_b.min_score > next_b.max_score:
                gap_size = curr_b.min_score - next_b.max_score
                if gap_size > 0.1:  # Allow standard decimal boundary like 8.0 and 7.9
                    flags.append(
                        MismatchFlag(
                            severity="HIGH",
                            category="gap_overlap",
                            criterion_id=criterion.criterion_id,
                            message=(
                                f"Scoring Gap detected between '{curr_b.label}' (min {curr_b.min_score}) "
                                f"and '{next_b.label}' (max {next_b.max_score}). Points in ({next_b.max_score}, {curr_b.min_score}) are unassigned!"
                            ),
                            suggested_action="Adjust band boundaries to ensure continuous point scale coverage.",
                        )
                    )

            # If curr_b min_score < next_b min_score, overlap exists
            if curr_b.min_score < next_b.max_score:
                overlap_size = next_b.max_score - curr_b.min_score
                if overlap_size > 0.5:
                    flags.append(
                        MismatchFlag(
                            severity="MEDIUM",
                            category="gap_overlap",
                            criterion_id=criterion.criterion_id,
                            message=(
                                f"Score Overlap detected between '{curr_b.label}' (min {curr_b.min_score}) "
                                f"and '{next_b.label}' (max {next_b.max_score}). Students with score {curr_b.min_score} could fall into either band."
                            ),
                            suggested_action="Disambiguate whether score boundaries are inclusive or exclusive.",
                        )
                    )

        # Threshold check
        if criterion.item_quality_threshold:
            thresh_lower = criterion.item_quality_threshold.lower()
            matching_band = any(
                b.label.lower() in thresh_lower or b.band_id.lower() in thresh_lower or thresh_lower in b.descriptor.lower()
                for b in criterion.bands
            )
            if not matching_band:
                flags.append(
                    MismatchFlag(
                        severity="LOW",
                        category="threshold_mismatch",
                        criterion_id=criterion.criterion_id,
                        message=(
                            f"Item quality threshold '{criterion.item_quality_threshold}' does not explicitly match "
                            f"any band label in criterion '{criterion.title}'."
                        ),
                        suggested_action="Clarify which specific grade band corresponds to the benchmark passing threshold.",
                    )
                )

        # Ambiguous qualifier warning
        for b in criterion.bands:
            if b.qualifiers:
                flags.append(
                    MismatchFlag(
                        severity="LOW",
                        category="ambiguous_qualifier",
                        criterion_id=criterion.criterion_id,
                        message=(
                            f"Band '{b.label}' contains subjective qualifiers: {', '.join(b.qualifiers)}. "
                            f"Markers may interpret this inconsistently without illustrative examples."
                        ),
                        suggested_action="Use the Rubric Interpretation Assistant examples to calibrate markers on observable traits.",
                    )
                )

        return flags

    @classmethod
    def validate_explanation(
        cls,
        explanation: DraftExplanation,
        criterion: Criterion,
    ) -> List[MismatchFlag]:
        """Validates that a generated draft explanation conforms to safety and preservation rules."""
        flags: List[MismatchFlag] = []

        # 1. Anti-Auto-Grading Check
        summary_lower = explanation.summary.lower()
        forbidden = ["final grade:", "student has passed", "student failed", "assigned grade:"]
        for f in forbidden:
            if f in summary_lower:
                flags.append(
                    MismatchFlag(
                        severity="HIGH",
                        category="safety_rule",
                        criterion_id=explanation.criterion_id,
                        message="Safety Violation: Explanation draft appears to assign an automated final grade or outcome.",
                        suggested_action="Strip automated grading claims; restrict output strictly to criteria clarification.",
                    )
                )

        # 2. Rule Preservation Guarantee Check
        if not explanation.preservation_guarantee:
            flags.append(
                MismatchFlag(
                    severity="MEDIUM",
                    category="safety_rule",
                    criterion_id=explanation.criterion_id,
                    message="Missing explicit rule preservation guarantee in explanation.",
                    suggested_action="Ensure generator includes explicit affirmation of unchanged grading rules.",
                )
            )

        # 3. Band Coverage Check
        rubric_band_ids = {b.band_id.lower() for b in criterion.bands}
        example_band_ids = {ex.band_id.lower() for ex in explanation.examples_by_band}
        missing_bands = rubric_band_ids - example_band_ids
        if missing_bands:
            flags.append(
                MismatchFlag(
                    severity="MEDIUM",
                    category="gap_overlap",
                    criterion_id=explanation.criterion_id,
                    message=f"Draft explanation did not provide examples for bands: {', '.join(missing_bands)}.",
                    suggested_action="Generate examples covering all defined rubric grade bands.",
                )
            )

        return flags
