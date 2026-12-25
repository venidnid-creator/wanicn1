# SPDX-License-Identifier: GPL-3.0-or-later
"""แฟ้มเอกสารการจัดหา (ชุดเอกสารเรียงตามขั้นตอน) — ใช้ทั้งจัดซื้อจัดจ้างทั่วไปและจ้างเหมาบริการบุคคลธรรมดา.

ขั้นตอนตามตัวอย่างงานจริงของเจ้าของ (22 ธ.ค. 2569) และหนังสือสั่งการ:
  1 บันทึกขออนุมัติ (มอบหมายผู้จัดทำ TOR/ราคากลาง และผู้ตรวจรับ — ระเบียบฯ ข้อ 21)
  2 บันทึกรายงานผลการจัดทำร่างขอบเขตของงาน (TOR)
  3 ร่าง TOR อย่างน้อย 10 หัวข้อ (ว 159 ลว. 20 มี.ค. 2566) + คุณสมบัติด้านการเงิน (ว 124 ลว. 1 มี.ค. 2566)
    + แต้มต่อ SMEs / Made in Thailand (ว 78 ลว. 31 ม.ค. 2565) เมื่อเลือกใช้
  4 บันทึกรายงานผลการกำหนดราคากลาง
  5 แบบ บก.06 (ว 206 ลว. 1 พ.ค. 2562)
  6 บันทึกสืบราคา (พ.ร.บ.ฯ มาตรา 4 (4) ราคาที่ได้มาจากการสืบราคาจากท้องตลาด)
  7… รายงานขอซื้อ/ขอจ้าง (ข้อ 22) ใบสั่ง/สัญญา ใบตรวจรับ
การดำเนินการในระบบ e-GP หรือกรณีที่ไม่ต้องดำเนินการ (ว 322 ลว. 24 ส.ค. 2560) บันทึกไว้ในขั้นที่ 1.

ข้อมูลที่กรอกเพิ่มเก็บใน ``case_info`` (kind, ref_id, key → ข้อความ); เอกสารที่ผู้ใช้แก้ไขเองแบบ Word
เก็บใน ``case_edits`` (HTML ทั้งฉบับ) — «สร้างใหม่จากข้อมูล» ลบฉบับแก้ไขแล้วกลับไปใช้ข้อมูลล่าสุด."""
from __future__ import annotations

import json
import re
from datetime import datetime

from . import thaidate as TD
from .hire_reports import DOTS, _e, _thai_long, baht_text, budget_text, memo
from .reports import Report, money


def _extra_defaults(c):
    from .casefile_extra import extra_defaults
    return extra_defaults(c)

SQL = """
CREATE TABLE IF NOT EXISTS case_info(
  kind TEXT NOT NULL, ref_id INTEGER NOT NULL, key TEXT NOT NULL, value TEXT DEFAULT '',
  PRIMARY KEY(kind, ref_id, key));
CREATE TABLE IF NOT EXISTS case_edits(
  kind TEXT NOT NULL, ref_id INTEGER NOT NULL, doc_key TEXT NOT NULL, html TEXT NOT NULL,
  updated TEXT NOT NULL, PRIMARY KEY(kind, ref_id, doc_key));
"""

# ---------------------------------------------------------------- หนังสือสั่งการ
REF_V322 = ("หนังสือกรมบัญชีกลาง ด่วนที่สุด ที่ กค 0405.4/ว 322 ลงวันที่ 24 สิงหาคม 2560 เรื่อง แนวทางปฏิบัติในการ"
            "ดำเนินการจัดซื้อจัดจ้างผ่านระบบการจัดซื้อจัดจ้างภาครัฐด้วยอิเล็กทรอนิกส์ (e-Government Procurement : e-GP)")
REF_V159 = ("หนังสือคณะกรรมการวินิจฉัยปัญหาการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ ด่วนที่สุด ที่ กค (กวจ) 0405.4/ว 159 "
            "ลงวันที่ 20 มีนาคม 2566 เรื่อง แนวทางปฏิบัติในการจัดทำร่างรายละเอียดขอบเขตของงานทั้งโครงการ "
            "(Terms of Reference : TOR)")
REF_V206 = ("หนังสือกรมบัญชีกลาง ด่วนที่สุด ที่ กค 0433.2/ว 206 ลงวันที่ 1 พฤษภาคม 2562 เรื่อง คู่มือแนวทางการประกาศ"
            "รายละเอียดข้อมูลราคากลางและการคำนวณราคากลางเกี่ยวกับการจัดซื้อจัดจ้างของหน่วยงานของรัฐ")
REF_V9636 = ("หนังสือกระทรวงมหาดไทย ที่ มท 0808.2/ว 9636 ลงวันที่ 10 กันยายน 2567 เรื่อง หลักเกณฑ์และแนวทางการจ้าง"
             "เหมาบริการขององค์กรปกครองส่วนท้องถิ่น")
REF_V877 = ("หนังสือกรมบัญชีกลาง ด่วนที่สุด ที่ กค (กวจ) 0405.2/ว 877 ลงวันที่ 8 ธันวาคม 2568 เรื่อง ซ้อมความเข้าใจ"
            "งานจ้างเหมาบริการ (บุคคลธรรมดา) ตามพระราชบัญญัติการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560")
REF_V124 = ("หนังสือคณะกรรมการวินิจฉัยปัญหาการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ ด่วนที่สุด ที่ กค (กวจ) 0405.2/ว 124 "
            "ลงวันที่ 1 มีนาคม 2566 เรื่อง แนวทางปฏิบัติในการเร่งรัดการปฏิบัติงานตามสัญญาและการกำหนดคุณสมบัติ"
            "ของผู้มีสิทธิยื่นข้อเสนอ")
REF_V78 = ("หนังสือคณะกรรมการวินิจฉัยปัญหาการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ ด่วนที่สุด ที่ กค (กวจ) 0405.2/ว 78 "
           "ลงวันที่ 31 มกราคม 2565 เรื่อง อนุมัติยกเว้นและกำหนดแนวทางการปฏิบัติตามกฎกระทรวงกำหนดพัสดุและวิธีการ"
           "จัดซื้อจัดจ้างพัสดุที่รัฐต้องการส่งเสริมหรือสนับสนุน (ฉบับที่ 2) พ.ศ. 2563")

