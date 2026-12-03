"""Rubric parser supporting JSON, Markdown, and formatted plain-text uploads.

Extracts criteria, grade bands, score ranges, descriptors, and qualifier keywords.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional
from exam_rubric_assistant.models.schema import Criterion, GradeBand, Rubric, RubricMetadata

SUBJECTIVE_QUALIFIERS = [
    "adequate",
    "somewhat",
    "mostly",
    "good",
    "poor",
    "excellent",
    "acceptable",
    "partially",
    "substantially",
    "minimal",
    "appropriate",
    "clear",
    "satisfactory",
    "in-depth",
    "reasonable",
]


class RubricParser:
    """Parses incoming rubric documents into structured Rubric objects."""

    @classmethod
    def parse_file(cls, file_content: str, filename: str) -> Rubric:
        """Determines file type and delegates to the appropriate parsing method."""
        ext = filename.lower().split(".")[-1] if "." in filename else ""
        if ext == "json":
            return cls.parse_json(file_content)
        elif ext in ("md", "markdown"):
            return cls.parse_markdown(file_content)
        else:
            # Fallback: check if content looks like JSON
            trimmed = file_content.strip()
            if trimmed.startswith("{") and trimmed.endswith("}"):
                try:
                    return cls.parse_json(file_content)
                except Exception:
                    pass
            # Otherwise parse as markdown/text
            return cls.parse_markdown(file_content)

    @classmethod
    def parse_json(cls, json_str: str) -> Rubric:
        """Parses a JSON-formatted rubric."""
        data = json.loads(json_str)
        metadata_dict = data.get("metadata", {})
        metadata = RubricMetadata(
            exam_id=metadata_dict.get("exam_id", "EXAM-001"),
            title=metadata_dict.get("title", "Exam Rubric"),
            subject=metadata_dict.get("subject", "General"),
            total_points=float(metadata_dict.get("total_points", 100.0)),
            author=metadata_dict.get("author"),
            version=str(metadata_dict.get("version", "1.0")),
            strict_rule_preservation=bool(metadata_dict.get("strict_rule_preservation", True)),
        )

        criteria: List[Criterion] = []
        for c in data.get("criteria", []):
            bands: List[GradeBand] = []
            for b in c.get("bands", []):
                descriptor = b.get("descriptor", "")
                qualifiers = cls._extract_qualifiers(descriptor)
                bands.append(
                    GradeBand(
                        band_id=str(b.get("band_id", "band")),
                        label=b.get("label", "Standard"),
                        min_score=float(b.get("min_score", 0.0)),
                        max_score=float(b.get("max_score", 0.0)),
                        descriptor=descriptor,
                        qualifiers=b.get("qualifiers", qualifiers),
                    )
                )

            criteria.append(
                Criterion(
                    criterion_id=str(c.get("criterion_id", f"crit-{len(criteria) + 1}")),
                    title=c.get("title", "Assessment Criterion"),
                    description=c.get("description", ""),
                    weight=float(c.get("weight", 1.0)),
                    bands=bands,
                    item_quality_threshold=c.get("item_quality_threshold"),
                    answer_key_anchors=c.get("answer_key_anchors", []),
                )
            )

        return Rubric(
            metadata=metadata,
            criteria=criteria,
            general_guidance=data.get("general_guidance"),
        )

    @classmethod
    def parse_markdown(cls, md_text: str) -> Rubric:
        """Parses a Markdown rubric with headings, criteria sections, and score tables/lists."""
        lines = md_text.splitlines()
        title = "Exam Rubric"
        exam_id = "EXAM-RUBRIC"
        subject = "General"
        total_points = 100.0
        general_guidance_lines = []

        criteria: List[Criterion] = []
        current_criterion_title: Optional[str] = None
        current_criterion_desc_lines: List[str] = []
        current_bands: List[GradeBand] = []
        current_anchors: List[str] = []
        current_threshold: Optional[str] = None
        in_general_guidance = False

        def commit_criterion():
            nonlocal current_criterion_title, current_criterion_desc_lines, current_bands, current_anchors, current_threshold
            if current_criterion_title:
                cid = f"crit-{len(criteria) + 1}"
                # If no bands were parsed, create a default 3-band structure
                bands_to_use = current_bands if current_bands else cls._default_bands_for_description("\n".join(current_criterion_desc_lines))
                criteria.append(
                    Criterion(
                        criterion_id=cid,
                        title=current_criterion_title,
                        description="\n".join(current_criterion_desc_lines).strip(),
                        weight=float(len(bands_to_use) * 5 or 10.0),
                        bands=bands_to_use,
                        item_quality_threshold=current_threshold,
                        answer_key_anchors=current_anchors,
                    )
                )
                current_criterion_title = None
                current_criterion_desc_lines = []
                current_bands = []
                current_anchors = []
                current_threshold = None

        for line in lines:
            stripped = line.strip()

            # Level 1 Heading: Exam / Rubric Title
            if stripped.startswith("# ") and not stripped.startswith("## "):
                title = stripped[2:].strip()
                match = re.search(r"\(([^)]+)\)", title)
                if match:
                    exam_id = match.group(1)
                continue

            # Metadata tags like Subject: CS or Points: 50
            if stripped.lower().startswith("subject:"):
                subject = stripped.split(":", 1)[1].strip()
                continue
            if stripped.lower().startswith("total points:"):
                try:
                    total_points = float(re.findall(r"[\d.]+", stripped)[0])
                except Exception:
                    pass
                continue

            # General guidance section
            if re.match(r"^##\s+(General Guidance|Instructions|Grading Conventions)", stripped, re.IGNORECASE):
                commit_criterion()
                in_general_guidance = True
                continue

            # Criterion heading (## Criterion ... or ## 1. ...)
            if stripped.startswith("## "):
                in_general_guidance = False
                commit_criterion()
                header_text = stripped[3:].strip()
                current_criterion_title = header_text
                continue

            if in_general_guidance:
                general_guidance_lines.append(line)
                continue

            # Within a criterion:
            if current_criterion_title is not None:
                # Markdown Table row for bands: | Band / Score | Level | Descriptor |
                if "|" in stripped and not stripped.startswith("|-"):
                    cells = [c.strip() for c in stripped.split("|")[1:-1]]
                    if len(cells) >= 3 and not any(h in cells[0].lower() for h in ["score", "points", "band", "level", "---"]):
                        # Attempt to parse band row: cells[0]=score range, cells[1]=label, cells[2]=descriptor
                        score_raw = cells[0]
                        label = cells[1]
                        desc = cells[2]
                        min_s, max_s = cls._parse_score_range(score_raw)
                        band_id = label.lower().replace(" ", "-")
                        current_bands.append(
                            GradeBand(
                                band_id=band_id,
                                label=label,
                                min_score=min_s,
                                max_score=max_s,
                                descriptor=desc,
                                qualifiers=cls._extract_qualifiers(desc),
                            )
                        )
                        continue

                # Bullet points for score levels, e.g. - Level 4 (9-10 pts): Descriptor
                bullet_match = re.match(
                    r"^[-*]\s*(?:Level\s*(\w+)|Band\s*(\w+)|([\w\s]+))\s*\(([\d\s.\-]+)(?:pts|points)?\):\s*(.+)$",
                    stripped,
                    re.IGNORECASE,
                )
                if bullet_match:
                    lvl = bullet_match.group(1) or bullet_match.group(2) or bullet_match.group(3)
                    score_str = bullet_match.group(4)
                    desc = bullet_match.group(5)
                    min_s, max_s = cls._parse_score_range(score_str)
                    current_bands.append(
                        GradeBand(
                            band_id=(lvl or "band").strip().lower().replace(" ", "-"),
                            label=(lvl or "Level").strip(),
                            min_score=min_s,
                            max_score=max_s,
                            descriptor=desc,
                            qualifiers=cls._extract_qualifiers(desc),
                        )
                    )
                    continue

                # Check for Answer Key Anchor or Threshold line
                if stripped.lower().startswith("answer key:") or stripped.lower().startswith("anchor:"):
                    anchor_text = stripped.split(":", 1)[1].strip()
                    current_anchors.append(anchor_text)
                    continue
                if stripped.lower().startswith("threshold:") or stripped.lower().startswith("passing benchmark:"):
                    current_threshold = stripped.split(":", 1)[1].strip()
                    continue

                # Otherwise criterion descriptive text
                if stripped:
                    current_criterion_desc_lines.append(stripped)

        commit_criterion()

        # If nothing was matched as criterion, create one whole criterion from text
        if not criteria:
            criteria.append(
                Criterion(
                    criterion_id="crit-1",
                    title="Overall Assessment Criterion",
                    description=md_text.strip()[:200],
                    weight=total_points,
                    bands=cls._default_bands_for_description(md_text),
                    item_quality_threshold="Meets expectations",
                )
            )

        metadata = RubricMetadata(
            exam_id=exam_id,
            title=title,
            subject=subject,
            total_points=total_points,
        )

        return Rubric(
            metadata=metadata,
            criteria=criteria,
            general_guidance="\n".join(general_guidance_lines).strip() or None,
        )

    @classmethod
    def _parse_score_range(cls, score_str: str) -> tuple[float, float]:
        """Extracts min and max score from strings like '8-10', '5', '8 to 10', '>= 8'."""
        nums = re.findall(r"[\d.]+", score_str)
        if len(nums) >= 2:
            s1, s2 = float(nums[0]), float(nums[1])
            return min(s1, s2), max(s1, s2)
        elif len(nums) == 1:
            val = float(nums[0])
            return val, val
        return 0.0, 0.0

    @classmethod
    def _extract_qualifiers(cls, text: str) -> List[str]:
        """Finds subjective or boundary qualifiers in rubric text to assist reviewer clarity."""
        words = re.findall(r"\b[A-Za-z-]+\b", text.lower())
        found = [w for w in SUBJECTIVE_QUALIFIERS if w in words]
        return list(dict.fromkeys(found))

    @classmethod
    def _default_bands_for_description(cls, text: str) -> List[GradeBand]:
        """Generates standard exemplary/proficient/developing bands when none are explicitly provided."""
        return [
            GradeBand(
                band_id="exemplary",
                label="Exemplary",
                min_score=8.5,
                max_score=10.0,
                descriptor="Demonstrates complete, sophisticated, and rigorous mastery without conceptual errors.",
                qualifiers=["complete", "rigorous"],
            ),
            GradeBand(
                band_id="proficient",
                label="Proficient / Benchmark",
                min_score=6.0,
                max_score=8.4,
                descriptor="Demonstrates solid understanding meeting key threshold requirements with minor non-fatal issues.",
                qualifiers=["solid", "minor"],
            ),
            GradeBand(
                band_id="developing",
                label="Developing / Needs Revision",
                min_score=0.0,
                max_score=5.9,
                descriptor="Shows partial understanding with significant gaps or missing core elements.",
                qualifiers=["partial", "significant"],
            ),
        ]
