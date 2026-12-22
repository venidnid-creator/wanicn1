# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2569 (2026) นายเวนิช ธัมมะวงษ์ วิศวกรสำรวจ — ReadWanicn2027
"""หนังสือรับรองผลงานก่อสร้าง -- the form the Comptroller General's Department set for every state
agency (คณะกรรมการราคากลางและขึ้นทะเบียนผู้ประกอบการ, หนังสือ กค (กรท) ๐๔๓๓.๓/ว ๑๗๓ ลงวันที่
๒๗ เมษายน ๒๕๖๓, สิ่งที่ส่งมาด้วย ๑ and the filled examples of สิ่งที่ส่งมาด้วย ๒: one juristic person, a
joint venture), with the construction branches of บัญชีเอกสารแนบท้าย ๑ (สิ่งที่ส่งมาด้วย ๓).

Owner, 22 Dec: «เพิ่มเมนู ออกหนังสือรับรองผลงานก่อสร้าง ทำแบบฟอร์มให้ผู้ใช้ได้กรอกครับ» -- «อ้างอิงแหล่ง
ข้อมูลมาจากที่นี้ ปรับเพิ่มเติมได้»: the fields come from the ว651 project (ชื่อโครงการ หน่วยงาน ผู้รับจ้าง
สัญญา ราคา) and every one of them can be changed before the letter is made.
"""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import procure as P
from . import saraban as S

#: สาขางานก่อสร้างที่ต้องขึ้นทะเบียน (บัญชีเอกสารแนบท้าย ๑) -- the types a work line can take; the box
#: stays editable for any other type (e.g. งานก่อสร้างอาคาร, which is not a registered branch)
BRANCHES = (
    "งานก่อสร้างทาง",
    "งานก่อสร้างสะพาน ประเภท ๑",
    "งานก่อสร้างสะพาน ประเภท ๒",
    "งานก่อสร้างสะพาน ประเภท ๓",
    "งานก่อสร้างสะพาน ประเภท ๔",
    "งานก่อสร้างชลประทาน",
    "งานก่อสร้างเขื่อนป้องกันตลิ่งและชายฝั่ง",
    "งานก่อสร้างสิ่งปลูกสร้างในทะเล",
    "งานก่อสร้างขุดลอกและบำรุงรักษาร่องน้ำชายฝั่งทะเล",
    "งานก่อสร้างขุดลอกและบำรุงรักษาร่องน้ำภายในประเทศ",
    "งานก่อสร้างอาคาร",
)
#: ว651 work type → the branch its certificate line starts with
FROM_WORK_TYPE = {"building": "งานก่อสร้างอาคาร", "building_south": "งานก่อสร้างอาคาร",
                  "road": "งานก่อสร้างทาง", "irrigation": "งานก่อสร้างชลประทาน"}
NOTE = "เอกสารแนบ ได้แก่ ใบแจ้งปริมาณงานและราคาของการส่งมอบงานทั้งสัญญา"
DOTS = "................................"
#: a break opportunity between the words of the fixed wording (Thai has no spaces between words): the
#: line ends between whole words -- never «ส่ง|มอบ» -- on every computer, with or without a Thai dictionary
ZWSP = "\u200b"
INDENT_PX = 94                  # 2.5 cm: the first line of the body, as the regulation sets it
FILTER = "หนังสือรับรองผลงาน (*.rwcert.json);;ทุกไฟล์ (*)"


@dataclass
class Work:
    kind: str = ""                  # ประเภทผลงานก่อสร้าง
    amount: float = 0.0             # วงเงินที่รับรองผลงาน (บาท)
    member: str = ""                # เป็นผลงานของ (กิจการร่วมค้า)