# ข้อระเบียบ/ข้อกฎหมาย ของบันทึกขออนุมัติ — ตามตัวอย่างของเจ้าของ (บันทึกขออนุมัติจัดจ้าง อบต.ไม้ขาว 2568–2569)
# (key, ข้อความ, เงื่อนไข) เงื่อนไข: all ทุกเรื่อง · repair ซ่อม/บำรุงรักษา · person จ้างเหมาบุคคลธรรมดา ·
# small วงเงินไม่เกิน 50,000 บาท · event จัดงาน/กิจกรรม/กีฬา
PROC_LEGAL_ITEMS = [
    ("lao", "พระราชบัญญัติสภาตำบลและองค์การบริหารส่วนตำบล พ.ศ. 2537 และที่แก้ไขเพิ่มเติมจนถึงปัจจุบัน มาตรา 59 (2) "
            "มาตรา 60 มาตรา 67 (9)", "all"),
    ("act", "พระราชบัญญัติการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560 มาตรา 4 มาตรา 8 มาตรา 9 มาตรา 55 (3) "
            "มาตรา 56 (2) (ข)", "all"),
    ("mof", "ระเบียบกระทรวงการคลังว่าด้วยการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560 ข้อ 21 ข้อ 22 ข้อ 28 (3) "
            "ข้อ 79 และข้อ 86 (1)", "all"),
    ("pay", "ระเบียบกระทรวงมหาดไทยว่าด้วยการรับเงิน การเบิกจ่ายเงิน การฝากเงิน การเก็บรักษาเงินและการตรวจเงินขององค์กร"
            "ปกครองส่วนท้องถิ่น พ.ศ. 2566 ข้อ 54 ข้อ 71 และข้อ 96", "all"),
    ("exp", "ระเบียบกระทรวงมหาดไทยว่าด้วยการเบิกค่าใช้จ่ายในการบริหารงานขององค์กรปกครองส่วนท้องถิ่น พ.ศ. 2562 ข้อ 11 (7)",
     "all"),
    ("rule", "กฎกระทรวงกำหนดวงเงินการจัดซื้อจัดจ้างพัสดุโดยวิธีเฉพาะเจาะจง วงเงินการจัดซื้อจัดจ้างที่ไม่ทำข้อตกลงเป็น"
             "หนังสือ และวงเงินการจัดซื้อจัดจ้างในการแต่งตั้งผู้ตรวจรับพัสดุ พ.ศ. 2560 ข้อ 1 และข้อ 5", "all"),
    ("a26", "ระเบียบกระทรวงการคลังว่าด้วยการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560 ข้อ 26 (แต่งตั้งบุคคลอื่น"
            "ร่วมปฏิบัติหน้าที่ ในกรณีจำเป็นหรือเพื่อประโยชน์ของหน่วยงานของรัฐ)", "outsider"),
    ("v322", None, "all"),
    ("v206", None, "all"),
    ("repair", "บันทึกข้อความ คณะกรรมการวินิจฉัยปัญหาการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ กรมบัญชีกลาง ที่ กค (กวจ) "
               "0405.4/21382 วันที่ 11 พฤษภาคม 2564 เรื่อง ข้อหารือการจัดซื้อจัดจ้างเกี่ยวกับการบำรุงรักษาพัสดุ", "repair"),
    ("v159", None, "all"),
    ("veh", "ระเบียบกระทรวงมหาดไทยว่าด้วยการใช้และรักษายานพาหนะขององค์กรปกครองส่วนท้องถิ่น พ.ศ. 2569", "vehicle"),
    ("v2600", "หนังสือกระทรวงมหาดไทย ที่ มท 0808.2/ว 2600 ลงวันที่ 2 มิถุนายน 2569 เรื่อง ซักซ้อมแนวทางปฏิบัติเกี่ยวกับ"
              "การจัดหาและบำรุงรักษารถขององค์กรปกครองส่วนท้องถิ่น", "vehicle"),
    ("v6384", "หนังสือกระทรวงมหาดไทย ด่วนที่สุด ที่ มท 0808.2/ว 6384 ลงวันที่ 31 กรกฎาคม 2569 เรื่อง กำหนดหลักเกณฑ์และ"
              "วิธีปฏิบัติตามระเบียบกระทรวงมหาดไทยว่าด้วยการใช้และรักษายานพาหนะขององค์กรปกครองส่วนท้องถิ่น พ.ศ. 2569",
     "vehicle"),
    ("v347", "หนังสือคณะกรรมการวินิจฉัยปัญหาการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ กรมบัญชีกลาง ด่วนที่สุด ที่ กค (กวจ) "
             "0405.2/ว 347 ลงวันที่ 8 กันยายน 2560 เรื่อง การเช่าและการจ้างเหมาบริการที่มีความจำเป็นต่อเนื่อง", "continuing"),
    ("rates", "หนังสือกองมาตรฐานงบประมาณ 1 สำนักงบประมาณ ธันวาคม 2568 หลักเกณฑ์และอัตราค่าใช้จ่ายประกอบการพิจารณา"
              "งบประมาณรายจ่ายประจำปีที่เบิกจ่ายในลักษณะค่าใช้สอย วัสดุ และค่าสาธารณูปโภค", "rent"),
    ("memo243", "หนังสือคณะกรรมการวินิจฉัยปัญหาการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ กรมบัญชีกลาง ด่วนที่สุด "
                "ที่ กค (กวจ) 0405.3/243 ลงวันที่ 4 มกราคม 2567 เรื่อง ข้อหารือการใช้บันทึกข้อความแทนคำสั่งแต่งตั้ง"
                "คณะกรรมการตรวจรับพัสดุ", "all"),
    ("d681", "หนังสือคณะกรรมการวินิจฉัยปัญหาการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ กรมบัญชีกลาง ด่วนที่สุด "
             "ที่ กค (กวจ) 0405.4/681 ลงวันที่ 8 ตุลาคม 2568 เรื่อง ระยะเวลาในการตรวจรับพัสดุตามระเบียบกระทรวงการคลัง"
             "ว่าด้วยการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560", "all"),
    ("v630", "หนังสือคณะกรรมการวินิจฉัยปัญหาการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ กรมบัญชีกลาง ด่วนที่สุด ที่ กค (กวจ) "
             "0405.2/ว 630 ลงวันที่ 20 สิงหาคม 2569 เรื่อง การอนุมัติยกเว้นให้สัญญาเช่า สัญญาจ้างบริการ หรือสัญญาจ้างเหมา"
             "บริการ หรือข้อตกลงเป็นหนังสือ มีผลย้อนหลัง กรณีไม่สามารถลงนามในสัญญาหรือข้อตกลงเป็นหนังสือได้ทันภายใน"
             "วันเริ่มต้นปีงบประมาณ", "continuing"),
    ("event", "หนังสือกระทรวงมหาดไทย ด่วนที่สุด ที่ มท 0808.2/ว 10635 ลงวันที่ 24 พฤศจิกายน 2568 เรื่อง ซักซ้อมแนวทาง"
              "เกี่ยวกับการจัดงาน การจัดกิจกรรมสาธารณะ การส่งเสริมกีฬาและการแข่งขันกีฬาขององค์กรปกครองส่วนท้องถิ่น",
     "event"),
    ("v9636", None, "person"),
    ("v877", "หนังสือกรมบัญชีกลาง ด่วนที่สุด ที่ กค (กวจ) 0405.2/ว 877 ลงวันที่ 8 ธันวาคม 2568 เรื่อง ซ้อมความเข้าใจ"
             "งานจ้างเหมาบริการ (บุคคลธรรมดา) ตามพระราชบัญญัติการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560", "person"),
    ("v804", "หนังสือคณะกรรมการวินิจฉัยปัญหาการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ ด่วนที่สุด ที่ กค (กวจ) 0405.2/ว 804 "
             "ลงวันที่ 12 พฤศจิกายน 2568 เรื่อง แนวทางปฏิบัติสำหรับการจัดซื้อวงเงินไม่เกิน 50,000 บาท", "small"),
    ("v763", "หนังสือกระทรวงมหาดไทย ด่วนที่สุด ที่ มท 0808.2/ว 763 ลงวันที่ 28 มกราคม 2569 เรื่อง ระเบียบกระทรวงมหาดไทย"
             "ว่าด้วยการรับเงิน การเบิกจ่ายเงิน การฝากเงิน การเก็บรักษาเงิน และการตรวจเงินขององค์กรปกครองส่วนท้องถิ่น "
             "(ฉบับที่ 2) พ.ศ. 2569 และหลักเกณฑ์วิธีปฏิบัติกรณีการยืมเงินสำหรับการจัดซื้อวงเงินไม่เกิน 50,000 บาท", "small"),
]
_REF_TEXT = {"v322": REF_V322, "v206": REF_V206, "v159": REF_V159, "v9636": REF_V9636}
# คำค้นเพื่อหาเลขข้อเมื่อผู้ใช้ตั้งรายการข้อระเบียบเอง (ตั้งค่า «proc_legal»)
_LEGAL_FIND = {"act": "พระราชบัญญัติการจัดซื้อ", "mof": "ระเบียบกระทรวงการคลัง", "rule": "กฎกระทรวงกำหนดวงเงิน",
               "v206": "ว 206", "v159": "ว 159", "d681": "/681"}
PROC_LEGAL_DEFAULT = [_REF_TEXT.get(k) or t for k, t, cond in PROC_LEGAL_ITEMS if cond == "all"]


def legal_for(store, c) -> tuple[list[str], dict]:
    """ข้อระเบียบของเรื่องนี้ และเลขข้อของแต่ละ key (ใช้อ้าง «ตามข้อ 3.x» ในข้อพิจารณา)."""
    raw = (store.setting("proc_legal") or "").strip()
    if raw:
        legal = [x.strip() for x in raw.splitlines() if x.strip()]
        idx = {}
        for k, word in _LEGAL_FIND.items():
            n = next((i for i, x in enumerate(legal, 1) if word.replace(" ", "") in x.replace(" ", "")), None)
            if n:
                idx[k] = n
        return legal, idx
    text = f"{c.verb}{c.title} {c.p['reason'] if 'reason' in c.p.keys() else ''}"
    flags = {"all": True,
             "repair": any(w in text for w in ("ซ่อม", "บำรุงรักษา")),
             "person": "บุคคลธรรมดา" in text,
             "small": 0 < c.amount <= 50000,
             "outsider": bool(c.outsiders()),
             "event": any(w in text for w in ("กีฬา", "กิจกรรม", "จัดงาน")),
             # ชุดตัวอย่าง 25 ธ.ค. 2569: ซ่อมรถยนต์ส่วนกลาง · เช่าต่อเนื่อง
             "vehicle": any(w in text for w in ("ซ่อม", "บำรุงรักษา")) and any(
                 w in text for w in ("รถยนต์", "รถจักรยานยนต์", "ยานพาหนะ", "รถบรรทุก")),
             "rent": c.verb == "เช่า",
             "continuing": "ต่อเนื่อง" in text and c.verb in ("เช่า", "จ้าง")}
    legal, idx = [], {}
    for k, t, cond in PROC_LEGAL_ITEMS:
        if flags.get(cond):
            legal.append(_REF_TEXT.get(k) or t)
            idx[k] = len(legal)
    return legal, idx


def _refs(idx, *keys):
    return " ".join(f"ข้อ 3.{idx[k]}" for k in keys if k in idx)

# ว 322 ข้อ 2.2 — การจัดซื้อจัดจ้างที่ไม่ต้องดำเนินการในระบบ e-GP
EGP_EXEMPT = [
    ("", "ดำเนินการในระบบ e-GP"),
    ("2.2.1", "ไม่ต้องดำเนินการในระบบ e-GP — วงเงินต่ำกว่า 5,000 บาท (ว 322 ข้อ 2.2.1)"),
    ("2.2.3", "ไม่ต้องดำเนินการในระบบ e-GP — กรณีตามระเบียบฯ ข้อ 79 วรรคสอง (ว 322 ข้อ 2.2.3)"),
    ("2.2.4", "ไม่ต้องดำเนินการในระบบ e-GP — จ้างเหมาบุคคลธรรมดา ตามหนังสือ กค 0421.4/ว 82 ลว. 28 ก.พ. 2556 "
              "(ว 322 ข้อ 2.2.4)"),
    ("2.2.5", "ไม่ต้องดำเนินการในระบบ e-GP — ซื้อน้ำมันเชื้อเพลิงไม่ถึง 10,000 ลิตร และไม่มีภาชนะเก็บรักษา "
              "(ว 322 ข้อ 2.2.5)"),
]

# ว 124 — ทุนจดทะเบียนขั้นต่ำของนิติบุคคล (ยังไม่มีงบแสดงฐานะการเงิน) ตามมูลค่าการจัดซื้อจัดจ้าง
CAPITAL_STEPS = [(1e6, 0), (5e6, 1e6), (10e6, 2e6), (20e6, 3e6), (60e6, 8e6), (150e6, 20e6), (300e6, 60e6),
                 (500e6, 100e6), (float("inf"), 200e6)]

SURVEY_METHODS = ["สืบราคาด้วยโทรศัพท์", "สืบราคาที่บริษัท/ห้าง/ร้าน", "สืบราคาจากเว็บไซต์", "ใบเสนอราคา"]


def min_capital(amount: float) -> float:
    for top, cap in CAPITAL_STEPS:
        if amount <= top:
            return cap
    return CAPITAL_STEPS[-1][1]


