"""Exam Rubric Interpretation Assistant - Streamlit Application.

Key Features:
1. Rubric Upload (JSON, Markdown, Preloaded samples)
2. Criteria Extraction (Structure, Score Bands, Subjective Qualifiers, Mismatch Validation)
3. Explanation Draft (Rule-Based & API-Integrated with Benchmark Evidence Grounding)
4. Reviewer Checklist (Human-in-the-loop review, Override, Anti-Auto-Grading Lock)
"""

from __future__ import annotations

import json
import os
import sys
from typing import Dict, List, Optional
import streamlit as st

# Add src to python path for imports
current_dir = os.path.dirname(os.path.abspath(__file__))
src_dir = os.path.join(current_dir, "src")
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

from exam_rubric_assistant.generators.api_generator import APIGenerator
from exam_rubric_assistant.generators.rule_based_generator import RuleBasedGenerator
from exam_rubric_assistant.models.schema import (
    ChecklistItemStatus,
    DraftExplanation,
    HumanReviewChecklist,
    MismatchFlag,
    Rubric,
)
from exam_rubric_assistant.parsers.rubric_parser import RubricParser
from exam_rubric_assistant.retrieval.evidence_retriever import EvidenceRetriever
from exam_rubric_assistant.review.checklist_service import ChecklistService
from exam_rubric_assistant.validators.rubric_validator import RubricValidator

