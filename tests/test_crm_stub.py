"""CRM company-query interface stub (ticket 3067, dependency S2-CRM).

The ticket allows an interface stub for "companies already in the member CRM"
and asks the README to state the integration point.  These tests pin the stub's
contract, because the real S2-CRM implementation has to honour exactly that:

* it is a one-method query object (``CrmCompanyQuery``) with no I/O;
* it hands out copies (a caller cannot corrupt the CRM snapshot);
* it is callable, so it can be passed straight to ``find_company_duplicates``;
* it reports how many times the importer queried it;
* it filters by tenant when asked.
"""

from __future__ import annotations

import socket

import pytest

from p3067 import find_company_duplicates, tier1_uscc
from p3067.crm_stub import CrmCompanyQuery, CrmStub, crm_query_stub

USCC = "91310115MA1K2XAY8L"

CRM_ROWS = [
    {"id": "c-1", "org_id": "org-a", "name": "示例晨光科技有限公司", "uscc": USCC},
    {"id": "c-2", "org_id": "org-a", "name": "示例星火信息技术有限公司", "uscc": ""},
    {"id": "c-3", "org_id": "org-b", "name": "示例谷雨能源有限公司", "uscc": ""},
]


def test_stub_implements_the_query_protocol() -> None:
    """The stub satisfies the documented ``CrmCompanyQuery`` protocol."""
    stub = crm_query_stub(CRM_ROWS)
    assert isinstance(stub, CrmCompanyQuery)
    assert len(stub) == 3


def test_stub_returns_copies() -> None:
    """Mutating what the stub returned must not change the stub's snapshot."""
    stub = CrmStub(CRM_ROWS)
    first = stub.fetch_companies()
    first[0]["name"] = "被改坏的名字"
    first.append({"id": "should-not-persist"})
    second = stub.fetch_companies()
    assert second[0]["name"] == "示例晨光科技有限公司"
    assert [row["id"] for row in second] == ["c-1", "c-2", "c-3"]


def test_stub_is_callable_and_counts_queries() -> None:
    """A callable stub is queried exactly once per de-duplication run."""
    stub = crm_query_stub(CRM_ROWS)
    rows = [{"row_no": 1, "name": "示例晨光科技有限公司", "uscc": USCC}]
    groups = find_company_duplicates(rows, crm_query=stub)
    assert stub.call_count == 1
    assert len(groups) == 1
    # CRM records are reported as ``sys:<their CRM id>``
    assert groups[0].members == ["row:1", "sys:c-1"]
    assert groups[0].suggested_action == "update"


def test_stub_tenant_filter() -> None:
    """``org_id`` filters the answer, so a scoped importer never sees other tenants."""
    scoped = CrmStub(CRM_ROWS, org_id="org-b")
    assert [row["id"] for row in scoped.fetch_companies()] == ["c-3"]
    unscoped = CrmStub(CRM_ROWS)
    assert len(unscoped.fetch_companies()) == 3


def test_stub_performs_no_io(monkeypatch: pytest.MonkeyPatch) -> None:
    """Neither the stub nor the de-duplicator opens a socket while it runs.

    The socket factories are replaced by recording spies (not by raising stubs):
    a raising stub would surface as a stack trace instead of a readable
    assertion, while a counter proves "no call at all" just as strongly.
    """
    calls: list[str] = []

    def _record_socket(*args, **kwargs):
        calls.append(f"socket{args!r}")
        raise OSError("查重过程不允许建立网络连接")

    def _record_connect(*args, **kwargs):
        calls.append(f"create_connection{args!r}")
        raise OSError("查重过程不允许建立网络连接")

    monkeypatch.setattr(socket, "socket", _record_socket)
    monkeypatch.setattr(socket, "create_connection", _record_connect)
    stub = crm_query_stub(CRM_ROWS)
    rows = [{"row_no": 1, "name": "示例晨光科技有限公司", "uscc": USCC}]
    groups = find_company_duplicates(rows, crm_query=stub)
    assert groups, "the run must still produce its group offline"
    assert calls == [], f"查重过程发起了网络调用：{calls}"


def test_include_crm_false_ignores_the_stub() -> None:
    """``include_crm=False`` runs an intra-file preview without touching the CRM."""
    stub = crm_query_stub(CRM_ROWS)
    rows = [{"row_no": 1, "name": "示例晨光科技有限公司", "uscc": USCC}]
    assert find_company_duplicates(rows, crm_query=stub, include_crm=False) == []
    assert stub.call_count == 0


def test_crm_records_participate_in_every_tier() -> None:
    """A CRM record can be tier-1, tier-2 or tier-3 evidence - and tier 3 stays review-only."""
    crm = [
        # tier 1 with the import row (same valid USCC)
        {"id": "c-tier1", "org_id": "org-a", "name": "示例晨光科技有限公司", "uscc": USCC},
        # tier 2 with the import row (same match key, no USCC on the CRM side)
        {"id": "c-tier2", "org_id": "org-a", "name": "示例星火信息技术有限责任公司", "uscc": ""},
    ]
    rows = [
        {"row_no": 1, "name": "示例晨光科技有限公司", "uscc": USCC, "org_id": "org-a"},
        {"row_no": 2, "name": "示例星火信息技术有限公司", "uscc": "", "org_id": "org-a"},
        # tier 3: similar name + same phone as the CRM record below
        {"row_no": 3, "name": "示例启明医疗器械有限公司", "uscc": "", "phone": "13800002001",
         "org_id": "org-a"},
    ]
    crm.append({"id": "c-tier3", "org_id": "org-a", "name": "示例启明医疗控股有限公司",
                "uscc": "91330106MA1K3E5J2A", "phone": "13800002001"})
    groups = find_company_duplicates(rows, crm_query=crm_query_stub(crm))
    by_member = {member: group for group in groups for member in group.members}
    assert by_member["sys:c-tier1"].tier == 1
    assert by_member["sys:c-tier2"].tier == 2
    tier3 = by_member["sys:c-tier3"]
    assert tier3.tier == 3
    assert tier3.suggested_action == "review"


def test_stub_and_real_records_agree_on_tier1_helper() -> None:
    """The stub's records are plain mappings, so the same helpers apply unchanged."""
    stub_record = crm_query_stub(CRM_ROWS).fetch_companies()[0]
    import_row = {"name": "示例晨光科技有限公司", "uscc": USCC}
    assert tier1_uscc(import_row, stub_record).same is True
