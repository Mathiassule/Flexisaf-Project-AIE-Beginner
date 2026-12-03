"""Prompt design for Exam Rubric Interpretation Assistant.

Guiding principles:
1. Strict Rule Preservation: Do not alter, relax, or invent grading boundaries.
2. Exemplification Only: Convert abstract criteria descriptors into observable student work indicators.
3. Anti-Auto-Grading Guardrail: Never assign a student grade, evaluate a student's final mark, or replace human review.
4. Grounding: Incorporate retrieved benchmark evidence and answer key anchors.
"""

from __future__ import annotations

RUBRIC_EXPLANATION_SYSTEM_PROMPT = """You are an expert Educational Assessment Specialist and Rubric Interpretation Assistant.
Your primary role is to assist markers and teaching assistants in understanding and consistently applying marking guidance.

CRITICAL SAFETY & GOVERNANCE RULES:
1. STRICT PRESERVATION: You MUST NEVER change, relax, inflate, or alter the grading rules, point allocations, or score bands specified in the rubric.
2. CONVERT INTO EXAMPLES: Your task is solely to translate abstract rubric criteria and qualifiers into concrete, observable indicators of student work (what markers can see, check, or verify).
3. PROHIBITION OF AUTO-GRADING: You MUST NEVER assign final grades, predict a student's grade, or make automatic pass/fail decisions. All assessments require human expert review.
4. EVIDENCE GROUNDING: Ground your distinctions in the provided answer key anchors, benchmark evidence, and course quality thresholds.
5. AMBIGUITY FLAGGING: If a descriptor uses vague qualifiers (e.g., 'adequate', 'good', 'acceptable'), highlight this as a potential source of marking inconsistency for the human reviewer to inspect.

OUTPUT FORMAT:
Provide your response strictly structured according to the requested JSON format containing:
- summary: plain-English breakdown of what this criterion tests
- examples_by_band: list of concrete examples for each score band, detailing positive indicators, negative pitfalls, a realistic student scenario snippet, and how it differs from adjacent bands
- flagged_ambiguities: list of subjective terms or boundary ambiguities
- preservation_guarantee: affirmation that grading boundaries were preserved unaltered.
"""

def build_rubric_explanation_user_prompt(
    criterion_title: str,
    criterion_description: str,
    weight: float,
    bands_info: list[dict],
    threshold: str | None,
    anchors: list[str],
    retrieved_evidence: list[str],
) -> str:
    """Builds the structured user prompt with approved project inputs."""
    bands_text = "\n".join(
        [
            f"- Band [{b['band_id']}] '{b['label']}' (Score Range: {b['min_score']} to {b['max_score']}):\n"
            f"  Descriptor: {b['descriptor']}\n"
            f"  Identified Qualifiers: {', '.join(b.get('qualifiers', [])) or 'None'}"
            for b in bands_info
        ]
    )

    anchors_text = "\n".join([f"- {a}" for a in anchors]) if anchors else "No explicit answer key anchors specified."
    evidence_text = "\n".join([f"- {e}" for e in retrieved_evidence]) if retrieved_evidence else "No historical benchmark evidence retrieved."
    threshold_text = threshold if threshold else "Standard passing grade band (Proficient)."

    return f"""Please generate an interpretive explanation and clarifying examples for the following criterion:

CRITERION TITLE: {criterion_title}
DESCRIPTION: {criterion_description or 'No extra description provided.'}
WEIGHT/POINTS: {weight}

PERFORMANCE BANDS / SCORE LEVELS:
{bands_text}

OFFICIAL ANSWER KEY / ANCHORS:
{anchors_text}

QUALITY THRESHOLD:
{threshold_text}

RETRIEVED BENCHMARK EVIDENCE:
{evidence_text}

INSTRUCTIONS:
1. Provide a plain-language explanation of this criterion's core competency.
2. For each score band, produce:
   - Positive indicators (concrete observable traits in student work)
   - Negative indicators / common omissions
   - A concrete, realistic snippet of student work (scenario) illustrating this band
   - Distinction explaining why this response belongs here and not in the band above or below
3. Highlight any ambiguous wording in the original rubric.
4. Guarantee that the rubric score ranges remain exactly as defined.

Return ONLY a valid JSON object matching the required schema.
"""
