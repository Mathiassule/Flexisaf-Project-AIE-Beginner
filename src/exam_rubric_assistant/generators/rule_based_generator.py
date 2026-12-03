"""Rule-Based Rubric Explanation Generator.

Converts marking criteria into concrete observable examples, positive/negative indicators,
and boundary distinctions using deterministic linguistic patterns, answer keys,
and threshold logic WITHOUT altering grading boundaries.
"""

from __future__ import annotations

import re
from typing import List, Optional
from exam_rubric_assistant.models.schema import (
    ClarifyingExample,
    Criterion,
    DraftExplanation,
    GradeBand,
    RetrievedEvidence,
)


class RuleBasedGenerator:
    """Applies rule-based heuristic synthesis to create rubric explanations and examples."""

    @classmethod
    def generate_explanation(
        cls,
        criterion: Criterion,
        retrieved_evidence: Optional[List[RetrievedEvidence]] = None,
    ) -> DraftExplanation:
        """Generates a complete draft explanation for a single criterion."""
        evidence_list = retrieved_evidence or []
        summary = cls._generate_summary(criterion)
        examples_by_band: List[ClarifyingExample] = []

        sorted_bands = sorted(criterion.bands, key=lambda b: b.min_score, reverse=True)

        for i, band in enumerate(sorted_bands):
            higher_band = sorted_bands[i - 1] if i > 0 else None
            lower_band = sorted_bands[i + 1] if i < len(sorted_bands) - 1 else None

            pos_ind = cls._extract_positive_indicators(band, criterion)
            neg_ind = cls._extract_negative_indicators(band, criterion)
            scenario = cls._synthesize_scenario(band, criterion, evidence_list)
            distinction = cls._differentiate_boundary(band, higher_band, lower_band)

            examples_by_band.append(
                ClarifyingExample(
                    band_id=band.band_id,
                    band_label=band.label,
                    positive_indicators=pos_ind,
                    negative_indicators=neg_ind,
                    concrete_scenario=scenario,
                    distinction_from_adjacent=distinction,
                )
            )

        ambiguities = cls._detect_ambiguities(criterion)

        return DraftExplanation(
            criterion_id=criterion.criterion_id,
            criterion_title=criterion.title,
            generator_mode="rule_based",
            summary=summary,
            examples_by_band=examples_by_band,
            retrieved_evidence_used=evidence_list,
            preservation_guarantee="Grading rules, thresholds, and score ranges remain strictly unaltered. Rule-based synthesis applied.",
            flagged_ambiguities=ambiguities,
        )

    @classmethod
    def _generate_summary(cls, criterion: Criterion) -> str:
        base = f"Evaluates students on '{criterion.title}'"
        if criterion.description:
            base += f", focusing specifically on {criterion.description.rstrip('.')}"
        if criterion.item_quality_threshold:
            base += f". Passing threshold benchmark requires: {criterion.item_quality_threshold}"
        if criterion.answer_key_anchors:
            anchors_preview = "; ".join(criterion.answer_key_anchors[:2])
            base += f". Key anchors evaluated: {anchors_preview}."
        else:
            base += "."
        return base

    @classmethod
    def _extract_positive_indicators(cls, band: GradeBand, criterion: Criterion) -> List[str]:
        indicators = []
        desc = band.descriptor.lower()

        # Check for anchors fulfillment in higher bands
        if band.min_score >= 0.7 * (criterion.weight or 10.0):
            if criterion.answer_key_anchors:
                indicators.append(f"Correctly demonstrates core anchors: {', '.join(criterion.answer_key_anchors[:2])}")
            indicators.append("Presents sound reasoning with fully coherent justification")
            indicators.append(f"Satisfies descriptor condition: '{band.descriptor}'")
        elif band.min_score >= 0.4 * (criterion.weight or 10.0):
            indicators.append("Demonstrates functional baseline knowledge with basic requirements met")
            if criterion.answer_key_anchors:
                indicators.append(f"Partially reflects expected anchor elements: {criterion.answer_key_anchors[0]}")
            indicators.append(f"Meets intermediate criteria: '{band.descriptor}'")
        else:
            indicators.append("Minimal attempt shown; recognizes domain terminology or problem framing")
            indicators.append("Basic initial step attempted, though incomplete")

        # Extract qualifier indicators
        if band.qualifiers:
            indicators.append(f"Observable evidence matches rubric qualifiers: {', '.join(band.qualifiers)}")

        return indicators

    @classmethod
    def _extract_negative_indicators(cls, band: GradeBand, criterion: Criterion) -> List[str]:
        negatives = []
        desc = band.descriptor.lower()

        if band.min_score >= 0.7 * (criterion.weight or 10.0):
            negatives.append("Lacks minor formatting polish, but has NO substantial conceptual flaws")
            negatives.append("Fails to earn top marks only if minor edge cases or subtle extensions are omitted")
        elif band.min_score >= 0.4 * (criterion.weight or 10.0):
            negatives.append("Incomplete justification or omission of secondary edge-case considerations")
            negatives.append("Minor conceptual inaccuracies that do not completely undermine the core result")
            if criterion.item_quality_threshold:
                negatives.append(f"May barely meet or slightly wobble against threshold: '{criterion.item_quality_threshold}'")
        else:
            negatives.append("Major conceptual fallacies or direct contradictions of foundational principles")
            negatives.append("Critical answer key components entirely omitted")
            if criterion.answer_key_anchors:
                negatives.append(f"Failed to address anchor: {criterion.answer_key_anchors[0]}")

        return negatives

    @classmethod
    def _synthesize_scenario(
        cls,
        band: GradeBand,
        criterion: Criterion,
        evidence_list: List[RetrievedEvidence],
    ) -> str:
        """Synthesizes a realistic student response sample based on score level and evidence."""
        # Check if benchmark evidence has matching exemplars
        for ev in evidence_list:
            if band.band_id.lower() in ev.content.lower() or band.label.lower() in ev.content.lower():
                snippet = ev.content[:240].strip()
                return f"[Benchmark Exemplar Grounded]: {snippet}..."

        # Heuristic scenario synthesis
        crit_subject = criterion.title.lower()
        if "code" in crit_subject or "program" in crit_subject or "algorithm" in crit_subject:
            if band.min_score >= 0.7 * (criterion.weight or 10.0):
                return (
                    f"Student implementation cleanly handles nominal cases, properly guards against "
                    f"empty/null inputs, uses correct data structures, and comments critical invariants. "
                    f"Score awarded: {band.min_score}-{band.max_score} pts."
                )
            elif band.min_score >= 0.4 * (criterion.weight or 10.0):
                return (
                    f"Student solution passes main test cases and exhibits correct overall logic, but "
                    f"omits error handling for boundary inputs (e.g. 0 or negative numbers) or has suboptimal O(N^2) complexity. "
                    f"Score awarded: {band.min_score}-{band.max_score} pts."
                )
            else:
                return (
                    f"Student code contains syntax errors or fatal runtime exceptions on base inputs, "
                    f"failing to implement the core algorithm structure. Score awarded: {band.min_score}-{band.max_score} pts."
                )
        elif "essay" in crit_subject or "analysis" in crit_subject or "argument" in crit_subject:
            if band.min_score >= 0.7 * (criterion.weight or 10.0):
                return (
                    f"Student establishes a clear thesis statement, synthesizes multiple primary sources, "
                    f"and anticipates counterarguments with precise textual citations. Score: {band.min_score}-{band.max_score} pts."
                )
            elif band.min_score >= 0.4 * (criterion.weight or 10.0):
                return (
                    f"Student provides a coherent argument with supporting evidence, but description outweighs "
                    f"critical analysis and some claims lack direct citation. Score: {band.min_score}-{band.max_score} pts."
                )
            else:
                return (
                    f"Student offers unsubstantiated assertions without textual evidence, disorganized paragraphs, "
                    f"and fails to answer the central prompt. Score: {band.min_score}-{band.max_score} pts."
                )
        else:
            return (
                f"Student response illustrates '{band.label}': Directly satisfies '{band.descriptor}' "
                f"within the score range [{band.min_score} - {band.max_score}]. Demonstrates expected competence."
            )

    @classmethod
    def _differentiate_boundary(
        cls,
        current: GradeBand,
        higher: Optional[GradeBand],
        lower: Optional[GradeBand],
    ) -> str:
        """Differentiates this band from immediately higher and lower bands."""
        parts = []
        if higher:
            parts.append(
                f"Below '{higher.label}' ({higher.min_score}-{higher.max_score}) because: "
                f"Lacks the comprehensive depth or edge-case rigor required for top-tier execution."
            )
        else:
            parts.append("Highest tier: Represents exemplary mastery with no remaining substantive deficiencies.")

        if lower:
            parts.append(
                f"Above '{lower.label}' ({lower.min_score}-{lower.max_score}) because: "
                f"Successfully meets the foundational requirements and avoids the critical omissions of lower bands."
            )
        else:
            parts.append("Lowest tier: Reflects unsatisfactory attempt or pervasive fundamental errors.")

        return " | ".join(parts)

    @classmethod
    def _detect_ambiguities(cls, criterion: Criterion) -> List[str]:
        """Detects subjective terms and potential grading inconsistencies in the rubric."""
        ambiguities = []
        for b in criterion.bands:
            if b.qualifiers:
                ambiguities.append(
                    f"Band '{b.label}' uses subjective qualifiers: {', '.join(b.qualifiers)}. "
                    f"Markers should calibrate on concrete indicators rather than subjective impressions."
                )
        return ambiguities
