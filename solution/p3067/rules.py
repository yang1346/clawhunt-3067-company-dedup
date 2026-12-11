"""Problem / warning codes emitted by the de-duplication step (ticket 3067).

Every code here is written to ``import_issue`` with the severity listed below.
``error`` blocks the import of that row, ``warning`` lets the row through but
surfaces it on the manual-adjudication screen, ``info`` is advisory.

Field-level codes (``USCC_*``, ``PHONE_*``, ``COMPANY_*``) live in
:data:`p3067.normalize.ISSUE_CODES`; this table adds the de-duplication codes.
"""

from __future__ import annotations

__all__ = [
    "CODES",
    "DUP_SUSPECT",
    "USCC_NAME_CONFLICT",
    "TIER2_AUTO_DISABLED",
    "TIER3_MANUAL_ONLY",
    "SUGGESTED_ACTIONS",
    "ACTION_UPDATE",
    "ACTION_REVIEW",
]

#: Suspected duplicate group - one issue row per member, carrying ``group_id``.
DUP_SUSPECT = "DUP_SUSPECT"
#: Tier 1 fired but the two names fold to different ``match_key`` values.
USCC_NAME_CONFLICT = "USCC_NAME_CONFLICT"
#: Tier 2 group left in manual review because auto-linking is switched off.
TIER2_AUTO_DISABLED = "TIER2_AUTO_DISABLED"
#: Tier 3 group: a human must adjudicate, the pipeline never merges it.
TIER3_MANUAL_ONLY = "TIER3_MANUAL_ONLY"

#: The two suggested actions the pipeline can produce.
ACTION_UPDATE = "update"
ACTION_REVIEW = "review"
SUGGESTED_ACTIONS: tuple[str, str] = (ACTION_UPDATE, ACTION_REVIEW)

#: ``code -> default severity`` for every de-duplication code.
CODES: dict[str, str] = {
    DUP_SUSPECT: "warning",
    USCC_NAME_CONFLICT: "warning",
    TIER2_AUTO_DISABLED: "warning",
    TIER3_MANUAL_ONLY: "warning",
}