def _strip_verb(title: str, verb: str) -> str:
    """«จ้างเหมา…» กับคำกริยา «จ้าง» → «เหมา…» เพื่อไม่ให้เป็น «จ้างจ้างเหมา…» ในเอกสาร."""
    t = (title or "").strip()
    for w in (f"จัด{verb}", verb):
        if w and t.startswith(w) and len(t) > len(w):
            return t[len(w):].lstrip()
    return t


def _lines_html(text: str) -> str:
    return "<br>".join(_e(x) for x in (text or "").splitlines())


# ================================================================== store
class CaseMixin:
    def _case_init(self):
        self.con.executescript(SQL)

    def case_info(self, kind, ref_id) -> dict:
        if not ref_id:
            return {}
        return {r["key"]: r["value"] for r in self.con.execute(
            "SELECT key, value FROM case_info WHERE kind=? AND ref_id=?", (kind, ref_id))}

    def set_case_info(self, kind, ref_id, values: dict):
        with self.con:
            for k, v in values.items():
                if isinstance(v, (list, tuple, dict)):
                    v = json.dumps(v, ensure_ascii=False)
                elif isinstance(v, float):
                    v = f"{v:.2f}"
                self.con.execute("INSERT OR REPLACE INTO case_info(kind, ref_id, key, value) VALUES(?,?,?,?)",
                                 (kind, ref_id, k, "" if v is None else str(v)))

    def case_edit(self, kind, ref_id, key):
        r = self.con.execute("SELECT html FROM case_edits WHERE kind=? AND ref_id=? AND doc_key=?",
                             (kind, ref_id, key)).fetchone()
        return r["html"] if r else None

    def case_edits(self, kind, ref_id) -> dict:
        return {r["doc_key"]: r["updated"] for r in self.con.execute(
            "SELECT doc_key, updated FROM case_edits WHERE kind=? AND ref_id=?", (kind, ref_id))}

    def save_case_edit(self, kind, ref_id, key, html):
        with self.con:
            self.con.execute("INSERT OR REPLACE INTO case_edits VALUES(?,?,?,?,?)",
                             (kind, ref_id, key, html, datetime.now().strftime("%Y-%m-%d %H:%M")))

    def clear_case_edit(self, kind, ref_id, key):
        with self.con:
            self.con.execute("DELETE FROM case_edits WHERE kind=? AND ref_id=? AND doc_key=?", (kind, ref_id, key))


# ================================================================== กรณีจัดซื้อจัดจ้างทั่วไป
class ProcCase:
    """ข้อมูลของการจัดหาหนึ่งรายการ + ค่าที่กรอกเพิ่ม + ค่าเริ่มต้นตามหนังสือสั่งการ."""

    kind = "proc"

    def __init__(self, store, pid):
        from .reports import _proc_div
        self.s, self.id = store, pid
        self.p = store.procurement(pid)
        self.info = store.case_info("proc", pid)
        self.did = _proc_div(store, self.p)
        self.verb = self.p["kind"]                       # ซื้อ จ้าง เช่า แลกเปลี่ยน
        self.title = _strip_verb(self.p["title"], self.verb)
        self.org = store.setting("org_name") or ""
        top = store.top_division(self.did) if self.did else None
        self.top_name = top["name"] if top else ""
        self.lines = store.lines(pid)
        self.amount = float(self.p["amount"] or sum((ln["qty"] or 0) * (ln["unit_price"] or 0) for ln in self.lines))

    # ---- ค่า (ที่กรอก หรือค่าเริ่มต้น)
    def get(self, key, default=""):
        v = (self.info.get(key) or "").strip()
        return v if v else default

    def defaults(self) -> dict:
        """ค่าเริ่มต้นของทุกช่อง (แสดงในหน้าต่างกรอกข้อมูลให้แก้ไขได้ — ทุกช่องมีที่มา)."""
        p, st = self.p, self.s.settings()
        members = []
        from .procurement import parse_members
        if "committee_members" in p.keys():
            members = parse_members(p["committee_members"])
        insp, insp_pos = (members[0][0], members[0][1]) if members else (p["committee"] or "", "")
        fine = self.s.fnum("fine_rate_hire" if self.verb == "จ้าง" else "fine_rate", 0.1 if self.verb == "จ้าง" else 0.2)
        place = f"{self.org} {st.get('org_address') or ''}".strip()
        due = (f"ภายใน {(TD.parse(p['due_date']) - TD.parse(p['date_request'])).days} วัน"
               if p["due_date"] and p["date_request"] and TD.parse(p["due_date"]) > TD.parse(p["date_request"])
               else "ภายใน 5 วันทำการ")
        quals = [
            "มีความสามารถตามกฎหมาย", "ไม่เป็นบุคคลล้มละลาย", "ไม่อยู่ระหว่างเลิกกิจการ",
            "ไม่เป็นบุคคลซึ่งอยู่ระหว่างถูกระงับการยื่นข้อเสนอหรือทำสัญญากับหน่วยงานของรัฐตามมาตรา 106 วรรคสาม",
            "ไม่เป็นบุคคลซึ่งถูกแจ้งเวียนชื่อให้เป็นผู้ทิ้งงานของหน่วยงานของรัฐตามมาตรา 109",
            "คุณสมบัติหรือไม่มีลักษณะต้องห้ามอื่นตามที่คณะกรรมการนโยบายประกาศกำหนดในราชกิจจานุเบกษา",
            f"เป็นบุคคลธรรมดาหรือนิติบุคคล ที่มีอาชีพ{'ขาย' if self.spec else 'รับ' + self.verb if self.verb == 'จ้าง' else 'ให้' + self.verb}"
            + ("พัสดุดังกล่าว" if self.spec else "งานดังกล่าว")]
        cap = min_capital(self.amount)
        if self.amount > 1_000_000:                 # ว 124: คุณสมบัติด้านการเงิน
            quals.append("กรณีเป็นนิติบุคคลที่จดทะเบียนเกินกว่า 1 ปี ต้องมีมูลค่าสุทธิของกิจการเป็นบวก "
                         "(ตามงบแสดงฐานะการเงินปีสุดท้าย) กรณียังไม่มีงบแสดงฐานะการเงิน ต้องมีทุนจดทะเบียนที่เรียกชำระแล้ว"
                         f"ไม่ต่ำกว่า {money(cap)} บาท (ว 124)")
        if self.amount > 500_000:
            quals.append("กรณีเป็นบุคคลธรรมดา ต้องมีเงินฝากคงเหลือในบัญชีธนาคาร ณ วันยื่นข้อเสนอ ไม่น้อยกว่า 1 ใน 4 "
                         "ของวงเงินงบประมาณ (ว 124)")
        scope = [f"{self.verb}{self.title} มีรายละเอียดดังนี้"] + [
            f"4.{i} {ln['name']} จำนวน {ln['qty']:g} {ln['unit'] or ''}".rstrip() for i, ln in enumerate(self.lines, 1)]
        if len(self.lines) > 10:                  # รายการยาว: อ้างเอกสารแนบท้าย (ชุดตัวอย่าง 32 / 70 รายการ)
            scope = [f"{self.verb}{self.title} จำนวน {len(self.lines)} รายการ รายละเอียดคุณลักษณะเฉพาะของแต่ละรายการ"
                     "ตามเอกสารแนบท้าย"]
        return {
            "doc1_no": "", "doc1_date": p["date_request"] or "", "doc2_no": "", "doc2_date": "",
            "doc3_no": "", "doc3_date": "",
            "plan_ref": f"ตามแผนการจัดซื้อจัดจ้างประจำปีงบประมาณ พ.ศ. {p['fy']}",
            "facts": p["reason"] or "",
            "tor_by": p["preparer"] if "preparer" in p.keys() else "",
            "tor_by_pos": p["preparer_pos"] if "preparer_pos" in p.keys() else "",
            "price_by": "", "price_by_pos": "",
            "inspector": insp, "inspector_pos": insp_pos, "report_days": "10",
            "tor_by_src": "ใน", "price_by_src": "ใน", "inspector_src": "ใน", "outsider_reason": "",
            "egp_exempt": "2.2.1" if self.amount < 5000 else "",
            "egp_no": p["egp_no"] or "",
            "tor_background": "",
            "tor_objective": p["reason"] or f"เพื่อ{self.verb}{self.title} ให้ใช้งานได้ตามวัตถุประสงค์",
            "tor_quals": "\n".join(f"3.{i} {q}" for i, q in enumerate(quals, 1)),
            "tor_scope": "\n".join(scope),
            "tor_delivery": f"กำหนดเวลาส่งมอบ{due} นับถัดจากวันลงนามในใบสั่ง{self.verb} ณ {place}",
            "tor_criteria": f"การพิจารณาผลการยื่นข้อเสนอครั้งนี้ {self.org} จะพิจารณาตัดสินโดยใช้เกณฑ์ราคา",
            "tor_sme": "ไม่ใช้",
            "tor_budget": "",
            "tor_payment": (f"กำหนดงวดงานจำนวน {int(p['installments'] or 1) if 'installments' in p.keys() else 1} งวด "
                            f"และจ่ายเงินให้กับ{self.seller} เมื่อได้ส่งมอบ{'พัสดุ' if self.spec else 'งาน'}ถูกต้องครบถ้วนตามใบสั่ง และ"
                            f"{self.org} ได้ตรวจรับพัสดุถูกต้องครบถ้วนเรียบร้อยแล้ว"),
            "tor_fine": (f"กรณีที่{self.seller}ไม่สามารถส่งมอบ{'พัสดุ' if self.spec else 'งาน'}ได้ตามกำหนดไว้ในใบสั่ง "
                         f"{self.buyer}มีสิทธิเรียกค่าปรับในอัตราร้อยละ {fine:.2f} "
                         + ("ของราคาพัสดุที่ยังไม่ได้ส่งมอบ" if self.spec else "ของราคางานจ้าง")
                         + (" แต่ต้องไม่ต่ำกว่าวันละ 100 บาท" if self.verb == "จ้าง" else "")
                         + " จนกว่าจะได้ส่งมอบพัสดุถูกต้องครบถ้วน"),
            "tor_warranty": (f"{self.seller}ต้องรับประกันความชำรุดบกพร่อง ไม่น้อยกว่า 1 ปี นับถัดจากวันที่ได้ตรวจรับพัสดุ"
                             "ถูกต้องครบถ้วนแล้ว" if self.verb == "ซื้อ" else
                             f"{self.seller}ต้องรับประกันความชำรุดบกพร่อง - ปี - เดือน - วัน นับถัดจากวันที่ส่งมอบ"
                             "และได้ตรวจรับพัสดุถูกต้องครบถ้วนแล้ว"),
            "price_date": "", "price_note": "",
            "price_unit": "",
            "price_sources": "", "survey_date": "", "survey_method": SURVEY_METHODS[0], "survey_phone": "",
            "survey_by": st.get("officer") or "", "survey_by_pos": st.get("officer_pos") or "",
            "survey_vendors": p["vendor"] or "",
            "survey_rows": json.dumps([[ln["name"], ln["qty"] or 1, ln["unit"] or "", ln["unit_price"] or 0, 0, 0, ""]
                                       for ln in self.lines]
                                      or [[self.p["title"], 1, "งาน", self.amount, 0, 0, ""]],   # ไม่มีรายการย่อย
                                      ensure_ascii=False),
            **_extra_defaults(self),
        }

    def value(self, key):
        if getattr(self, "_d", None) is None:
            self._d = self.defaults()
        return self.get(key, self._d.get(key, ""))

    def doc(self, n):
        return self.value(f"doc{n}_no"), self.value(f"doc{n}_date") or None

    def ref(self, n):
        pre = self.s.setting("doc_prefix") or ""
        no, d = self.doc(n)
        return f"ที่ {_e(pre)}{'/' if pre else ''}{_e(no or DOTS)} ลงวันที่ {_thai_long(d) if d else DOTS}"

    def budget(self):
        return (budget_text(self.s, self.p["budget_item_id"], self.top_name, self.id)
                if self.p["budget_item_id"] else DOTS)

    def subject1(self):
        return f"ขออนุมัติ{'จัด' + self.verb if self.verb in ('ซื้อ', 'จ้าง', 'เช่า') else self.verb}{self.title}"

    def route(self):
        route = self.s.route(self.did) if self.did else []
        st = self.s.settings()
        sender = ("ผู้เสนอ", self.value("tor_by") or "", self.value("tor_by_pos") or "")
        if route and route[0][0] == "ผู้เสนอ":
            sender = ("", route[0][1] or st.get("officer") or "", route[0][2])
        rest = [x for x in route if x[0] != "ผู้เสนอ"]
        if not rest:
            rest = [("ความเห็นหัวหน้าเจ้าหน้าที่", st.get("head_officer") or "", st.get("head_officer_pos") or ""),
                    ("คำสั่ง", st.get("head") or "", st.get("head_pos") or "")]
        return sender, rest

    # ---- ซื้อ / แลกเปลี่ยน → รายละเอียดคุณลักษณะเฉพาะ · จ้าง / เช่า → ขอบเขตของงาน (ระเบียบฯ ข้อ 21; เจ้าของ 25 ธ.ค. 2569)
    @property
    def spec(self) -> bool:
        return self.verb in ("ซื้อ", "แลกเปลี่ยน")

    @property
    def doc_name(self) -> str:
        return ("รายละเอียดคุณลักษณะเฉพาะของพัสดุ (Specification)" if self.spec
                else "ร่างขอบเขตของงาน (Terms of Reference : TOR)")

    @property
    def maker(self) -> str:
        return "ผู้จัดทำรายละเอียดคุณลักษณะเฉพาะ" if self.spec else "ผู้จัดทำร่างขอบเขตของงาน"

    @property
    def seller(self) -> str:
        return {"ซื้อ": "ผู้ขาย", "แลกเปลี่ยน": "คู่สัญญา", "เช่า": "ผู้ให้เช่า"}.get(self.verb, "ผู้รับจ้าง")

    @property
    def buyer(self) -> str:
        return {"ซื้อ": "ผู้ซื้อ", "แลกเปลี่ยน": self.org or "หน่วยงาน", "เช่า": "ผู้เช่า"}.get(self.verb, "ผู้ว่าจ้าง")

    # ---- ข้อ 26: แต่งตั้ง/มอบหมายจากบุคคลในหน่วยงานก่อน บุคคลภายนอกต้องมีเหตุผลความจำเป็น (เจ้าของ 25 ธ.ค. 2569)
    ROLES = (("tor_by", None), ("price_by", "ผู้กำหนดราคากลาง"), ("inspector", "ผู้ตรวจรับพัสดุ"))

    def outsiders(self) -> list[str]:
        """บทบาทที่เลือกเป็นบุคคลภายนอก (ชื่อบทบาท)."""
        out = []
        for k, lab in self.ROLES:
            if self.value(f"{k}_src") == "นอก" and (k != "price_by" or self.value("price_by")):
                out.append(lab or self.maker)
        return out

    def ext(self, key) -> str:
        return " (บุคคลภายนอก)" if self.value(f"{key}_src") == "นอก" else ""

    def boss(self):
        """ผู้มีอำนาจ เช่น «นายกองค์การบริหารส่วนตำบลไม้ขาว» (คำขึ้นต้น «เรียน» ของบันทึก)."""
        st = self.s.settings()
        pos = st.get("head_pos") or ""
        if pos in ("", "หัวหน้าหน่วยงานของรัฐ"):
            pos = "นายก" + self.org if self.org.startswith("องค์การ") or self.org.startswith("เทศบาล") else "ผู้บริหาร"
        return re.sub(r"\s*\(.*?\)\s*$", "", pos)

    def report_route(self):
        """เส้นทางของบันทึกรายงานผล (ขั้น 2 และ 4) ตามตัวอย่างของเจ้าของ: ไม่ผ่านเจ้าหน้าที่ —
        ผอ.กองคลัง → ปลัด → นายก."""
        _, rest = self.route()
        out = []
        for role, name, pos in rest:
            if role == "ความเห็นเจ้าหน้าที่":
                continue
            out.append((role.replace("/หัวหน้าเจ้าหน้าที่", ""), name, pos))
        return out

    def survey(self):
        vendors = [v.strip() for v in self.value("survey_vendors").splitlines() if v.strip()][:3] or [""]
        try:
            rows = json.loads(self.value("survey_rows") or "[]")
        except ValueError:
            rows = []
        return vendors, rows

    def survey_totals(self):
        vendors, rows = self.survey()
        tot = [0.0] * len(vendors)
        for r in rows:
            q = float(r[1] or 0)
            for i in range(len(vendors)):
                tot[i] += q * float((r[3 + i] if 3 + i < len(r) else 0) or 0)
        return vendors, tot

    def median(self):
        mp = float(self.p["median_price"] or 0)
        if mp:
            return mp
        _, tot = self.survey_totals()
        pos = [t for t in tot if t > 0]
        return min(pos) if pos else self.amount


