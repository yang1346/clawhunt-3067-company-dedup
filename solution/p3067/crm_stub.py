"""CRM company-query **interface stub** (ticket 3067, dependency S2-CRM).

The ticket requires the import to be de-duplicated not only inside the file but
also against companies that already exist in the member CRM, and explicitly
allows an interface stub because ``S2-CRM`` (the CRM core object) is a separate
ticket.  This module is that stub.

Integration point
-----------------
:data:`CrmCompanyQuery` is the only thing
:func:`p3067.dedup.find_company_duplicates` needs from the CRM.  To go live,
implement the same one-method protocol over the real CRM API and pass it
instead of a stub::

    groups = find_company_duplicates(rows, crm_query=RealCrmQuery(client))

Contract the real implementation must honour:

* return **all** member companies of the relevant tenants (paged internally -
  the caller only sees one list);
* every record carries at least ``id``; ``org_id``, ``name``, ``uscc`` and
  ``phone`` are matched when present (``seat_no`` and ``join_date`` improve
  master selection);
* be read-only - de-duplication must never mutate the CRM;
* never raise for a single bad record: skip it and log, so one broken CRM row
  cannot block an import batch.

The stub below performs **no I/O at all** (no network, no disk, no database):
it returns the records captured at construction time, which keeps the tests and
the CLI fully offline and reproducible.
"""

from __future__ import annotations

from typing import Iterable, Mapping, Protocol, Sequence, runtime_checkable

__all__ = ["CrmCompanyQuery", "CrmStub", "crm_query_stub"]

#: Columns the caller may rely on.  Anything else is passed through untouched.
CRM_FIELDS: tuple[str, ...] = ("id", "org_id", "name", "uscc", "phone", "seat_no", "join_date", "address")


@runtime_checkable
class CrmCompanyQuery(Protocol):
    """One-method protocol the real CRM integration must implement."""

    def fetch_companies(self) -> Sequence[Mapping[str, object]]:
        """Return every existing member company visible to the import batch."""
        ...


class CrmStub:
    """In-memory implementation of :class:`CrmCompanyQuery`.

    Args:
        companies: records to serve.  They are copied on construction and on
            every call, so a caller cannot mutate the stub's contents.
        org_id: optional tenant filter - when given, only records with that
            ``org_id`` (or without one) are returned.  The default ``None``
            returns everything, which is what the tests use.

    Examples:
        >>> stub = CrmStub([{"id": "c1", "name": "示例科技有限公司"}])
        >>> stub.fetch_companies()[0]["id"]
        'c1'
    """

    def __init__(
        self,
        companies: Iterable[Mapping[str, object]] | None = None,
        *,
        org_id: str | None = None,
    ) -> None:
        self._companies: list[dict[str, object]] = [dict(record) for record in (companies or [])]
        self._org_id = org_id
        self.call_count = 0

    def __len__(self) -> int:
        """Number of records held by the stub."""
        return len(self._companies)

    def fetch_companies(self) -> list[dict[str, object]]:
        """Return copies of the stored records (optionally filtered by tenant)."""
        self.call_count += 1
        if self._org_id is None:
            return [dict(record) for record in self._companies]
        return [
            dict(record)
            for record in self._companies
            if str(record.get("org_id") or "") in ("", self._org_id)
        ]

    def __call__(self) -> list[dict[str, object]]:
        """Allow the stub to be passed directly as ``crm_query=...``."""
        return self.fetch_companies()


def crm_query_stub(
    companies: Iterable[Mapping[str, object]] | None = None,
) -> "CrmStub":
    """Build a :class:`CrmStub` - the callable handed to ``find_company_duplicates``.

    Args:
        companies: fictional CRM records (``id`` required, other fields optional).

    Returns:
        A :class:`CrmStub`, which is both callable and a :class:`CrmCompanyQuery`.
    """
    return CrmStub(companies)
