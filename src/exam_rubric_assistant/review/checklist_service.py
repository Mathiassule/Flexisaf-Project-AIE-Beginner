"""Reviewer Checklist and Human Review Service.

Addresses MAIN CHALLENGE: Do not assign final grades without human review.
Enforces the mandatory 4th step: Reviewer Checklist.
Provides human sign-off, item override, and strict safety blocking.
"""

from __future__ import annotations

import datetime
from typing import Dict, List, Optional
from exam_rubric_assistant.models.schema import (
    ChecklistItemStatus,
    DraftExplanation,
    HumanReviewChecklist,
    MismatchFlag,
    ReviewerChecklistItem,
    Rubric,
)


class ChecklistService:
    """Creates, evaluates, and tracks human reviewer checklists."""

    @classmethod
    def generate_checklist(
        cls,
        rubric: Rubric,
        draft_explanations: Dict[str, DraftExplanation],
        flags: Optional[List[MismatchFlag]] = None,
    ) -> HumanReviewChecklist:
        """Generates a comprehensive reviewer checklist for the rubric and drafted explanations."""
        items: List[ReviewerChecklistItem] = []
        flags_list = flags or []

        # 1. Global Safety Attestation Item (Anti-Auto-Grading)
        items.append(
            ReviewerChecklistItem(
                item_id="check-safety-001",
                criterion_id="all",
                category="no_auto_grade_enforcement",
                prompt_for_reviewer=(
                    "Mandatory Policy Attestation: Confirm that this system will ONLY be used "
                    "to clarify criteria and that NO student final grades will be assigned without human marker evaluation."
                ),
                guidance=(
                    "Institutional and safety rules strictly require human-in-the-loop review. "
                    "Markers must evaluate student work individually."
                ),
                status=ChecklistItemStatus.PENDING,
            )
        )

        # 2. Rubric-level Flag Review items (if any flags detected)
        for i, flag in enumerate(flags_list):
            if flag.severity in ("HIGH", "MEDIUM"):
                items.append(
                    ReviewerChecklistItem(
                        item_id=f"check-flag-{i+1}",
                        criterion_id=flag.criterion_id,
                        category="descriptor_clarity",
                        prompt_for_reviewer=f"Resolve Rubric Flag [{flag.category}]: {flag.message}",
                        guidance=f"Suggested Action: {flag.suggested_action}",
                        status=ChecklistItemStatus.PENDING,
                    )
                )

        # 3. Criterion-specific review items
        for crit in rubric.criteria:
            expl = draft_explanations.get(crit.criterion_id)

            # Descriptor clarity verification
            items.append(
                ReviewerChecklistItem(
                    item_id=f"check-clarity-{crit.criterion_id}",
                    criterion_id=crit.criterion_id,
                    category="descriptor_clarity",
                    prompt_for_reviewer=(
                        f"Verify that draft examples for '{crit.title}' accurately reflect "
                        f"the academic intent without inflating or relaxing standards."
                    ),
                    guidance=(
                        f"Check that positive and negative indicators match standard expectations for {crit.title}."
                    ),
                    status=ChecklistItemStatus.PENDING,
                )
            )

            # Band boundary differentiator check
            items.append(
                ReviewerChecklistItem(
                    item_id=f"check-boundary-{crit.criterion_id}",
                    criterion_id=crit.criterion_id,
                    category="band_boundary",
                    prompt_for_reviewer=(
                        f"Verify boundary differentiators between grade bands for '{crit.title}'."
                    ),
                    guidance="Ensure adjacent grade bands (e.g. Distinction vs Merit) have distinct observable criteria.",
                    status=ChecklistItemStatus.PENDING,
                )
            )

            # Evidence grounding check if evidence was used
            if expl and expl.retrieved_evidence_used:
                items.append(
                    ReviewerChecklistItem(
                        item_id=f"check-evidence-{crit.criterion_id}",
                        criterion_id=crit.criterion_id,
                        category="evidence_grounding",
                        prompt_for_reviewer=(
                            f"Confirm that retrieved benchmark evidence for '{crit.title}' "
                            f"is aligned with current course curriculum ({len(expl.retrieved_evidence_used)} evidence sources retrieved)."
                        ),
                        guidance="Check cited benchmark past exam answers or faculty notes.",
                        status=ChecklistItemStatus.PENDING,
                    )
                )

        return HumanReviewChecklist(
            checklist_id=f"chk-{rubric.metadata.exam_id}",
            rubric_id=rubric.metadata.exam_id,
            items=items,
            is_fully_reviewed=False,
            reviewer_name=None,
            final_grade_assignment_blocked=True,
        )

    @classmethod
    def update_item_status(
        cls,
        checklist: HumanReviewChecklist,
        item_id: str,
        new_status: ChecklistItemStatus,
        reviewer_notes: Optional[str] = None,
        reviewer_override: Optional[str] = None,
    ) -> bool:
        """Updates a specific checklist item with human review decision and optional override notes."""
        for item in checklist.items:
            if item.item_id == item_id:
                item.status = new_status
                if reviewer_notes is not None:
                    item.reviewer_notes = reviewer_notes
                if reviewer_override is not None:
                    item.reviewer_override = reviewer_override
                checklist.check_completion()
                return True
        return False

    @classmethod
    def finalize_review(
        cls,
        checklist: HumanReviewChecklist,
        reviewer_name: str,
    ) -> tuple[bool, str]:
        """Finalizes human review. Requires every checklist item to be resolved."""
        if not reviewer_name or not reviewer_name.strip():
            return False, "Reviewer name is required for institutional accountability."

        pending_count = sum(1 for item in checklist.items if item.status == ChecklistItemStatus.PENDING)
        if pending_count > 0:
            return False, f"Cannot finalize review: {pending_count} checklist item(s) are still pending human review."

        checklist.reviewer_name = reviewer_name.strip()
        checklist.is_fully_reviewed = True
        checklist.final_human_signoff_timestamp = datetime.datetime.now(datetime.timezone.utc)
        return True, f"Rubric interpretation guide successfully verified and signed off by {checklist.reviewer_name}."