# ------------------------------------------------------------------ เอกสาร (จัดซื้อจัดจ้างทั่วไป)
def proc_approval_memo(store, pid) -> Report:
    """1 — บันทึกขออนุมัติ (เรื่องเดิม ข้อเท็จจริง ข้อระเบียบ ข้อพิจารณา: มอบหมายผู้จัดทำ TOR/ราคากลาง ผู้ตรวจรับ)."""
    c = ProcCase(store, pid)
    legal, idx = legal_for(store, c)
    days = c.value("report_days") or "10"
    ex = c.value("egp_exempt")
    egp = dict(EGP_EXEMPT).get(ex, "")
    prop = [f"4.1 เห็นควรอนุมัติให้ดำเนินการ{_e(c.verb)}{_e(c.title)} ตามข้อ 2 โดย{_e(c.p['method'] or 'วิธีเฉพาะเจาะจง')} "
            "(ตามนัยข้อระเบียบ/ข้อกฎหมาย ข้อ 3) โดยเบิกจ่ายจากงบประมาณตามข้อ 1",
            f"4.2 เห็นควรมอบหมายให้ {_e(c.value('tor_by') or DOTS)} ตำแหน่ง {_e(c.value('tor_by_pos') or DOTS)}{c.ext('tor_by')} "
            f"เป็น{c.maker}{'ของพัสดุ (Specification)' if c.spec else ' (Terms of Reference : TOR)'} รวมทั้งกำหนดหลักเกณฑ์"
            "การพิจารณาคัดเลือกข้อเสนอ"
            + (f" และให้ {_e(c.value('price_by'))} ตำแหน่ง {_e(c.value('price_by_pos') or DOTS)}{c.ext('price_by')} เป็นผู้กำหนดราคากลาง"
               if c.value("price_by") and c.value("price_by") != c.value("tor_by") else " และกำหนดราคากลาง")
            + (f" ตาม{_refs(idx, 'act', 'mof', 'v159')} ในส่วนที่เกี่ยวข้อง" if _refs(idx, 'act', 'mof', 'v159') else "")
            + f" แล้วรายงานให้{_e(c.boss())} ให้ความเห็นชอบและอนุมัติ เมื่อ{_e(c.boss())} เห็นชอบและอนุมัติแล้ว"
            + (f" ให้ดำเนินการใน{_refs(idx, 'act', 'v206')} ในส่วนที่เกี่ยวข้องต่อไป" if _refs(idx, 'act', 'v206')
               else " ให้ดำเนินการต่อไป")
            + f" โดยให้ผู้ที่ได้รับมอบหมายรายงานผลให้ทราบภายใน {_e(days)} วัน นับจากวันที่ได้รับทราบการมอบหมาย"
            "ให้ปฏิบัติหน้าที่",
            f"4.3 เห็นควรมอบหมายให้ {_e(c.value('inspector') or DOTS)} ตำแหน่ง {_e(c.value('inspector_pos') or DOTS)}{c.ext('inspector')} "
            "เป็นผู้ตรวจรับพัสดุ" + (f" ตาม{_refs(idx, 'rule', 'd681')} ในส่วนที่เกี่ยวข้อง" if _refs(idx, 'rule', 'd681')
                                    else "")
            + " ทำการตรวจรับพัสดุให้เป็นไปตามเงื่อนไขของสัญญาหรือข้อตกลงนั้น โดยให้ผู้ที่ได้รับมอบหมายตรวจรับพัสดุดังนี้",
            "4.3.1 กรณีสัญญามีงวดงานงวดเดียว ให้ตรวจรับและรายงานผลให้ผู้บริหารทราบภายใน 5 วันทำการ หลังจากที่คู่สัญญา"
            "ส่งมอบพัสดุ",
            "4.3.2 กรณีสัญญามีงวดงานหลายงวด ให้ตรวจรับพัสดุระหว่างงวดภายใน 3 วันทำการ หลังจากที่คู่สัญญาส่งมอบพัสดุ "
            "สำหรับงวดสุดท้ายให้ตรวจรับภายใน 5 วันทำการ หลังจากที่คู่สัญญาส่งมอบพัสดุ"]
    from . import casefile_extra as CX
    if CX.tor_committee(c):                       # คณะกรรมการจัดทำ Spec/TOR และกำหนดราคากลาง (ชุดตัวอย่าง 25 ธ.ค. 2569)
        ms = CX.tor_members(c)
        prop[1] = (f"4.2 เห็นควรแต่งตั้ง{CX.committee_name(c)} สำหรับการ{_e(c.verb)}{_e(c.title)} ประกอบด้วย "
                   + " ".join(f"{i}) {_e(n)} ตำแหน่ง {_e(pp)} {_e(r)}" for i, (n, pp, r) in enumerate(ms, 1))
                   + " ให้มีหน้าที่จัดทำ" + ("รายละเอียดคุณลักษณะเฉพาะของพัสดุ" if c.spec else "ร่างขอบเขตของงาน")
                   + " กำหนดหลักเกณฑ์การพิจารณาคัดเลือกข้อเสนอ และกำหนดราคากลาง แล้วรายงานผลให้"
                   + f"{_e(c.boss())} ทราบภายใน {_e(days)} วัน")
    if CX.insp_committee(c):
        ms = CX.insp_members(c)
        prop[2] = ("4.3 เห็นควรแต่งตั้งคณะกรรมการตรวจรับพัสดุ ประกอบด้วย "
                   + " ".join(f"{i}) {_e(n)} ตำแหน่ง {_e(pp)} {_e(r)}" for i, (n, pp, r) in enumerate(ms, 1))
                   + " ทำการตรวจรับพัสดุให้เป็นไปตามเงื่อนไขของสัญญาหรือข้อตกลงนั้น ตามระเบียบฯ ข้อ 175 ดังนี้")
    out = c.outsiders()
    if out:                                       # ข้อ 26 — เหตุผลความจำเป็นที่ต้องแต่งตั้งบุคคลภายนอก
        ref26 = _refs(idx, "a26") or "ระเบียบกระทรวงการคลังฯ ข้อ 26"
        prop.append(f"4.3.3 การมอบหมาย{' และ'.join(out)} ซึ่งเป็นบุคคลภายนอก เนื่องจาก"
                    f"{_e(c.value('outsider_reason') or DOTS)} จึงมีความจำเป็นต้องแต่งตั้งบุคคลภายนอกร่วมปฏิบัติหน้าที่ "
                    f"เพื่อประโยชน์ของ{_e(c.org)} ตาม{ref26}")
    if egp:
        prop.append(f"4.4 การดำเนินการในระบบการจัดซื้อจัดจ้างภาครัฐด้วยอิเล็กทรอนิกส์: {_e(egp)}"
                    + (f" เลขที่โครงการ {_e(c.value('egp_no'))}" if c.value("egp_no") else ""))
    elif c.value("egp_no"):
        prop.append(f"4.4 ดำเนินการในระบบ e-GP เลขที่โครงการ {_e(c.value('egp_no'))}")
    secs = [("1. เรื่องเดิม", [_e(c.value("plan_ref")), c.budget()]),
            ("2. ข้อเท็จจริง", [_lines_html(c.value("facts")) or DOTS]
             + ([f"สัญญาเดิม: {_e(c.value('prev_contract'))}"] if c.value("prev_contract") else [])),
            ("3. ข้อระเบียบ/ข้อกฎหมาย", [f"3.{i} {_e(x)}" for i, x in enumerate(legal, 1)]),
            ("4. ข้อพิจารณา/ข้อเสนอ", [f"เพื่อให้การจัด{_e(c.verb)}ฯ ในครั้งนี้เป็นไปด้วยความถูกต้องตามระเบียบฯ และหนังสือสั่งการ"
                                      "ที่เกี่ยวข้อง เห็นควรดำเนินการดังนี้"] + prop)]
    sender, rest = c.route()
    no, d = c.doc(1)
    r = memo(store, c.did, no, d, c.subject1(), secs, sender, rest, closing="จึงเรียนมาเพื่อโปรดพิจารณาอนุมัติ")
    r.division_id = c.did
    return r


