# Exam Rubric Interpretation Assistant

> **PROBLEM:** Marking guidance is hard to apply consistently.  
> **MAIN CHALLENGE:** Do not assign final grades without human review.  
> **CORE OBJECTIVE:** Convert abstract marking criteria into concrete, observable student work examples **without altering grading rules**.

---

## 🌟 Executive Overview

In large university and exam grading workflows, teaching assistants and markers often struggle with inter-rater variance due to vague qualifiers in rubrics (e.g., *"adequate understanding"*, *"thorough justification"*, *"good code structure"*).

The **Exam Rubric Interpretation Assistant** bridges this gap by automatically translating marking criteria into concrete indicators, negative pitfalls, realistic student work scenarios, and boundary differentiators between grade bands.

### Key Governance & Safety Boundaries
1. **Rule Preservation Guarantee:** The assistant strictly adheres to original point values, grade band bounds, and passing thresholds. It never inflates, relaxes, or redefines grading scales.
2. **Anti-Auto-Grading Safety Lock:** The system **permanently blocks automatic final grade assignment**. It is an interpretive calibration tool for human markers—not an automated grading judge.
3. **Mandatory Human-in-the-Loop Review:** Marking guidance must pass a comprehensive checklist and receive human expert sign-off before being certified for grading teams.

---

## 🏗️ Architecture & 4-Step Core Workflow

The system is structured around the required 4-step workflow:

```
┌─────────────────────────┐
│  1. Rubric Upload       │  JSON, Markdown, and formatted Plain-Text rubrics
└───────────┬─────────────┘
            ▼
┌─────────────────────────┐
│  2. Criteria Extraction │  Band continuity checks, score gap/overlap detection,
│     & Mismatch Checks   │  item-quality threshold alignment, subjective qualifier audits
└───────────┬─────────────┘
            ▼
┌─────────────────────────┐
│  3. Explanation Draft   │  Grounded with TF-IDF Benchmark Evidence retrieval;
│     & Exemplification   │  Rule-Based or API-Integrated generation of positive/negative
│                         │  observable traits and realistic student scenarios
└───────────┬─────────────┘
            ▼
┌─────────────────────────┐
│  4. Reviewer Checklist  │  Human sign-off attestation, item override/notes,
│     & Safety Sign-off   │  and export of certified guidance (safety lock enforced)
└─────────────────────────┘
```

---

## 🛠️ Implementation Options

### Option 1: Rule-Based Synthesis
- **Deterministic & Verifiable:** Applies answer key anchors, grade bands, rubric checks, and item-quality thresholds without hallucination risk.
- **Linguistic Qualifier Analysis:** Detects subjective adjectives (`adequate`, `somewhat`, `good`, `mostly`, etc.) that cause marker divergence and generates calibrating indicators.
- **Score Gap & Overlap Detection:** Analyzes numerical ranges to ensure continuous point scale coverage.

### Option 2: API-Integrated Generation
- **LLM Grounding:** Integrates with OpenAI / Anthropic / Google Gemini API or an offline high-fidelity mock provider.
- **Prompt Guardrails:** Employs system and user prompts with approved project inputs, strictly requiring retrieved benchmark evidence citations and rule preservation guarantees.
- **Failure Logging & Fallback:** Any parsing issue or guardrail trip is logged to an audit trail and safely falls back to the Rule-Based generator with user override support.

---

## 🚀 Quick Start Guide

### 1. Requirements
- Python 3.10+
- Dependencies installed: `streamlit`, `pydantic`, `pytest`

### 2. Start the Interactive Web Application
Run the following command to launch the Streamlit dashboard:

```powershell
python -m streamlit run app.py
```

The browser will open at `http://localhost:8501`.

### 3. Run the Automated End-to-End Demo
To inspect the complete 4-step workflow in the terminal with sample datasets:

```powershell
python demo\run_demo.py
```

### 4. Run the Test Suite
Run unit and integration tests with `pytest`:

```powershell
pytest tests\test_exam_rubric_assistant.py -v
```

---

## 📁 Repository Structure

```
Final Project/
├── app.py                                # Streamlit Interactive Web Application
├── README.md                             # Architectural decisions & user manual
├── data/
│   ├── sample_rubrics/
│   │   ├── cs_algorithms_rubric.json    # Computer Science Exam Rubric (JSON)
│   │   └── history_essay_rubric.md      # History Essay Rubric (Markdown)
│   └── benchmark_evidence/
│       └── benchmark_samples.json       # Historical exemplars & syllabus anchors
├── demo/
│   └── run_demo.py                      # Automated CLI demonstration script
├── src/
│   └── exam_rubric_assistant/
│       ├── models/
│       │   └── schema.py                # Pydantic models (Rubric, Criterion, Checklist, etc.)
│       ├── parsers/
│       │   └── rubric_parser.py         # Multi-format parser (JSON, Markdown, Plain Text)
│       ├── retrieval/
│       │   └── evidence_retriever.py    # TF-IDF benchmark evidence search engine
│       ├── generators/
│       │   ├── prompts.py               # Prompt templates & safety constraints
│       │   ├── rule_based_generator.py  # Deterministic synthesis engine
│       │   └── api_generator.py         # API-integrated generator with guardrails & fallback
│       ├── validators/
│       │   └── rubric_validator.py      # Gaps, overlaps, thresholds, and safety checks
│       └── review/
│           └── checklist_service.py     # 4th step human review checklist & sign-off
└── tests/
    └── test_exam_rubric_assistant.py    # Pytest unit & integration test suite
```

---

## 📊 Design Decisions & Trade-Offs

| Decision | Rationale |
| :--- | :--- |
| **Pydantic v2 Models** | Enforces strict schema validation on score ranges (e.g. `min_score <= max_score`) and serializability. |
| **Deterministic TF-IDF Retrieval** | Lightweight, zero-external-vector-DB overhead, fast cosine similarity over benchmark course notes and past exams. |
| **Separation of Rule-Based & API Modes** | Allows grading teams with privacy/FERPA restrictions or no internet connectivity to run 100% locally with the Rule-Based engine. |
| **Hard Safety Lock (`final_grade_assignment_blocked=True`)** | Satisfies the MAIN CHALLENGE by ensuring that rubric interpretation remains assistive and never automates grading without human review. |