@dataclass
class Cert:
    no: str = ""                    # ที่ (เลขที่หนังสือ)
    issuer: str = ""                # ชื่อหน่วยงานผู้ออกหนังสือรับรอง
    address: str = ""               # ที่อยู่
    company: str = ""               # ชื่อนิติบุคคลที่ขอหนังสือรับรอง
    tax_id: str = ""                # เลขที่เสียภาษี (๑๓ หลัก)
    joint: bool = False             # กิจการร่วมค้า
    project: str = ""               # ชื่อโครงการ
    project_no: str = ""            # เลขที่โครงการ (e-GP)
    control_no: str = ""            # เลขที่คุมสัญญา (e-GP)
    contract_no: str = ""
    contract_date: str = ""         # YYYY-MM-DD or free text
    end_date: str = ""              # สิ้นสุดสัญญา (รวมวันที่ขยาย)
    value: float = 0.0              # มูลค่าตามสัญญา
    delivered: str = ""             # ส่งมอบงานงวดสุดท้าย เมื่อวันที่
    issue_date: str = ""            # ให้ไว้ ณ วันที่
    signer: str = ""                # หัวหน้าหน่วยงานของรัฐหรือผู้ได้รับมอบหมาย
    position: str = ""
    note: str = NOTE
    works: list = field(default_factory=list)
    #: เอกสารแนบ: ใบแจ้งปริมาณงานและราคาของการส่งมอบงานทั้งสัญญา -- rows [ลำดับ, รายการ, จำนวน, หน่วย,
    #: ราคาต่อหน่วย, จำนวนเงิน, หัวข้อ?] at the contract prices (ราคาที่ปรับลดตาม ว651)
    attach: list = field(default_factory=list)
    attach_on: bool = True

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Cert":
        names = set(cls.__dataclass_fields__)
        c = cls(**{k: v for k, v in (d or {}).items() if k in names and k != "works"})
        c.works = [Work(**{k: v for k, v in w.items() if k in Work.__dataclass_fields__})
                   for w in (d or {}).get("works", []) if isinstance(w, dict)]
        return c

    def save(self, path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path) -> "Cert":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    @property
    def certified(self) -> float:
        return sum(w.amount for w in self.works)


def from_project(p: "P.Project", base: Cert | None = None) -> Cert:
    """The ว651 project's data on a certificate (the fields the project does not have are kept from
    ``base`` -- the agency's own ที่อยู่, ผู้ลงนาม, ตำแหน่ง the user typed last time)."""
    c = Cert.from_dict(base.to_dict()) if base else Cert()
    value = p.offer or p.mid_price or p.budget or 0.0
    c.project = p.title or c.project
    c.issuer = p.agency or c.issuer
    c.company = p.contractor or c.company
    c.project_no = p.project_no or c.project_no
    c.contract_no = p.contract_no or c.contract_no
    c.contract_date = p.contract_date or c.contract_date
    c.value = value or c.value
    end = end_of_contract(p)
    if end:
        c.end_date = end
    c.attach = bill_rows(p)
    kind = FROM_WORK_TYPE.get(p.work_type, "งานก่อสร้างอาคาร")
    if value:
        c.works = [Work(kind, value)]
    elif not c.works:
        c.works = [Work(kind, 0.0)]
    return c


def bill_rows(p: "P.Project") -> list:
    """The lines of the bill at the contract prices: what the agency attaches to the certificate
    (owner's sample: «เอกสารแนบ ได้แก่ ใบแจ้งปริมาณงานและราคาของการส่งมอบงานทั้งสัญญา»)."""
    if not p.items:
        return []
    priced = p.offer > 0 and p.mid_price > 0
    rows = P.compute_651(p).rows if priced else None
    out = []
    for i, it in enumerate(p.items if rows is None else [r.item for r in rows]):
        no = it.code or it.no
        if it.header:
            out.append([no, it.label, 0.0, "", 0.0, 0.0, True])
            continue
        if rows is not None:
            amount, unit_price = rows[i].reduced, rows[i].unit_price
        else:                                  # no prices entered yet: the bill's own cost
            amount = it.cost
            unit_price = P.r2(it.cost / it.qty) if it.qty else 0.0
        out.append([no, it.label, it.qty, it.unit, unit_price, amount, False])
    return out


def end_of_contract(p: "P.Project") -> str:
    """สิ้นสุดสัญญา: the start date plus the contract days (ว124), or '' when either is unknown."""
    start = P.iso_date(p.start) or P.iso_date(p.contract_date)
    days = p.days or (p.months * 30 if p.months else 0)
    if not start or not days:
        return ""
    return (start + dt.timedelta(days=days - 1)).isoformat()


# -- the letter as HTML (for the document editor, PDF, Word and the printer) ----------------------

def _v(text, thai: bool) -> str:
    """A filled value in bold, or dots for a blank to fill by hand."""
    text = P.thai_date(text) if P.iso_date(text) else str(text or "").strip()
    if not text:
        return DOTS
    return f"<b>{S._e(S.thai_digits(text) if thai else text)}</b>"


def _w(text: str) -> str:
    """Fixed wording with «|» between its words → a zero-width break opportunity there."""
    return ZWSP + text.replace("|", ZWSP) + ZWSP


def _money(x: float, thai: bool) -> str:
    return _v(P.money(x), thai) if x else DOTS