def proc_tor_report_memo(store, pid) -> Report:
    """2 — บันทึกรายงานผลการจัดทำร่างขอบเขตของงาน (จ้าง/เช่า) หรือรายละเอียดคุณลักษณะเฉพาะ (ซื้อ/แลกเปลี่ยน)."""
    c = ProcCase(store, pid)
    secs = [("1. เรื่องเดิม", [f"ตามบันทึกข้อความ {c.ref(1)} เรื่อง {_e(c.subject1())} และได้มอบหมาย{c.maker}"
                              + ("ของพัสดุ (Specification)" if c.spec else " (Terms of Reference : TOR)")
                              + f" โดยเบิกจ่ายจาก{c.budget()}"]),
            ("2. ข้อเท็จจริง", [f"บัดนี้ ข้าพเจ้าได้ดำเนินการกำหนด{c.doc_name.split(' (')[0]} รวมทั้งกำหนดหลักเกณฑ์การพิจารณา"
                               f"คัดเลือกข้อเสนอ สำหรับการ{_e(c.verb)}{_e(c.title)} เรียบร้อยแล้ว รายละเอียดปรากฏตาม"
                               "เอกสารแนบท้ายบันทึกข้อความฉบับนี้"]),
            ("3. ข้อกฎหมาย/ข้อระเบียบ", [
                "3.1 พระราชบัญญัติสภาตำบลและองค์การบริหารส่วนตำบล พ.ศ. 2537 และที่แก้ไขเพิ่มเติมจนถึงปัจจุบัน "
                "มาตรา 59 (2) มาตรา 60 มาตรา 67 (9)",
                "3.2 พระราชบัญญัติการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560 มาตรา 8 มาตรา 9",
                "3.3 ระเบียบกระทรวงการคลังว่าด้วยการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560 ข้อ 21 วรรคแรก",
                f"3.4 {_e(REF_V159)}"] + ([           # จ้างเหมาบุคคลธรรมดา: ว 9636 (มท.) และ ว 877 (กวจ)
                f"3.5 {_e(REF_V9636)}", f"3.6 {_e(REF_V877)}"] if isinstance(c, HireCase) else [])),
            ("4. ข้อพิจารณา/ข้อเสนอแนะ", [f"{c.maker} สำหรับการ{_e(c.verb)}{_e(c.title)} ได้ดำเนินการจัดทำ"
                                         f"{_e(c.doc_name)} เรียบร้อยแล้ว (ตามข้อกฎหมาย/ข้อระเบียบ "
                                         "ข้อ 3) จึงขอรายงานผลการดำเนินการมาเพื่อพิจารณาให้ความเห็นชอบและอนุมัติต่อไป"])]
    rest = c.report_route()
    no, d = c.doc(2)
    from . import casefile_extra as CX
    if CX.tor_committee(c):
        secs[0] = ("1. เรื่องเดิม", [f"ตามคำสั่ง{c.org} ที่ {c.value('tor_order_no') or '....'} ลงวันที่ "
                                    f"{_thai_long(c.value('tor_order_date')) if c.value('tor_order_date') else DOTS} "
                                    f"เรื่อง แต่งตั้ง{CX.committee_name(c)} สำหรับการ{c.verb}{c.title}"])
        secs[1] = ("2. ข้อเท็จจริง", [f"บัดนี้ {CX.committee_name(c)} ตามคำสั่งดังกล่าว ได้ประชุมและดำเนินการจัดทำ"
                                     f"{c.doc_name.split(' (')[0]} รวมทั้งกำหนดหลักเกณฑ์การพิจารณาคัดเลือกข้อเสนอ "
                                     f"สำหรับการ{c.verb}{c.title} เรียบร้อยแล้ว รายละเอียดปรากฏตามเอกสารแนบ"])
        secs[3] = ("4. ข้อพิจารณา/ข้อเสนอแนะ", [f"จึงเรียนมาเพื่อโปรดพิจารณาให้ความเห็นชอบ{c.doc_name.split(' (')[0]} "
                                               "เพื่อดำเนินการจัดหาพัสดุครั้งนี้ต่อไป"])
    r = memo(store, c.did, no, d, f"รายงานผลการดำเนินการจัดทำ{c.doc_name} จัด{c.verb}{c.title}", secs,
             (f"{c.maker}ฯ", c.value("tor_by"), c.value("tor_by_pos")), rest)
    if CX.tor_committee(c):
        CX.sign_as_committee(r, CX.tor_members(c))
    r.division_id = c.did
    return r