# Page Configuration
st.set_page_config(
    page_title="Exam Rubric Interpretation Assistant",
    page_icon="📋",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom Styling
st.markdown(
    """
    <style>
    .main-header {
        font-size: 2.2rem;
        font-weight: 700;
        color: #1E3A8A;
        margin-bottom: 0.2rem;
    }
    .safety-banner {
        background-color: #FEF3C7;
        border-left: 6px solid #D97706;
        padding: 12px 18px;
        border-radius: 6px;
        font-size: 0.95rem;
        color: #92400E;
        margin-bottom: 20px;
    }
    .step-badge {
        background-color: #DBEAFE;
        color: #1E40AF;
        padding: 4px 10px;
        border-radius: 12px;
        font-weight: 600;
        font-size: 0.85rem;
    }
    .band-card {
        border: 1px solid #E5E7EB;
        padding: 14px;
        border-radius: 8px;
        background-color: #F9FAFB;
        margin-bottom: 12px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def initialize_session_state():
    """Initializes Streamlit session state variables."""
    if "rubric" not in st.session_state:
        st.session_state.rubric = None
    if "flags" not in st.session_state:
        st.session_state.flags = []
    if "explanations" not in st.session_state:
        st.session_state.explanations = {}
    if "checklist" not in st.session_state:
        st.session_state.checklist = None
    if "retriever" not in st.session_state:
        retriever = EvidenceRetriever()
        evidence_file = os.path.join(current_dir, "data", "benchmark_evidence", "benchmark_samples.json")
        if os.path.exists(evidence_file):
            retriever.load_from_json(evidence_file)
        st.session_state.retriever = retriever
    if "audit_logs" not in st.session_state:
        st.session_state.audit_logs = []


initialize_session_state()

# Sidebar: Controls & Info
st.sidebar.title("Exam Rubric Assistant")
st.sidebar.markdown(
    """
    **Mission:** Help markers apply marking criteria consistently through concrete illustrative examples, 
    **without** changing grading boundaries or replacing human evaluation.
    """
)

# Guardrail & Safety Banner in Sidebar
st.sidebar.warning(
    "🔒 **Safety Boundary Active:**\n"
    "This tool strictly assists with rubric interpretation and examples. "
    "Automated final grade assignment is **blocked**. Human review is mandatory."
)

generator_mode = st.sidebar.radio(
    "AI Implementation Mode",
    ["Rule-Based Generator", "API-Integrated Generator"],
    help="Select between deterministic rule-based synthesis or API-integrated LLM generation.",
)

api_key_input = None
if generator_mode == "API-Integrated Generator":
    api_key_input = st.sidebar.text_input(
        "OpenAI / Anthropic API Key (Optional)",
        type="password",
        help="Leave empty to use high-fidelity offline simulated LLM mode with strict schema adherence.",
    )

st.sidebar.markdown("---")
st.sidebar.markdown("### Navigation")
selected_step = st.sidebar.selectbox(
    "Go to Workflow Step",
    [
        "1. Rubric Upload",
        "2. Criteria Extraction & Validation",
        "3. Explanation Draft & Examples",
        "4. Reviewer Checklist & Sign-off",
        "Audit Log & Safety Verification",
    ],
)

# Main Title & Safety Banner
st.markdown('<div class="main-header">📋 Exam Rubric Interpretation Assistant</div>', unsafe_allow_html=True)
st.markdown(
    """
    <div class="safety-banner">
        <strong>⚠️ CORE GOVERNANCE PRINCIPLE:</strong> 
        Marking guidance is hard to apply consistently. This assistant converts abstract criteria into concrete, 
        observable student work examples <em>without altering grading rules</em>. 
        <strong>Final grades are never assigned automatically.</strong>
    </div>
    """,
    unsafe_allow_html=True,
)

# ==============================================================================
# STEP 1: RUBRIC UPLOAD
# ==============================================================================
if selected_step == "1. Rubric Upload":
    st.markdown("### <span class='step-badge'>Step 1</span> Rubric Upload", unsafe_allow_html=True)
    st.markdown(
        "Upload an exam rubric document (JSON, Markdown, or Plain Text) or load one of the built-in benchmark rubrics."
    )

    col1, col2 = st.columns([1, 1])

    with col1:
        st.markdown("#### Upload Custom Rubric")
        uploaded_file = st.file_uploader(
            "Choose a file (.json, .md, .txt)",
            type=["json", "md", "markdown", "txt"],
        )
        if uploaded_file is not None:
            content = uploaded_file.read().decode("utf-8")
            try:
                parsed_rubric = RubricParser.parse_file(content, uploaded_file.name)
                st.session_state.rubric = parsed_rubric
                st.session_state.flags = RubricValidator.validate_rubric(parsed_rubric)
                st.session_state.explanations = {}
                st.session_state.checklist = None
                st.success(f"Successfully parsed rubric: **{parsed_rubric.metadata.title}** ({len(parsed_rubric.criteria)} criteria)")
            except Exception as e:
                st.error(f"Error parsing uploaded rubric: {e}")

    with col2:
        st.markdown("#### Or Load a Benchmark Sample")
        sample_choice = st.selectbox(
            "Select Benchmark Sample Rubric",
            [
                "-- Select a sample --",
                "CS201 Data Structures & Algorithms (JSON)",
                "HIST105 Modern European History Essay (Markdown)",
            ],
        )

        if st.button("Load Selected Sample"):
            if "CS201" in sample_choice:
                sample_path = os.path.join(current_dir, "data", "sample_rubrics", "cs_algorithms_rubric.json")
                with open(sample_path, "r", encoding="utf-8") as f:
                    content = f.read()
                st.session_state.rubric = RubricParser.parse_json(content)
            elif "HIST105" in sample_choice:
                sample_path = os.path.join(current_dir, "data", "sample_rubrics", "history_essay_rubric.md")
                with open(sample_path, "r", encoding="utf-8") as f:
                    content = f.read()
                st.session_state.rubric = RubricParser.parse_markdown(content)

            if st.session_state.rubric:
                st.session_state.flags = RubricValidator.validate_rubric(st.session_state.rubric)
                st.session_state.explanations = {}
                st.session_state.checklist = None
                st.success(f"Loaded: **{st.session_state.rubric.metadata.title}**")

    # Preview Loaded Rubric
    if st.session_state.rubric:
        r = st.session_state.rubric
        st.markdown("---")
        st.markdown("#### Currently Loaded Rubric Summary")
        m_col1, m_col2, m_col3, m_col4 = st.columns(4)
        m_col1.metric("Exam ID", r.metadata.exam_id)
        m_col2.metric("Subject", r.metadata.subject)
        m_col3.metric("Total Points", f"{r.metadata.total_points} pts")
        m_col4.metric("Criteria Count", len(r.criteria))

        if r.general_guidance:
            st.info(f"**General Guidance:** {r.general_guidance}")

        st.markdown("👉 *Proceed to **Step 2: Criteria Extraction & Validation** in the sidebar.*")

# ==============================================================================
# STEP 2: CRITERIA EXTRACTION & VALIDATION
# ==============================================================================
elif selected_step == "2. Criteria Extraction & Validation":
    st.markdown("### <span class='step-badge'>Step 2</span> Criteria Extraction & Validation", unsafe_allow_html=True)

    if not st.session_state.rubric:
        st.warning("Please upload or load a rubric in Step 1 first.")
    else:
        rubric: Rubric = st.session_state.rubric

        # Validation Flags Section
        st.markdown("#### Automated Rubric Checks & Mismatch Detection")
        flags: List[MismatchFlag] = st.session_state.flags or RubricValidator.validate_rubric(rubric)
        st.session_state.flags = flags

        if not flags:
            st.success("✅ All rubric checks passed! No score gaps, overlaps, or undefined thresholds detected.")
        else:
            high_flags = [f for f in flags if f.severity == "HIGH"]
            med_flags = [f for f in flags if f.severity == "MEDIUM"]
            low_flags = [f for f in flags if f.severity == "LOW"]

            st.write(f"Detected **{len(flags)}** validation findings: "
                     f"🔴 {len(high_flags)} High | 🟡 {len(med_flags)} Medium | 🔵 {len(low_flags)} Informational / Ambiguity")

            for flag in flags:
                if flag.severity == "HIGH":
                    st.error(f"**[HIGH - {flag.category}]** Criterion `{flag.criterion_id}`: {flag.message}\n\n*Action:* {flag.suggested_action}")
                elif flag.severity == "MEDIUM":
                    st.warning(f"**[MEDIUM - {flag.category}]** Criterion `{flag.criterion_id}`: {flag.message}\n\n*Action:* {flag.suggested_action}")
                else:
                    st.info(f"**[NOTE - {flag.category}]** Criterion `{flag.criterion_id}`: {flag.message}\n\n*Action:* {flag.suggested_action}")

        st.markdown("---")
        st.markdown("#### Extracted Criteria Breakdown")

        for idx, crit in enumerate(rubric.criteria):
            with st.expander(f"Criterion {idx+1}: {crit.title} (Weight: {crit.weight} pts)", expanded=True):
                st.markdown(f"**Description:** {crit.description or 'No extra description.'}")
                if crit.item_quality_threshold:
                    st.markdown(f"**Passing Benchmark Threshold:** `{crit.item_quality_threshold}`")
                if crit.answer_key_anchors:
                    st.markdown("**Official Answer Key Anchors:**")
                    for a in crit.answer_key_anchors:
                        st.markdown(f"- {a}")

                st.markdown("**Performance Bands:**")
                band_cols = st.columns(len(crit.bands) if crit.bands else 1)
                for b_idx, band in enumerate(crit.bands):
                    with band_cols[b_idx]:
                        st.markdown(
                            f"""
                            <div class="band-card">
                                <strong>{band.label}</strong><br>
                                <span style="color:#2563EB; font-weight:600;">{band.min_score} - {band.max_score} pts</span><br>
                                <small>{band.descriptor}</small><br>
                                {'<br><em>Qualifiers: ' + ', '.join(band.qualifiers) + '</em>' if band.qualifiers else ''}
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )

        st.markdown("👉 *Proceed to **Step 3: Explanation Draft & Examples** in the sidebar.*")

# ==============================================================================
# STEP 3: EXPLANATION DRAFT & EXAMPLES
# ==============================================================================
elif selected_step == "3. Explanation Draft & Examples":
    st.markdown("### <span class='step-badge'>Step 3</span> Explanation Draft & Exemplification", unsafe_allow_html=True)

    if not st.session_state.rubric:
        st.warning("Please upload or load a rubric in Step 1 first.")
    else:
        rubric: Rubric = st.session_state.rubric
        retriever: EvidenceRetriever = st.session_state.retriever

        st.markdown(
            "Converts extracted marking criteria into concrete, observable indicators and student work samples "
            "**without modifying score ranges or grading rules**."
        )

        col_act1, col_act2 = st.columns([2, 1])
        with col_act1:
            st.write(f"Active Mode: **{generator_mode}**")
        with col_act2:
            if st.button("🚀 Generate Explanations for All Criteria", type="primary"):
                with st.spinner("Synthesizing observable examples and checking boundaries..."):
                    new_explanations = {}
                    for crit in rubric.criteria:
                        # Retrieve benchmark evidence
                        evidence = retriever.retrieve_for_criterion(crit, top_k=2)

                        if generator_mode == "Rule-Based Generator":
                            draft = RuleBasedGenerator.generate_explanation(crit, evidence)
                        else:
                            api_gen = APIGenerator(api_key=api_key_input)
                            draft, logs = api_gen.generate_explanation(crit, evidence)
                            st.session_state.audit_logs.extend(logs)

                        # Validate explanation safety
                        expl_flags = RubricValidator.validate_explanation(draft, crit)
                        st.session_state.flags.extend(expl_flags)
                        new_explanations[crit.criterion_id] = draft

                    st.session_state.explanations = new_explanations
                    # Auto generate/refresh reviewer checklist
                    st.session_state.checklist = ChecklistService.generate_checklist(
                        rubric,
                        new_explanations,
                        st.session_state.flags,
                    )
                    st.success("Explanations successfully drafted and validated!")

        # Display drafted explanations
        if st.session_state.explanations:
            st.markdown("---")
            for crit in rubric.criteria:
                draft: Optional[DraftExplanation] = st.session_state.explanations.get(crit.criterion_id)
                if not draft:
                    continue

                with st.expander(f"📖 Interpretation Guide: {crit.title}", expanded=True):
                    st.markdown(f"**Plain-Language Summary:** {draft.summary}")
                    st.markdown(f"**Rule Preservation Guarantee:** `{draft.preservation_guarantee}`")

                    if draft.retrieved_evidence_used:
                        st.markdown("**Grounding Benchmark Evidence Retrieved:**")
                        for ev in draft.retrieved_evidence_used:
                            st.caption(f"🔹 *[{ev.source_type}] {ev.title}* (Relevance: {ev.relevance_score}): {ev.content}")

                    if draft.flagged_ambiguities:
                        st.warning("**Subjective Qualifier Alerts:**\n" + "\n".join([f"- {a}" for a in draft.flagged_ambiguities]))

                    st.markdown("#### Concrete Examples by Performance Band")
                    for ex in draft.examples_by_band:
                        st.markdown(f"##### Band: **{ex.band_label}** (ID: `{ex.band_id}`)")

                        e_col1, e_col2 = st.columns(2)
                        with e_col1:
                            st.markdown("**✅ Observable Positive Indicators:**")
                            for p in ex.positive_indicators:
                                st.markdown(f"- {p}")
                        with e_col2:
                            st.markdown("**❌ Common Negative Pitfalls / Omissions:**")
                            for n in ex.negative_indicators:
                                st.markdown(f"- {n}")

                        st.markdown(f"**Realistic Student Work Scenario:**\n> {ex.concrete_scenario}")
                        st.info(f"**Boundary Differentiator:** {ex.distinction_from_adjacent}")
                        st.markdown("---")

        st.markdown("👉 *Proceed to **Step 4: Reviewer Checklist & Sign-off** in the sidebar.*")

# ==============================================================================
# STEP 4: REVIEWER CHECKLIST & HUMAN SIGN-OFF
# ==============================================================================
elif selected_step == "4. Reviewer Checklist & Sign-off":
    st.markdown("### <span class='step-badge'>Step 4</span> Reviewer Checklist & Human Sign-off", unsafe_allow_html=True)

    if not st.session_state.rubric:
        st.warning("Please upload a rubric and generate explanations first.")
    elif not st.session_state.explanations:
        st.warning("Please generate explanation drafts in Step 3 before reviewing.")
    else:
        rubric: Rubric = st.session_state.rubric
        if not st.session_state.checklist:
            st.session_state.checklist = ChecklistService.generate_checklist(
                rubric,
                st.session_state.explanations,
                st.session_state.flags,
            )

        checklist: HumanReviewChecklist = st.session_state.checklist

        st.markdown(
            """
            This mandatory checklist enforces human oversight. Every item must be reviewed and 
            signed off by a course instructor or lead marker before marking guidance is certified.
            """
        )

        # Safety Lock Status Card
        lock_color = "#DC2626" if checklist.final_grade_assignment_blocked else "#16A34A"
        st.markdown(
            f"""
            <div style="padding:14px; border-radius:8px; border:2px solid {lock_color}; background-color:#FEF2F2; margin-bottom:15px;">
                <strong style="color:{lock_color}; font-size:1.1rem;">
                    🛡️ SAFETY LOCK STATUS: FINAL GRADE ASSIGNMENT BLOCKED
                </strong><br>
                <span>Automated final grade prediction is permanently disabled. Human markers retain full decision authority.</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Progress metric
        total_items = len(checklist.items)
        pending_items = sum(1 for item in checklist.items if item.status == ChecklistItemStatus.PENDING)
        confirmed_items = sum(1 for item in checklist.items if item.status == ChecklistItemStatus.CONFIRMED)
        overridden_items = sum(1 for item in checklist.items if item.status == ChecklistItemStatus.OVERRIDDEN)
        rejected_items = sum(1 for item in checklist.items if item.status == ChecklistItemStatus.REJECTED)

        col_p1, col_p2, col_p3, col_p4 = st.columns(4)
        col_p1.metric("Total Check Items", total_items)
        col_p2.metric("Confirmed", confirmed_items)
        col_p3.metric("Overridden / Modified", overridden_items)
        col_p4.metric("Pending Human Review", pending_items, delta=-pending_items if pending_items == 0 else pending_items)

        st.markdown("---")
        st.markdown("#### Review Items")

        for idx, item in enumerate(checklist.items):
            status_badge = {
                ChecklistItemStatus.PENDING: "⏳ PENDING",
                ChecklistItemStatus.CONFIRMED: "✅ CONFIRMED",
                ChecklistItemStatus.OVERRIDDEN: "✏️ OVERRIDDEN",
                ChecklistItemStatus.REJECTED: "❌ REJECTED",
            }[item.status]

            with st.expander(f"Item {idx+1}: [{item.category.upper()}] - {status_badge}", expanded=(item.status == ChecklistItemStatus.PENDING)):
                st.markdown(f"**Prompt:** {item.prompt_for_reviewer}")
                st.caption(f"**Guidance:** {item.guidance}")

                # Status toggle buttons
                c1, c2, c3, c4 = st.columns(4)
                if c1.button("✅ Confirm", key=f"conf_{item.item_id}"):
                    ChecklistService.update_item_status(checklist, item.item_id, ChecklistItemStatus.CONFIRMED)
                    st.rerun()
                if c2.button("✏️ Override", key=f"over_{item.item_id}"):
                    ChecklistService.update_item_status(checklist, item.item_id, ChecklistItemStatus.OVERRIDDEN)
                    st.rerun()
                if c3.button("❌ Reject", key=f"rej_{item.item_id}"):
                    ChecklistService.update_item_status(checklist, item.item_id, ChecklistItemStatus.REJECTED)
                    st.rerun()
                if c4.button("🔄 Reset to Pending", key=f"rst_{item.item_id}"):
                    ChecklistService.update_item_status(checklist, item.item_id, ChecklistItemStatus.PENDING)
                    st.rerun()

                # User override text & notes
                notes = st.text_area(
                    "Reviewer Notes / Override Instructions",
                    value=item.reviewer_notes or "",
                    key=f"notes_{item.item_id}",
                    help="Document your rationale or custom instructions for markers.",
                )
                if notes != (item.reviewer_notes or ""):
                    item.reviewer_notes = notes

        st.markdown("---")
        st.markdown("#### Final Human Review Sign-Off")

        reviewer_name = st.text_input("Reviewer Full Name & Title (Required)", value=checklist.reviewer_name or "")
        signoff_col1, signoff_col2 = st.columns([1, 1])

        with signoff_col1:
            if st.button("✍️ Certify and Sign Off Review", type="primary"):
                success, msg = ChecklistService.finalize_review(checklist, reviewer_name)
                if success:
                    st.success(f"🎉 {msg}")
                else:
                    st.error(msg)

        if checklist.is_fully_reviewed:
            st.success(
                f"✅ **Certified by:** {checklist.reviewer_name} on "
                f"{checklist.final_human_signoff_timestamp.strftime('%Y-%m-%d %H:%M:%S UTC') if checklist.final_human_signoff_timestamp else 'N/A'}"
            )

            # Export certified guide
            export_data = {
                "exam_metadata": rubric.metadata.model_dump(),
                "criteria": [c.model_dump() for c in rubric.criteria],
                "explanations": {k: v.model_dump() for k, v in st.session_state.explanations.items()},
                "human_checklist": checklist.model_dump(),
            }

            st.download_button(
                label="📥 Download Certified Marking Guidance (JSON)",
                data=json.dumps(export_data, indent=2, default=str),
                file_name=f"{rubric.metadata.exam_id}_certified_guidance.json",
                mime="application/json",
            )

# ==============================================================================
# AUDIT LOG & SAFETY VERIFICATION
# ==============================================================================
elif selected_step == "Audit Log & Safety Verification":
    st.markdown("### 🔍 Audit Log & Safety Verification", unsafe_allow_html=True)
    st.markdown(
        """
        Maintains an immutable record of system events, validation failures, rule-preservation checks, 
        and human reviewer overrides.
        """
    )

    if not st.session_state.audit_logs:
        st.info("No API generation events logged yet. (Using Rule-Based generator or no actions taken yet).")
    else:
        st.markdown(f"**Total Logged Events:** {len(st.session_state.audit_logs)}")
        for log in reversed(st.session_state.audit_logs):
            st.markdown(f"- `{log.timestamp.strftime('%H:%M:%S')}` **[{log.event_type.upper()}]** by `{log.actor}`: {json.dumps(log.details)}")