def _lines(c: Cert, thai: bool, pt: float = S.SIZE_PT) -> list:
    works = [w for w in c.works if w.kind.strip() or w.amount]
    if not works:
        works = [Work()]
    out = []
    for i, w in enumerate(works):
        whose = f" เป็นผลงานของ {_v(w.member, thai)}" if c.joint else ""
        line = f"{_v(w.kind, thai)}{whose} วงเงินที่รับรองผลงาน {_money(w.amount, thai)} บาท"
        if c.joint or len(works) > 1:
            line = "- " + line
        head = "โดยมีประเภทผลงานก่อสร้าง" if i == 0 else ""
        if i == 0:
            out.append(S._p(f"{head} {line}", "left", size=pt))
        else:
            out.append(S._p(line, "left", left_cm=4.6, size=pt))
    return out


def _head(no: str, issuer: str, address: str, pt: float = S.SIZE_PT) -> str:
    """ที่ … on the left, the issuing agency and its address on the right, on the same top line."""
    return ('<table width="100%" cellspacing="0" cellpadding="0" style="border:none">'
            f'<tr><td width="40%" valign="top">{S._p("ที่ " + no, size=pt)}</td>'
            f'<td width="60%" valign="top">{S._p(issuer, size=pt)}{S._p("ที่อยู่ " + address, size=pt)}</td></tr></table>')


def render(c: Cert, garuda_uri: str = "garuda", thai: bool = True, family: str = S.FONT) -> str:
    # the bundled Laksaman is drawn about a sixth larger than TH SarabunPSK at the same size: 14 pt of it
    # takes the room of the regulation's 16 pt, so the letter stays on one A4 page
    pt = S.SIZE_PT if "sarabun" in family.lower() else 14
    v = lambda x: _v(x, thai)                                                          # noqa: E731
    parts = [S._p(S._garuda("big", garuda_uri), "center", size=pt),
             S._p("หนังสือรับรองผลงานก่อสร้าง", "center", bold=True, size=pt + 2, top=4)]
    parts.append(_head(v(c.no), v(c.issuer), v(c.address), pt))
    baht = f" ({S._e(P.baht_text(c.value))})" if c.value else " (" + DOTS + ")"
    w = _w
    body = (f"{w('หนังสือ|ฉบับ|นี้|ให้|ไว้|เพื่อ|รับรอง|ว่า')} {v(c.company)} {w('เลขที่|เสียภาษี')} {v(c.tax_id)} "
            f"{w('ได้|รับจ้าง|ก่อสร้าง')} {v(c.project)} {w('เลขที่|โครงการ')} {v(c.project_no)} "
            f"{w('เลขที่|คุม|สัญญา')} {v(c.control_no)} {w('ตาม|สัญญา|เลขที่')} {v(c.contract_no)} "
            f"วันที่ {v(c.contract_date)} {w('สิ้นสุด|สัญญา|วันที่')} {v(c.end_date)} "
            f"{w('มูลค่า|ตาม|สัญญา')} {_money(c.value, thai)} บาท{baht} "
            f"{w('ส่งมอบ|งาน|งวด|สุดท้าย')} {w('เมื่อ|วันที่')} {v(c.delivered)} "
            f"{w('และ|มี|การ|ตรวจรับ|งาน|งวด|สุดท้าย|แล้ว')} "
            f"ซึ่ง {v(c.company)} {w('ได้|ทำงาน|แล้ว|เสร็จ|เป็นไป|ตาม|แบบรูป|รายการ|งาน|ก่อสร้าง|และ|สัญญา|จ้าง|ทุก|ประการ')} "
            f"{w('จึง|ออก|หนังสือ|รับรอง|ให้|ไว้|เป็น|หลักฐาน')}")
    parts.append(f'<p style="margin:10px 0 0 0; text-align:justify; font-size:{pt}pt;'
                 f' text-indent:{INDENT_PX}px;">{body}</p>')
    parts.extend(_lines(c, thai, pt))
    parts.append(S._p("รายละเอียดประเภทผลงานก่อสร้างตามเอกสารแนบ", "left", size=pt))
    parts.append(S._p("ให้ไว้ ณ วันที่ " + v(c.issue_date), "center", top=12, left_cm=5, size=pt))
    signer = f"({S._e(S.thai_digits(c.signer) if thai else c.signer)})" if c.signer.strip() else "(" + DOTS + ")"
    parts.append(S._p(signer, "center", top=44, left_cm=5, size=pt))      # the space to sign above the name
    parts.append(S._p("ตำแหน่ง " + v(c.position), "center", left_cm=5, size=pt))
    if c.note.strip():
        parts.append(S._p(f"<b>หมายเหตุ</b> : {S._e(S.thai_digits(c.note) if thai else c.note)}", "left", top=16,
                          size=pt - 2))
    if c.attach_on and c.attach:
        parts.append(attachment(c, thai, pt))
    return f'<html><body style="font-family:\'{family}\'; font-size:{pt}pt">{"".join(parts)}</body></html>'