def tor_sections(c) -> list[tuple[str, str]]:
    """ร่าง TOR 10 หัวข้อ ตาม ว 159 (แนวทางที่ 2) — html."""
    bg = c.value("tor_background")
    bg_html = (_lines_html(bg) if bg else
               f"1.1 {c.budget()}<br>1.2 บันทึกข้อความ {c.ref(1)} เรื่อง {_e(c.subject1())}")
    crit = _e(c.value("tor_criteria"))
    if c.value("tor_sme") == "ใช้":
        crit += ("<br>กรณีผู้ยื่นข้อเสนอเป็นผู้ประกอบการวิสาหกิจขนาดกลางและขนาดย่อม (SMEs) เสนอราคาสูงกว่าราคาต่ำสุด"
                 "ของผู้ยื่นข้อเสนอรายอื่นไม่เกินร้อยละ 10 ให้จัดซื้อจัดจ้างจากผู้ประกอบการ SMEs และพัสดุที่ได้รับการรับรอง"
                 "ผลิตภัณฑ์อุตสาหกรรม/สินค้าที่ผลิตภายในประเทศไทย (Made in Thailand) ได้แต้มต่อตามกฎกระทรวงฯ (ว 78)")
    bud = c.value("tor_budget")
    bud_html = _lines_html(bud) if bud else (f"{c.budget()}<br>วงเงินที่จะ{_e(c.verb)}ครั้งนี้ {money(c.amount)} บาท "
                                             f"({baht_text(c.amount)})")
    return [("1. ความเป็นมา", bg_html),
            ("2. วัตถุประสงค์", _lines_html(c.value("tor_objective"))),
            ("3. คุณสมบัติผู้ประสงค์จะเสนอราคา", _lines_html(c.value("tor_quals"))),
            ("4. รายละเอียดคุณลักษณะเฉพาะของพัสดุ" if c.spec else "4. ขอบเขตของงาน", _lines_html(c.value("tor_scope"))),
            ("5. กำหนดเวลาส่งมอบพัสดุ" if c.spec else "5. กำหนดเวลาแล้วเสร็จ/ส่งมอบงาน",
             _lines_html(c.value("tor_delivery"))),
            ("6. หลักเกณฑ์การพิจารณาคัดเลือกข้อเสนอ", crit),
            ("7. วงเงินงบประมาณ/วงเงินที่ได้รับจัดสรร", bud_html),
            ("8. งวดงานและการจ่ายเงิน", _lines_html(c.value("tor_payment"))),
            ("9. อัตราค่าปรับ", _lines_html(c.value("tor_fine"))),
            ("10. การกำหนดระยะเวลารับประกันความชำรุดบกพร่อง (ถ้ามี)", _lines_html(c.value("tor_warranty")))]


def proc_tor(store, pid) -> Report:
    """3 — ร่างรายละเอียดขอบเขตของงาน (TOR)."""
    c = ProcCase(store, pid)
    r = Report(store, c.doc_name if c.spec else "ร่างรายละเอียดขอบเขตของงาน (Terms of Reference : TOR)",
               f"{c.verb}{c.title} ด้วย{c.p['method'] or 'วิธีเฉพาะเจาะจง'}")
    r.head_html = (f"<p align=center style='font-size:18pt'><b>{_e(r.title)}</b><br>{_e(r.subtitle)}<br>"
                   "******************************************</p>")
    r.before = "".join(f"<p><b>{_e(h)}</b><br>{body}</p>" for h, body in tor_sections(c))
    r.signers = [(f"{c.maker}ฯ", c.value("tor_by"), c.value("tor_by_pos"))]
    from . import casefile_extra as CX
    if CX.tor_committee(c):
        r.signers = []
        r.after = CX.committee_signers_html(c)
    r.division_id = c.did
    return r


def proc_price_report_memo(store, pid) -> Report:
    """4 — บันทึกรายงานผลการกำหนดราคากลาง (แนบแบบ บก.06)."""
    c = ProcCase(store, pid)
    mp = c.median()
    by, by_pos = c.value("price_by") or c.value("tor_by"), c.value("price_by_pos") or c.value("tor_by_pos")
    secs = [("1. เรื่องเดิม", [f"1.1 ตามบันทึกข้อความ {c.ref(1)} เรื่อง {_e(c.subject1())} และได้มอบหมายผู้กำหนด"
                              f"ราคากลาง โดยเบิกจ่ายจาก{c.budget()}",
                              f"1.2 ตามบันทึกข้อความ {c.ref(2)} เรื่อง รายงานผลการดำเนินการจัดทำ{_e(c.doc_name)} "
                              "ซึ่งได้รับความเห็นชอบและอนุมัติแล้ว"]),
            ("2. ข้อเท็จจริง", [f"บัดนี้ ข้าพเจ้าได้ดำเนินการกำหนดราคากลาง สำหรับการ{_e(c.verb)}{_e(c.title)} "
                               f"เป็นเงินทั้งสิ้น {money(mp)} บาท ({baht_text(mp)}) รายละเอียดปรากฏตามแบบ บก.06 "
                               "และเอกสารที่แนบท้ายบันทึกข้อความฉบับนี้"]),
            ("3. ข้อกฎหมาย/ข้อระเบียบ", [
                "3.1 พระราชบัญญัติสภาตำบลและองค์การบริหารส่วนตำบล พ.ศ. 2537 และที่แก้ไขเพิ่มเติมจนถึงปัจจุบัน "
                "มาตรา 59 (2) มาตรา 60 มาตรา 67 (9)",
                "3.2 พระราชบัญญัติการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560 มาตรา 4 (4) "
                "ราคาที่ได้มาจากการสืบราคาจากท้องตลาด",
                f"3.3 {_e(REF_V206)}"]),
            ("4. ข้อพิจารณา/ข้อเสนอแนะ", [f"ผู้กำหนดราคากลางได้ดำเนินการจัดทำราคากลาง สำหรับการ{_e(c.verb)}{_e(c.title)} "
                                         "เรียบร้อยแล้ว (ตามข้อกฎหมาย/ข้อระเบียบ ข้อ 3) จึงขอรายงานผลการดำเนินการจัดทำ"
                                         "ราคากลางมาเพื่อพิจารณาให้ความเห็นชอบและอนุมัติต่อไป"])]
    rest = c.report_route()
    no, d = c.doc(3)
    r = memo(store, c.did, no, d, f"รายงานผลการกำหนดราคากลาง จัด{c.verb}{c.title}", secs,
             ("ผู้กำหนดราคากลาง", by, by_pos), rest,
             order_text="เห็นชอบ/อนุมัติ/ลงนามแล้ว/มอบหมายให้เจ้าหน้าที่ดำเนินการต่อไป")
    from . import casefile_extra as CX
    if CX.tor_committee(c):
        CX.sign_as_committee(r, CX.tor_members(c))
    r.division_id = c.did
    return r


def proc_bk06(store, pid) -> Report:
    """5 — ตารางแสดงวงเงินงบประมาณที่ได้รับจัดสรรและรายละเอียดค่าใช้จ่าย (แบบ บก.06 ตาม ว 206)."""
    c = ProcCase(store, pid)
    mp = c.median()
    bud = store.balance(c.p["budget_item_id"])["budget"] if c.p["budget_item_id"] else 0.0
    d = c.value("price_date") or c.value("doc3_date") or None
    vendors, tot = c.survey_totals()
    src = c.value("price_sources")
    if not src:
        src = "\n".join(f"5.{i} {v}" for i, (v, t) in enumerate(zip(vendors, tot), 1) if v) or f"5.1 {DOTS}"
    by, by_pos = c.value("price_by") or c.value("tor_by"), c.value("price_by_pos") or c.value("tor_by_pos")
    r = Report(store, "ตารางแสดงวงเงินงบประมาณที่ได้รับจัดสรรและรายละเอียดค่าใช้จ่าย",
               "การจัดซื้อจัดจ้างที่มิใช่งานก่อสร้าง")
    r.head_html = (f"<p align=right><b>แบบ บก.06</b></p><p align=center style='font-size:18pt'><b>{_e(r.title)}</b>"
                   f"<br>{_e(r.subtitle)}</p>")
    lines = [f"1. ชื่อโครงการ {_e(c.verb)}{_e(c.title)}",
             f"2. หน่วยงานเจ้าของโครงการ {_e(c.top_name)} {_e(c.org)}",
             f"3. วงเงินงบประมาณที่ได้รับจัดสรร {money(bud) if bud else DOTS} บาท" + (f" ({baht_text(bud)})" if bud else ""),
             f"4. วันที่กำหนดราคากลาง (ราคาอ้างอิง) ณ วันที่ {_thai_long(d) if d else DOTS}",
             f"&nbsp;&nbsp;&nbsp;&nbsp;เป็นเงิน {money(mp)} บาท ({baht_text(mp)})",
             f"&nbsp;&nbsp;&nbsp;&nbsp;ราคา/หน่วย (ถ้ามี) {_e(c.value('price_unit') or '-')} บาท"
             + (f" (รายละเอียด {len(c.lines)} รายการ ตามแบบ บก.06.1 แนบท้าย)" if len(c.lines) >= 2 else "")] + (
             [f"&nbsp;&nbsp;&nbsp;&nbsp;({_e(c.value('price_note'))})"] if c.value("price_note") else []) + [
             "5. แหล่งที่มาของราคากลาง (ราคาอ้างอิง)"] + [
             f"&nbsp;&nbsp;&nbsp;&nbsp;{_e(x)}" for x in src.splitlines() if x.strip()] + [
             "6. รายชื่อผู้รับผิดชอบกำหนดราคากลาง",
             f"&nbsp;&nbsp;&nbsp;&nbsp;6.1 {_e(by or DOTS)} ตำแหน่ง {_e(by_pos or DOTS)}"]
    r.before = "".join(f"<p style='margin:2px 0'>{x}</p>" for x in lines)
    r.signers = [("ผู้กำหนดราคากลาง", by, by_pos)]
    r.division_id = c.did
    return r


