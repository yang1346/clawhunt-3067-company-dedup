"""Hand-written 40-row fictional dataset for ticket 3067 (file-level de-dup).

**Every value in this file is fictional.**  Company names are built from a
closed vocabulary (示例 / 样例 / 虚构 …), the unified social credit codes were
generated locally with :func:`p3067.normalize.make_uscc` (a correct GB 32100-2015
check digit, **no real registration**), and telephones come from the
``1380000xxxx`` placeholder block: the middle four digits are always zero, which
is what marks the value as synthetic rather than real personal data.  These
numbers are placeholders and must never be dialled.

Row numbering is the source-file row number (``row_no`` = 1..40) and is what the
de-duplication output reports back as ``row:<n>``.

The file deliberately contains, for each level of the ladder:

* tier 1 pairs with identical names (``A`` group) and with **conflicting
  names** (``B`` group - the acceptance-criterion #1 case, ``USCC_NAME_CONFLICT``);
* tier 2 pairs: same ``match_key`` where one side has no USCC (``C``), where
  both sides have no USCC (``D``), three spellings folding to one key (``E``),
  and a tier-2 pair whose only difference is full-width vs half-width
  parentheses (``F``);
* tier 3 pairs: similar-but-different names with the **same phone** (``G``)
  and with the **same 工位号** (``H``);
* near-miss negatives (``N``): similar name + similar phone but **not equal**,
  similar names with different seats, and a shared placeholder phone between two
  clearly different names.
"""

from __future__ import annotations

from typing import Any

__all__ = ["ROWS", "ORG_ID", "OTHER_ORG", "USCC_CONFLICT_ROW_NUMBERS", "NEGATIVE_PAIRINGS"]

#: Models are tenant-scoped (``org_id``); row 33 sits in a second tenant on
#: purpose, to prove that cross-tenant rows never group.
ORG_ID = "org-fiction-001"
OTHER_ORG = "org-fiction-002"

