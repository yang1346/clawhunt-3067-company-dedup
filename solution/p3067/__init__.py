"""``p3067`` - member-company three-tier de-duplication (ClawHunt order #3067).

Public surface::

    from p3067 import find_company_duplicates, crm_query_stub

    groups = find_company_duplicates(rows, crm_query=crm_query_stub(crm_rows))
    for group in groups:
        print(group.as_dict())

Everything exported here is import-safe from a clean checkout: the only
third-party dependency is ``rapidfuzz`` (local, offline fuzzy matching).

**All sample data in this repository is fictional** - company names, phone
numbers and unified social credit codes are generated, contain no real
registration and must not be dialled or looked up.  See ``README.md``.
"""

from __future__ import annotations

from .crm_stub import CrmCompanyQuery, CrmStub, crm_query_stub
from .dedup import (
    MASTER_PRIORITY_DOC,
    TIER3_SUGGESTED_ACTION,
    DedupConfig,
    DuplicateGroup,
    choose_master,
    duplicate_env_config,
    find_company_duplicates,
    groups_to_import_issues,
    tier1_uscc,
    tier2_match_key,
    tier3_similarity,
)
from .normalize import (
    ISSUE_CODES,
    make_uscc,
    is_valid_uscc,
    normalize_company_name,
    normalize_phone,
    normalize_text,
    validate_uscc,
)
from .rules import (
    ACTION_REVIEW,
    ACTION_UPDATE,
    CODES,
    DUP_SUSPECT,
    SUGGESTED_ACTIONS,
    TIER2_AUTO_DISABLED,
    TIER3_MANUAL_ONLY,
    USCC_NAME_CONFLICT,
)
from .synth import DEFECT_CLASSES, SynthConfig, generate_rows

__version__ = "1.0.0"

__all__ = [
    "__version__",
    # entry point + rule ladder
    "find_company_duplicates",
    "tier1_uscc",
    "tier2_match_key",
    "tier3_similarity",
    "choose_master",
    "groups_to_import_issues",
    "duplicate_env_config",
    "DedupConfig",
    "DuplicateGroup",
    "MASTER_PRIORITY_DOC",
    "TIER3_SUGGESTED_ACTION",
    # CRM interface stub
    "CrmCompanyQuery",
    "CrmStub",
    "crm_query_stub",
    # codes
    "CODES",
    "DUP_SUSPECT",
    "USCC_NAME_CONFLICT",
    "TIER2_AUTO_DISABLED",
    "TIER3_MANUAL_ONLY",
    "SUGGESTED_ACTIONS",
    "ACTION_UPDATE",
    "ACTION_REVIEW",
    # field normalisers used by the ladder
    "normalize_text",
    "normalize_company_name",
    "normalize_phone",
    "validate_uscc",
    "is_valid_uscc",
    "make_uscc",
    "ISSUE_CODES",
    # fictional data generator
    "generate_rows",
    "SynthConfig",
    "DEFECT_CLASSES",
]