def survey_report(store, c) -> Report:
    """6 — บันทึกสืบราคา (พ.ร.บ.ฯ มาตรา 4 (4)) กรณีไม่มีใบเสนอราคาจากร้าน — ใช้ได้ทั้งสองระบบ."""
    vendors, rows = c.survey()
    d = c.value("survey_date") or None
    r = Report(store, "บันทึกสืบราคา", "")
    r.head_html = ("<p align=center style='font-size:18pt'><b>บันทึกสืบราคาตาม</b><br>พระราชบัญญัติการจัดซื้อจัดจ้าง"
                   "และการบริหารพัสดุภาครัฐ พ.ศ. 2560<br>มาตรา 4 (4) ราคาที่ได้มาจากการสืบราคาจากท้องตลาด</p>"
                   f"<p align=right>วันที่ {_thai_long(d) if d else DOTS}</p>"
                   f"<p>เรื่อง {_e(c.verb)}{_e(c.title)}</p>")
    vh = "".join(f"<th colspan=2>{_e(v or 'บริษัท/ห้าง/ร้าน')}</th>" for v in vendors)
    sub = "".join("<th>หน่วยละ</th><th>รวม</th>" for _ in vendors)
    body, tot = [], [0.0] * len(vendors)
    for i, row in enumerate(rows, 1):
        row = list(row) + [""] * 7
        q = float(row[1] or 0)
        cells = ""
        for k in range(len(vendors)):
            u = float(row[3 + k] or 0)
            tot[k] += u * q
            cells += f"<td align=right>{money(u) if u else ''}</td><td align=right>{money(u * q) if u else ''}</td>"
        body.append(f"<tr><td align=center>{i}</td><td>{_e(row[0])}</td><td align=center>{q:g} {_e(row[2])}</td>"
                    f"{cells}<td>{_e(row[6])}</td></tr>")
    totc = "".join(f"<td></td><td align=right><b>{money(t)}</b></td>" for t in tot)
    r.before = ("<table border=1 cellspacing=0 cellpadding=3 width='100%' style='border-collapse:collapse; font-size:13pt'>"
                f"<tr style='background:#E8EEF5'><th rowspan=2>ลำดับที่</th><th rowspan=2>รายการ</th>"
                f"<th rowspan=2>จำนวน/หน่วย</th>{vh}<th rowspan=2>หมายเหตุ</th></tr>"
                f"<tr style='background:#E8EEF5'>{sub}</tr>{''.join(body)}"
                f"<tr><td></td><td align=right><b>รวมเป็นเงิน</b></td><td></td>{totc}<td></td></tr></table>")
    low = min((t for t in tot if t > 0), default=0.0)
    method = c.value("survey_method")
    r.before += (f"<p>เป็นเงินตัวอักษร ({baht_text(low)})</p>" if low else "") + (
        f"<p><b>หมายเหตุ</b> " + (
            f"สืบราคาด้วยโทรศัพท์ สอบถาม เบอร์โทร {_e(c.value('survey_phone') or DOTS)}"
            + (f" ({_e(' / '.join(v for v in vendors if v))})" if any(vendors) else "")
            if "โทรศัพท์" in method else
            f"สืบราคาที่บริษัท/ห้าง/ร้าน {_e(' / '.join(v for v in vendors if v) or DOTS)}"
            if "ร้าน" in method else
            _e(method) + (f" {_e(' / '.join(v for v in vendors if v))}" if any(vendors) else ""))
        + "<br>เป็นราคารวมภาษีมูลค่าเพิ่มและภาษีอื่น ค่าขนส่ง ค่าจดทะเบียน และค่าใช้จ่ายอื่น ๆ ทั้งปวงแล้ว</p>")
    r.signers = [("ผู้สืบราคา", c.value("survey_by"), c.value("survey_by_pos"))]
    r.division_id = c.did
    return r


# ================================================================== กรณีจ้างเหมาบริการบุคคลธรรมดา
class HireCase(ProcCase):
    """สัญญาจ้างเหมาบุคคล: ข้อมูลสืบราคา/ราคากลาง/e-GP เก็บที่ kind «contract», TOR เก็บที่งาน (kind «job»)."""

    kind = "contract"

    def __init__(self, store, cid):  # noqa: D401 — ไม่เรียก ProcCase.__init__
        self.s, self.id = store, cid
        self.c = store.contract(cid)
        self.j = store.job(self.c["job_id"]) if self.c["job_id"] else None
        self.p = store.procurement(self.c["proc_id"]) if self.c["proc_id"] else None
        self.info = store.case_info("contract", cid)
        self.did = self.c["division_id"]
        self.verb = "จ้าง"
        self.title = f"เหมาบริการบุคคลธรรมดา {self.j['title'] if self.j else 'งานบริการ'}"
        self.org = store.setting("org_name") or ""
        top = store.top_division(self.did) if self.did else None
        self.top_name = top["name"] if top else ""
        self.lines = []
        self.amount = store.contract_total(self.c["start"], self.c["end"], self.c["monthly"])

    def defaults(self) -> dict:
        st = self.s.settings()
        return {"doc1_no": self.c["doc1_no"] or "", "doc1_date": self.c["doc1_date"] or "",
                "doc2_no": self.c["doc2_no"] or "", "doc2_date": self.c["doc2_date"] or "",
                "doc3_no": self.c["doc3_no"] or "", "doc3_date": self.c["doc3_date"] or "",
                "egp_exempt": "2.2.4", "egp_no": (self.p["egp_no"] if self.p else "") or "",
                "price_sources": "", "survey_date": "", "survey_method": SURVEY_METHODS[0], "survey_phone": "",
                "survey_by": st.get("officer") or "", "survey_by_pos": st.get("officer_pos") or "",
                "survey_vendors": "", "tor_by_src": "ใน", "inspector_src": "ใน", "outsider_reason": "",
                "survey_rows": json.dumps([[f"จ้างเหมาบริการ {self.j['title'] if self.j else ''} (ต่อเดือน)", 1,
                                            "เดือน", self.c["monthly"] or 0, 0, 0, ""]], ensure_ascii=False)}

    def median(self):
        return self.amount