def attachment(c: Cert, thai: bool = True, pt: float = S.SIZE_PT) -> str:
    """เอกสารแนบ on a page of its own: the bill of quantities and prices of the whole contract."""
    d = (lambda t: S.thai_digits(t)) if thai else (lambda t: t)                    # noqa: E731
    small = max(10, pt - 3)
    head = (f'<p style="margin:0; text-align:center; font-size:{pt}pt; page-break-before:always;">'
            f'<b>เอกสารแนบหนังสือรับรองผลงานก่อสร้าง</b></p>'
            + S._p("ใบแจ้งปริมาณงานและราคาของการส่งมอบงานทั้งสัญญา", "center", size=pt)
            + S._p(f"โครงการ {_v(c.project, thai)} · สัญญาเลขที่ {_v(c.contract_no, thai)}", "center", size=small)
            + S._p(f"ผู้รับจ้าง {_v(c.company, thai)}", "center", size=small))
    th = "".join(f'<th width="{w}%" style="border:1px solid #000; padding:2px 4px;">{h}</th>'
                 for h, w in (("ลำดับ", 7), ("รายการ", 40), ("จำนวน", 9), ("หน่วย", 8),
                              ("ราคาต่อหน่วย", 17), ("จำนวนเงิน (บาท)", 19)))
    rows = []
    total = 0.0
    for no, name, qty, unit, price, amount, header in c.attach:
        cell = 'style="border:1px solid #000; padding:1px 4px;"'
        num = 'style="border:1px solid #000; padding:1px 4px;" align="right"'
        if header:
            rows.append(f'<tr><td {cell}>{d(S._e(str(no)))}</td><td {cell} colspan="5"><b>{S._e(name)}</b></td></tr>')
            continue
        total += amount
        q = f"{qty:,.2f}".rstrip("0").rstrip(".") if qty else ""
        rows.append(f'<tr><td {cell}>{d(S._e(str(no)))}</td><td {cell}>{S._e(name)}</td>'
                    f'<td {num}>{d(q)}</td><td {cell} align="center">{S._e(unit)}</td>'
                    f'<td {num}>{d(P.money(price, True))}</td><td {num}>{d(P.money(amount, True))}</td></tr>')
    total = P.r2(total)
    rows.append(f'<tr><td style="border:1px solid #000; padding:2px 4px;" colspan="5" align="right">'
                f'<b>รวมเป็นเงินทั้งสิ้น ({S._e(P.baht_text(total))})</b></td>'
                f'<td style="border:1px solid #000; padding:2px 4px;" align="right"><b>{d(P.money(total))}</b></td></tr>')
    table = (f'<table width="100%" cellspacing="0" cellpadding="0" style="border-collapse:collapse;'
             f' font-size:{small}pt; margin-top:6px;"><thead><tr>{th}</tr></thead>{"".join(rows)}</table>')
    return head + table


def check(c: Cert) -> list:
    """What is still missing or does not add up -- shown before the letter is made, never blocking."""
    out = []
    for key, label in (("company", "ชื่อนิติบุคคลที่ขอหนังสือรับรอง"), ("project", "ชื่อโครงการ"),
                       ("contract_no", "สัญญาเลขที่"), ("issuer", "ชื่อหน่วยงานผู้ออกหนังสือรับรอง"),
                       ("signer", "ชื่อผู้ลงนาม")):
        if not str(getattr(c, key)).strip():
            out.append(f"ยังไม่ได้กรอก {label}")
    digits = "".join(ch for ch in P.arabic(c.tax_id) if ch.isdigit())
    if c.tax_id.strip() and len(digits) != 13:
        out.append(f"เลขที่เสียภาษีควรมี 13 หลัก (กรอกไว้ {len(digits)} หลัก)")
    if c.value and c.certified and c.certified - c.value > 0.005:
        out.append(f"วงเงินที่รับรองผลงานรวม {P.money(c.certified)} บาท เกินมูลค่าตามสัญญา {P.money(c.value)} บาท")
    if c.attach_on and c.attach and c.value:
        bill = P.r2(sum(r[5] for r in c.attach if not r[6]))
        if abs(bill - c.value) > 1.0:
            out.append(f"เอกสารแนบรวม {P.money(bill)} บาท ไม่เท่ามูลค่าตามสัญญา {P.money(c.value)} บาท")
    if c.joint and any(not w.member.strip() for w in c.works if w.kind.strip()):
        out.append("กิจการร่วมค้า: ระบุ «เป็นผลงานของ» ทุกบรรทัด")
    return out
