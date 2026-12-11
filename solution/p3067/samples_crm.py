"""20 fictional companies "already in the CRM" for the cross-file de-dup demo.

**Every value here is fictional**, exactly like ``companies_40.json``: names come
from a closed vocabulary, telephones come from the ``1380000xxxx`` placeholder block
(middle four digits zero, i.e. recognisably synthetic), and the USCCs were
produced locally with ``p3067.normalize.make_uscc`` (valid check
digit, no real registration).

This file is the literal answer a CRM query stub would return
(``p3067.crm_stub.CrmStub``), so ``solution/scripts/dedup_cli.py --crm
solution/fixtures/crm_existing_20.json`` exercises the real cross-file path.
It deliberately overlaps the import file at all three tiers:

* ``sys:crm-01`` shares a valid USCC with import rows 1-3 (tier 1),
* ``sys:crm-04`` shares a valid USCC with import row 4 and has a different
  name (tier 1 + ``USCC_NAME_CONFLICT``),
* ``sys:crm-06`` matches import row 6's ``match_key`` without a USCC (tier 2),
* ``sys:crm-15`` shares import row 15's phone but carries a different USCC and
  a different key, i.e. a tier-3 suspect that must stay in manual review,
* the rest are unrelated members that must stay ungrouped.
"""

from __future__ import annotations

from typing import Any

__all__ = ["CRM_ROWS"]

#: Every CRM record carries the identity, tenant and the contact columns the
#: de-duplicator reads.
CRM_ROWS: list[dict[str, Any]] = [
    {"id": "crm-01", "org_id": "org-fiction-001", "name": "示例晨光科技（上海）有限责任公司",
     "uscc": "91310115MA1K2XAY8L", "phone": "13800001001", "seat_no": "A-101",
     "join_date": "2019-03-11", "address": "上海示例路1号"},
    {"id": "crm-02", "org_id": "org-fiction-001", "name": "示例晨光科技（上海）有限责任公司",
     "uscc": "91310115MA1K2XAY8L", "phone": "", "seat_no": "A-101",
     "join_date": "2020-01-01", "address": ""},
    {"id": "crm-03", "org_id": "org-fiction-001", "name": "示例晨光科技（上海）有限责任公司",
     "uscc": "91310115MA1K2XAY8L", "phone": "", "seat_no": "A-102",
     "join_date": "2021-07-01", "address": ""},
    {"id": "crm-04", "org_id": "org-fiction-001", "name": "示例晨光科技发展（上海）有限公司",
     "uscc": "91310115MA1K2XBY4X", "phone": "13800001099", "seat_no": "A-199",
     "join_date": "2019-01-01", "address": "上海示例路99号"},
    {"id": "crm-05", "org_id": "org-fiction-001", "name": "示例星火数据服务有限公司",
     "uscc": "", "phone": "13800004005", "seat_no": "B-299",
     "join_date": "2020-02-02", "address": "北京示例路99号"},
    {"id": "crm-06", "org_id": "org-fiction-001", "name": "示例星火信息技术（北京）有限公司",
     "uscc": "", "phone": "", "seat_no": "B-298",
     "join_date": "2017-04-01", "address": "北京示例路98号"},
    {"id": "crm-07", "org_id": "org-fiction-001", "name": "样例云杉管理咨询有限公司",
     "uscc": "", "phone": "13800004007", "seat_no": "B-297",
     "join_date": "2016-06-06", "address": "天津示例路97号"},
    {"id": "crm-08", "org_id": "org-fiction-001", "name": "虚构海川供应链有限公司",
     "uscc": "91320114MA1K3B2C6R", "phone": "13800004008", "seat_no": "C-399",
     "join_date": "2018-08-08", "address": "南京示例路96号"},
    {"id": "crm-09", "org_id": "org-fiction-001", "name": "示例青禾农业科技有限公司",
     "uscc": "", "phone": "13800004009", "seat_no": "D-499",
     "join_date": "2019-09-09", "address": "杭州示例路95号"},
    {"id": "crm-10", "org_id": "org-fiction-001", "name": "样例岭上教育科技有限公司",
     "uscc": "", "phone": "13800004010", "seat_no": "I-999",
     "join_date": "2020-10-10", "address": "杭州示例路94号"},
    {"id": "crm-11", "org_id": "org-fiction-001", "name": "示例沐阳文化创意有限公司",
     "uscc": "", "phone": "13800004011", "seat_no": "M-1399",
     "join_date": "2021-11-11", "address": "长沙示例路93号"},
    {"id": "crm-12", "org_id": "org-fiction-001", "name": "样例金穗食品有限公司",
     "uscc": "", "phone": "13800004012", "seat_no": "L-1299",
     "join_date": "2018-12-12", "address": "郑州示例路92号"},
    {"id": "crm-13", "org_id": "org-fiction-001", "name": "示例启明环境设备有限公司",
     "uscc": "", "phone": "13800004013", "seat_no": "M-1398",
     "join_date": "2022-01-01", "address": "长沙示例路91号"},
    {"id": "crm-14", "org_id": "org-fiction-001", "name": "虚构远洋渔业装备有限公司",
     "uscc": "91370200MA1K3R6PXQ", "phone": "13800004014", "seat_no": "L-1297",
     "join_date": "2017-03-03", "address": "青岛示例路90号"},
    # shares the phone of import row 15, produces a *different* match_key and
    # carries a different USCC -> reachable only through tier 3
    {"id": "crm-15", "org_id": "org-fiction-001", "name": "示例启明医疗控股有限公司",
     "uscc": "91330106MA1K3E5J2A", "phone": "13800002001", "seat_no": "E-599",
     "join_date": "2021-02-02", "address": "杭州示例路89号"},
    {"id": "crm-16", "org_id": "org-fiction-001", "name": "样例三叶环保工程有限公司",
     "uscc": "", "phone": "13800004016", "seat_no": "K-1199",
     "join_date": "2020-05-05", "address": "杭州示例路88号"},
    {"id": "crm-17", "org_id": "org-fiction-001", "name": "示例达观数据服务有限公司",
     "uscc": "91310120MA1K3T7U14", "phone": "13800004017", "seat_no": "L-1295",
     "join_date": "2019-07-07", "address": "上海示例路87号"},
    {"id": "crm-18", "org_id": "org-fiction-001", "name": "样例恒久人力资源有限公司",
     "uscc": "", "phone": "13800004018", "seat_no": "K-1198",
     "join_date": "2021-08-08", "address": "上海示例路86号"},
    {"id": "crm-19", "org_id": "org-fiction-001", "name": "虚构合川置业有限公司",
     "uscc": "91500105MA1K3L1M8Q", "phone": "", "seat_no": "J-1099",
     "join_date": "2018-04-04", "address": "重庆示例路85号"},
    # same name and USCC as row 1 but in another tenant -> must not group
    {"id": "crm-20", "org_id": "org-fiction-002", "name": "示例晨光科技（上海）有限责任公司",
     "uscc": "91310115MA1K2XAY8L", "phone": "13800001001", "seat_no": "A-101",
     "join_date": "2019-03-11", "address": "上海示例路1号"},
]