# ================================================================== ชุดเอกสารตามขั้นตอน
def steps(store, kind, ref_id) -> list[dict]:
    """สารบัญ: [{key, label, ref(ที่/ลงวันที่), build()}] เรียงตามขั้นตอนการทำงานจริง."""
    from . import hire_reports as HR
    from . import reports as R
    out = []

    def add(key, label, ref, build):
        out.append(dict(key=key, label=label, ref=ref, build=build))

    def ref_of(no, d):
        pre = store.setting("doc_prefix") or ""
        if not (no or d):
            return ""
        return (f"{pre}{'/' if pre and no else ''}{no or ''}".strip() + (f" ลว. {TD.thai(d)}" if d else "")).strip()

    if kind == "proc":
        from . import casefile_extra as CX
        c = ProcCase(store, ref_id)
        p = c.p
        if CX.is_repair(c):                       # งานซ่อม: ตรวจเช็ค/ประเมินราคาก่อนขออนุมัติ (ชุดตัวอย่างที่ 1)
            add("r1", "บันทึกขออนุญาตนำพัสดุเข้าตรวจเช็คและประเมินราคาค่าซ่อม", ref_of(c.value("pre1_no"),
                c.value("pre1_date") or None), lambda: CX.repair_check_memo(store, ref_id))
            add("r2", "หนังสือถึงศูนย์บริการ/อู่ ขอนำพัสดุเข้าตรวจสภาพและประเมินราคา",
                ref_of(c.value("pre2_no"), c.value("pre2_date") or None), lambda: CX.repair_letter(store, ref_id))
            add("r3", "ใบแจ้งรายการซ่อมและประเมินราคา (จากศูนย์บริการ/อู่)", ref_of("", c.value("est_date") or None),
                lambda: CX.repair_estimate(store, ref_id))
            add("r4", "บันทึกขออนุมัติในหลักการ + ตารางเปรียบเทียบศูนย์บริการ/อู่ (ความคุ้มค่า ความรวดเร็ว การรับประกัน)",
                ref_of(c.value("pr_no"), c.value("pr_date") or None), lambda: CX.repair_principle_memo(store, ref_id))
        add("s1", f"บันทึก{c.subject1()[:len(c.subject1()) - len(c.title)]} (มอบหมาย{'ผู้จัดทำ Spec' if c.spec else 'ผู้จัดทำ TOR'}/ราคากลาง และผู้ตรวจรับ)", ref_of(*c.doc(1)),
            lambda: proc_approval_memo(store, ref_id))
        if CX.tor_committee(c):                  # คณะกรรมการ (ชุดตัวอย่างที่ 2–4)
            add("c1", f"คำสั่งแต่งตั้ง{CX.committee_name(c)}", ref_of(c.value("tor_order_no"),
                c.value("tor_order_date") or None), lambda: CX.tor_order(store, ref_id))
            add("c2", "บันทึกขอเชิญประชุมคณะกรรมการ (ลงนามรับทราบ)", ref_of(c.value("tor_meet_no"),
                c.value("tor_meet_date") or None), lambda: CX.tor_meeting_invite(store, ref_id))
            add("c3", "รายงานการประชุมคณะกรรมการ", ref_of("", c.value("tor_meet_on") or None),
                lambda: CX.tor_minutes(store, ref_id))
        add("s2", "บันทึกรายงานผลการจัดทำรายละเอียดคุณลักษณะเฉพาะ (Spec)" if c.spec
            else "บันทึกรายงานผลการจัดทำร่างขอบเขตของงาน (TOR)", ref_of(*c.doc(2)),
            lambda: proc_tor_report_memo(store, ref_id))
        add("s3", "รายละเอียดคุณลักษณะเฉพาะของพัสดุ (Spec) 10 หัวข้อ" if c.spec
            else "ร่างรายละเอียดขอบเขตของงาน (TOR) 10 หัวข้อ (ว 159)", "", lambda: proc_tor(store, ref_id))
        many = len(c.lines) >= 2                  # รายการพัสดุหลายรายการ → เอกสารแนบท้าย (ชุดตัวอย่างที่ 3–4)
        if many:
            add("a3", f"เอกสารแนบท้าย — รายการพัสดุและคุณลักษณะ ({len(c.lines)} รายการ)", "",
                lambda: CX.items_attachment(store, ref_id))
        add("s4", "บันทึกรายงานผลการกำหนดราคากลาง", ref_of(*c.doc(3)), lambda: proc_price_report_memo(store, ref_id))
        add("s5", "ตารางแสดงวงเงินงบประมาณ แบบ บก.06 (ว 206)", ref_of("", c.value("price_date") or None),
            lambda: proc_bk06(store, ref_id))
        if many:
            add("a5", f"แบบ บก.06.1 รายละเอียดการคำนวณราคากลางรายรายการ ({len(c.lines)} รายการ)",
                ref_of("", c.value("price_date") or None), lambda: CX.bk06_1(store, ref_id))
        add("s6", "บันทึกสืบราคา (มาตรา 4 (4))", ref_of("", c.value("survey_date") or None),
            lambda: survey_report(store, ProcCase(store, ref_id)))
        add("s7", f"รายงานขอ{c.verb} (ระเบียบฯ ข้อ 22)", ref_of(p["number"], p["date_request"]),
            lambda: R.proc_request(store, ref_id))
        add("n1", "บันทึกหลักฐานการต่อรองราคา", ref_of("", c.value("nego_date") or None),
            lambda: CX.negotiation(store, ref_id))
        if p["order_no"] or p["order_date"]:
            add("s8", "ใบสั่ง/สัญญา", ref_of(p["order_no"], p["order_date"]), lambda: R.purchase_order(store, ref_id))
        if CX.insp_committee(c):                 # คณะกรรมการตรวจรับ (ข้อ 175)
            add("i1", "คำสั่งแต่งตั้งคณะกรรมการตรวจรับพัสดุ", ref_of(c.value("insp_order_no"),
                c.value("insp_order_date") or None), lambda: CX.insp_order(store, ref_id))
            add("i2", "หนังสือเชิญประชุมคณะกรรมการตรวจรับพัสดุ", ref_of(c.value("insp_meet_no"),
                c.value("insp_meet_date") or None), lambda: CX.insp_meeting_invite(store, ref_id))
            add("i3", "บันทึกรายงานการประชุมคณะกรรมการตรวจรับพัสดุ (ข้อ 175)", ref_of("", c.value("insp_meet_on") or None),
                lambda: CX.insp_minutes(store, ref_id))
        if p["inspect_date"]:
            add("s9", "ใบตรวจรับพัสดุ", ref_of("", p["inspect_date"]), lambda: R.inspection_doc(store, ref_id))
            add("i4", "บันทึกรายงานผลการตรวจรับพัสดุ", ref_of(c.value("insp_report_no"),
                c.value("insp_report_date") or p["inspect_date"]), lambda: CX.insp_report_memo(store, ref_id))
    else:
        c = HireCase(store, ref_id)
        k = c.c
        jid = k["job_id"]
        posid = c.j["position_id"] if c.j and "position_id" in c.j.keys() else None
        if posid:                       # ตัวตั้งต้น: ปริมาณงานตามมาตรฐานกำหนดตำแหน่ง (เจ้าของ 25 ธ.ค. 2569)
            add("s0", "ตัวตั้งต้น: ปริมาณงานตามมาตรฐานกำหนดตำแหน่ง (โครงสร้างงานบุคคล — บัญชีคำนวณอัตรากำลัง)", "",
                lambda: HR.position_workload_sheet(store, posid))
        add("s1", "บันทึกขออนุมัติจ้าง (มอบหมายผู้จัดทำ TOR/ราคากลาง และผู้ตรวจรับ)", ref_of(k["doc1_no"], k["doc1_date"]),
            lambda: HR.hire_approval_memo(store, ref_id))
        if jid:
            add("s1a", "แนบ: บัญชีแสดงการคำนวณปริมาณงาน", "", lambda: HR.workload_sheet(store, jid))
        add("s2", "บันทึกรายงานผลการจัดทำร่างขอบเขตของงาน (TOR)", ref_of(k["doc2_no"], k["doc2_date"]),
            lambda: HR.tor_report_memo(store, ref_id))
        if jid:
            add("s3", "ร่างรายละเอียดขอบเขตของงาน (TOR) 10 หัวข้อ (ว 159)", "",
                lambda: HR.tor(store, jid, contract=store.contract(ref_id)))
        add("s4", "บันทึกรายงานผลการกำหนดราคากลาง", ref_of(k["doc3_no"], k["doc3_date"]),
            lambda: HR.price_report_memo(store, ref_id))
        if jid:
            add("s5", "ตารางแสดงวงเงินงบประมาณ แบบ บก.06 (ว 206)", "",
                lambda: HR.bk06(store, jid, store.contract(ref_id)))
        add("s6", "บันทึกสืบราคา (มาตรา 4 (4))", ref_of("", c.value("survey_date") or None),
            lambda: survey_report(store, HireCase(store, ref_id)))
        if k["proc_id"]:
            add("s7", "รายงานขอจ้าง (ระเบียบฯ ข้อ 22)", "", lambda: HR.hire_request(store, ref_id))
        add("s8", "สัญญาจ้างงานบริการ", ref_of(k["contract_no"], k["sign_date"]), lambda: HR.contract_doc(store, ref_id))
    for i, x in enumerate(out, 1):
        x["n"] = i
    return out


MEMO_FIELDS = ("dept", "no", "date", "subject", "to", "sections", "closing", "sender", "route")


def memo_override(store, kind, ref_id, key) -> dict:
    """ส่วนของบันทึกข้อความที่ผู้ใช้แก้ไข/เพิ่มเติมไว้ (เก็บเฉพาะส่วนที่ต่างจากที่โปรแกรมสร้าง)."""
    raw = store.case_info(kind, ref_id).get(f"{key}.memo") or ""
    try:
        d = json.loads(raw) if raw else {}
    except ValueError:
        d = {}
    return {k: v for k, v in d.items() if k in MEMO_FIELDS}


def save_memo_override(store, kind, ref_id, key, parts: dict, defaults: dict):
    diff = {k: parts[k] for k in MEMO_FIELDS if k in parts and _norm(parts[k]) != _norm(defaults.get(k))}
    store.set_case_info(kind, ref_id, {f"{key}.memo": json.dumps(diff, ensure_ascii=False) if diff else ""})


def _norm(v):
    return json.loads(json.dumps(v, ensure_ascii=False)) if v is not None else None


def build_step(store, kind, ref_id, st):
    """เอกสารของขั้นนี้ พร้อมส่วนที่ผู้ใช้แก้ไขในหน้าต่าง «แก้ไขข้อความบันทึก»."""
    rep = st["build"]()
    rep.no_footer = True                     # เอกสารในแฟ้ม = เอกสารราชการ ไม่มีบรรทัดโปรแกรมท้ายเอกสาร
    parts = getattr(rep, "memo_parts", None)
    ov = memo_override(store, kind, ref_id, st["key"]) if parts else {}
    if ov:
        from .hire_reports import render_memo
        merged = dict(parts)
        merged.update(ov)
        new = render_memo(store, merged)
        new.division_id = getattr(rep, "division_id", None)
        new.landscape = rep.landscape
        new.no_footer = True
        new.default_parts = parts
        return new
    if parts:
        rep.default_parts = parts
    return rep


def step_html(store, kind, ref_id, st) -> tuple[str, bool, bool]:
    """(html, landscape, edited) — ฉบับที่ผู้ใช้แก้ไขไว้ ถ้ามี."""
    ed = store.case_edit(kind, ref_id, st["key"])
    rep = build_step(store, kind, ref_id, st)
    return (ed if ed is not None else rep.html()), rep.landscape, ed is not None


def case_title(store, kind, ref_id) -> tuple[str, str]:
    if kind == "proc":
        p = store.procurement(ref_id)
        return f"แฟ้มเอกสารการ{p['kind']}", f"{p['kind']}{_strip_verb(p['title'], p['kind'])} (เลขที่ {p['number']})"
    c = HireCase(store, ref_id)
    return "แฟ้มเอกสารการจ้างเหมาบริการบุคคลธรรมดา", c.title[len("เหมาบริการบุคคลธรรมดา "):] + (
        f" ({TD.thai(c.c['start'], False)} ถึง {TD.thai(c.c['end'], False)})")


def cover_html(store, kind, ref_id) -> str:
    head, sub = case_title(store, kind, ref_id)
    org = store.setting("org_name") or ""
    return ("<html><body style=\"font-family:'TH SarabunPSK','TH Sarabun New',Tahoma; font-size:16pt\">"
            "<p><br><br><br><br><br></p>"
            f"<p align=center style='font-size:30pt'><b>{_e(head)}</b></p>"
            f"<p align=center style='font-size:20pt'>{_e(sub)}</p><p><br><br><br><br></p>"
            f"<p align=center style='font-size:20pt'><b>{_e(org)}</b></p>"
            f"<p align=center>{_e(store.setting('org_address') or '')}</p></body></html>")


def toc_html(store, kind, ref_id, entries) -> str:
    """entries: [(n, label, ref, page)]."""
    rows = "".join(f"<tr><td align=center>{n}</td><td>{_e(lab)}</td><td>{_e(ref)}</td>"
                   f"<td align=center>{pg}</td></tr>" for n, lab, ref, pg in entries)
    head, sub = case_title(store, kind, ref_id)
    return ("<html><body style=\"font-family:'TH SarabunPSK','TH Sarabun New',Tahoma; font-size:15pt\">"
            "<p align=center style='font-size:24pt'><b>สารบัญ</b></p>"
            f"<p align=center>{_e(head)}<br>{_e(sub)}</p>"
            "<table border=1 cellspacing=0 cellpadding=5 width='100%' style='border-collapse:collapse'>"
            "<tr style='background:#E8EEF5'><th width='9%'>ลำดับ</th><th>เอกสาร</th><th width='28%'>ที่ / ลงวันที่</th>"
            f"<th width='9%'>หน้า</th></tr>{rows}</table></body></html>")