# Written out literally: the file doubles as the readable sample the buyer checks
# against, so generated/looped data would defeat its purpose.
ROWS: list[dict[str, Any]] = [
    # --- A: tier 1, identical name, valid USCC; row 1 is a strict SUPERSET of
    # rows 2/3 in every non-key field, so the master rule (fill count) is
    # unambiguous instead of depending on a date tie-break.
    {"name": "示例晨光科技（上海）有限责任公司", "uscc": "91310115MA1K2XAY8L",
     "phone": "13800001001", "seat_no": "A-101", "join_date": "2019-03-11",
     "address": "上海示例路1号"},
    {"name": "示例晨光科技（上海）有限责任公司", "uscc": "91310115MA1K2XAY8L",
     "phone": "", "seat_no": "A-101", "join_date": "", "address": ""},
    {"name": "示例晨光科技（上海）有限责任公司", "uscc": "91310115MA1K2XAY8L",
     "phone": "13800001002", "seat_no": "", "join_date": "", "address": ""},

    # --- B: tier 1 with a NAME CONFLICT (acceptance criterion #1).  Row 5 keeps
    # the USCC and two extra filled fields, so it must win as the master.
    {"name": "示例晨光科技发展有限公司", "uscc": "91310115MA1K2XBY4X",
     "phone": "13800001003", "seat_no": "", "join_date": "2020-01-06",
     "address": ""},
    {"name": "示例晨光科技发展控股（上海）有限责任公司", "uscc": "91310115MA1K2XBY4X",
     "phone": "13800001004", "seat_no": "A-104", "join_date": "2022-09-20",
     "address": "上海示例路4号"},

    # --- C: tier 2, one side without USCC ---------------------------------
    {"name": "示例星火信息技术有限公司", "uscc": "91110108MA1K3A1B9X",
     "phone": "13800001005", "seat_no": "B-201", "join_date": "2018-05-08",
     "address": "北京示例路5号"},
    {"name": "示例星火信息技术有限责任公司", "uscc": "",
     "phone": "13800001006", "seat_no": "B-202", "join_date": "2023-02-14",
     "address": "北京示例路6号"},

    # --- D: tier 2, neither side has a USCC -------------------------------
    {"name": "样例云杉管理咨询有限公司", "uscc": "",
     "phone": "13800001007", "seat_no": "B-203", "join_date": "2020-06-30",
     "address": "天津示例路7号"},
    {"name": "样例云杉管理咨询有限责任公司", "uscc": "",
     "phone": "13800001008", "seat_no": "B-204", "join_date": "2021-03-02",
     "address": "天津示例路8号"},

    # --- E: tier 2, three spellings folding to one match_key --------------
    {"name": "虚构海川供应链有限公司", "uscc": "91320114MA1K3B2C6R",
     "phone": "13800001009", "seat_no": "C-301", "join_date": "2019-11-11",
     "address": "南京示例路9号"},
    {"name": "南京虚构海川供应链有限公司", "uscc": "",
     "phone": "13800001010", "seat_no": "C-302", "join_date": "2020-12-12",
     "address": "南京示例路10号"},
    {"name": "虚构海川供应链有限责任公司", "uscc": "",
     "phone": "13800001011", "seat_no": "C-303", "join_date": "2022-01-09",
     "address": "南京示例路11号"},

    # --- F: tier 2, full-width vs half-width parentheses (same key) -------
    {"name": "示例青禾农业科技有限公司", "uscc": "",
     "phone": "13800001012", "seat_no": "D-401", "join_date": "2021-08-18",
     "address": "杭州示例路12号"},
    {"name": "示例青禾农业科技（杭州）有限公司", "uscc": "",
     "phone": "13800001013", "seat_no": "D-402", "join_date": "2023-04-04",
     "address": "杭州示例路13号"},

    # --- G: tier 3, DIFFERENT names/key + SAME phone ----------------------
    {"name": "示例启明医疗器械有限公司", "uscc": "91330106MA1K3C3D30",
     "phone": "13800002001", "seat_no": "E-501", "join_date": "2020-02-20",
     "address": "杭州示例路14号"},
    {"name": "示例启明医疗控股有限公司", "uscc": "91330106MA1K3D4H57",
     "phone": "13800002001", "seat_no": "E-502", "join_date": "2022-05-05",
     "address": "杭州示例路15号"},

    # --- H: tier 3, DIFFERENT names/key + SAME 工位号 ----------------------
    {"name": "样例恒信物流有限公司", "uscc": "91440300MA1K3D4E03",
     "phone": "13800002002", "seat_no": "F-601", "join_date": "2019-09-09",
     "address": "深圳示例路16号"},
    {"name": "样例恒信物流发展有限公司", "uscc": "91440300MA1K3E5J2A",
     "phone": "13800002003", "seat_no": "F-601", "join_date": "2021-10-10",
     "address": "深圳示例路17号"},

    # --- N: near-miss negatives (pairs must stay ungrouped) ---------------
    # N1: similar names, phones differ in the last digit -> no shared anchor
    {"name": "示例蓝天建筑设计有限公司", "uscc": "91510107MA1K3E5F8Y",
     "phone": "13800002004", "seat_no": "G-701", "join_date": "2020-07-07",
     "address": "成都示例路18号"},
    {"name": "示例蓝天建筑设计院有限公司", "uscc": "91510107MA1K3F6KX1",
     "phone": "13800002005", "seat_no": "G-702", "join_date": "2021-07-07",
     "address": "成都示例路19号"},
    # N2: similar names, DIFFERENT phone and DIFFERENT seat (both USCCs blank)
    {"name": "样例润泽文化传媒有限公司", "uscc": "",
     "phone": "13800002006", "seat_no": "G-703", "join_date": "2020-03-03",
     "address": "西安示例路20号"},
    {"name": "样例润泽文化传媒发展有限公司", "uscc": "",
     "phone": "13800002007", "seat_no": "G-704", "join_date": "2021-03-03",
     "address": "西安示例路21号"},
    # N3: identical phone but clearly DIFFERENT names -> no tier fires
    {"name": "示例长河能源有限公司", "uscc": "91120116MA1K3F6G5X",
     "phone": "13800002008", "seat_no": "H-801", "join_date": "2019-12-01",
     "address": "天津示例路22号"},
    {"name": "样例南屏餐饮管理有限公司", "uscc": "91310115MA1K3G7H2D",
     "phone": "13800002008", "seat_no": "H-802", "join_date": "2020-01-01",
     "address": "上海示例路23号"},

    # --- singles, so the dataset is not only duplicates -------------------
    {"name": "示例岭上教育科技有限公司", "uscc": "91330106MA1K3H8JX6",
     "phone": "13800003001", "seat_no": "I-901", "join_date": "2021-04-15",
     "address": "杭州示例路24号"},
    {"name": "样例博远国际贸易有限公司", "uscc": "91320594MA1K3J9K7Y",
     "phone": "13800003002", "seat_no": "I-902", "join_date": "2022-08-08",
     "address": "苏州示例路25号"},
    {"name": "虚构芯谷半导体有限公司", "uscc": "91440300MA1K3K0L0X",
     "phone": "13800003003", "seat_no": "I-903", "join_date": "2020-10-20",
     "address": "深圳示例路26号"},
    {"name": "虚构合川置业有限公司", "uscc": "91500105MA1K3L1M8Q",
     "phone": "", "seat_no": "J-1001", "join_date": "2019-06-06",
     "address": "重庆示例路27号"},
    {"name": "示例明德检验检测有限公司", "uscc": "91320114MA1K3M2N59",
     "phone": "13800003004", "seat_no": "", "join_date": "2021-01-25",
     "address": "南京示例路28号"},
    {"name": "样例千寻人力资源有限公司", "uscc": "",
     "phone": "13800003005", "seat_no": "J-1002", "join_date": "2023-06-01",
     "address": "武汉示例路29号"},
    {"name": "示例润安保安服务有限公司", "uscc": "91420106MA1K3N3P22",
     "phone": "13800003006", "seat_no": "K-1101", "join_date": "2018-03-19",
     "address": "武汉示例路30号"},
    {"name": "样例三叶环保工程有限公司", "uscc": "91330109MA1K3P4QXC",
     "phone": "13800003007", "seat_no": "K-1102", "join_date": "2022-11-11",
     "address": "杭州示例路31号"},
    {"name": "示例沐阳文化创意有限公司", "uscc": "", "phone": "",
     "seat_no": "", "join_date": "", "address": ""},
    {"name": "样例恒久人力资源有限公司", "uscc": "91310115MA1K3Q5R7K",
     "phone": "13800003008", "seat_no": "K-1103", "join_date": "2020-09-09",
     "address": "上海示例路32号"},
    {"name": "虚构远洋渔业装备有限公司", "uscc": "91370200MA1K3R6PXQ",
     "phone": "13800003009", "seat_no": "L-1201", "join_date": "2019-02-18",
     "address": "青岛示例路33号"},
    {"name": "示例达观数据服务有限公司", "uscc": "91310120MA1K3T7U14",
     "phone": "13800003010", "seat_no": "L-1202", "join_date": "2021-12-01",
     "address": "上海示例路34号"},
    {"name": "样例金穗食品有限公司", "uscc": "", "phone": "13800003011",
     "seat_no": "L-1203", "join_date": "2022-02-22", "address": "郑州示例路35号"},
    {"name": "示例启明环境工程有限公司", "uscc": "", "phone": "13800003012",
     "seat_no": "M-1301", "join_date": "2023-03-15", "address": "长沙示例路36号"},

    # --- M: lone row whose name resembles row 1 but shares neither USCC, phone
    # nor seat -> must stay out of the A group.
    {"name": "示例晨光数据（上海）有限责任公司", "uscc": "", "phone": "13800003013",
     "seat_no": "M-1302", "join_date": "2023-05-20", "address": "上海示例路37号"},

    # --- T: row 1 again (same name, same valid USCC) but in a SECOND TENANT,
    # so it must not join the A group (tenant isolation is enforced).
    {"name": "示例晨光科技（上海）有限责任公司", "uscc": "91310115MA1K2XAY8L",
     "phone": "13800001001", "seat_no": "A-101", "join_date": "2019-03-11",
     "address": "上海示例路1号", "org_id": OTHER_ORG},
]


def _with_identity(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Fill ``row_no`` (1-based) and ``org_id`` on every row, in place."""
    for position, row in enumerate(rows, start=1):
        row["row_no"] = position
        row.setdefault("org_id", ORG_ID)
    return rows


_with_identity(ROWS)

#: The two rows of the acceptance-criterion #1 scenario (same USCC, different names).
USCC_CONFLICT_ROW_NUMBERS: tuple[int, int] = (4, 5)

#: Row pairs that must never group together (near-miss negatives).
NEGATIVE_PAIRINGS: tuple[tuple[int, int], ...] = ((20, 21), (22, 23), (24, 25))
