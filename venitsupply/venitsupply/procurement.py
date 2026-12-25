# SPDX-License-Identifier: GPL-3.0-or-later
"""จัดซื้อ จัดจ้าง เช่า แลกเปลี่ยน — ผูกกับงบประมาณตามข้อบัญญัติ.

ขั้นตอน: ขออนุมัติ (รายงานขอซื้อ/ขอจ้าง) → อนุมัติแล้ว (จองเงิน)
→ ก่อหนี้ผูกพัน (ใบสั่งซื้อ/สั่งจ้าง/สัญญา) → ตรวจรับแล้ว → เบิกจ่ายแล้ว (หรือ ยกเลิก)

ทุกขั้นตรวจยอดคงเหลือของรายการงบประมาณก่อน: มีเงินเท่าไร ครั้งนี้ใช้เท่าไร เหลือเท่าไร
"""
from __future__ import annotations

import datetime as _dt

from . import thaidate as TD

KINDS = ["ซื้อ", "จ้าง", "เช่า", "แลกเปลี่ยน"]
KIND_PREFIX = {"ซื้อ": "ซ", "จ้าง": "จ", "เช่า": "ช", "แลกเปลี่ยน": "ลป"}
METHODS = ["วิธีเฉพาะเจาะจง", "วิธีคัดเลือก", "วิธีประกาศเชิญชวนทั่วไป (e-market)",
           "วิธีประกาศเชิญชวนทั่วไป (e-bidding)"]
CONTRACT_TYPES = ["ใบสั่งซื้อ/ใบสั่งจ้าง", "ข้อตกลงเป็นหนังสือ", "สัญญา"]
STATUSES = ["ขออนุมัติ", "อนุมัติแล้ว", "ก่อหนี้ผูกพัน", "ตรวจรับแล้ว", "เบิกจ่ายแล้ว", "ยกเลิก"]
SPECIFIC_LIMIT = 500000.0      # มาตรา 56 (2) (ข) วิธีเฉพาะเจาะจง วงเงินไม่เกิน 500,000 บาท
WHT_RATE = 0.01                # ภาษีหัก ณ ที่จ่าย ส่วนราชการ 1 %
WHT_MIN = 10000.0              # จ่ายครั้งหนึ่งตั้งแต่ 10,000 บาท
VAT = 0.07

SQL = """
CREATE TABLE IF NOT EXISTS procurements(
  id INTEGER PRIMARY KEY, fy INTEGER NOT NULL, number TEXT, kind TEXT NOT NULL,
  method TEXT DEFAULT '', title TEXT NOT NULL, reason TEXT DEFAULT '',
  budget_item_id INTEGER REFERENCES budget_items(id), amount REAL DEFAULT 0,
  median_price REAL DEFAULT 0, vendor TEXT DEFAULT '', vendor_tax_id TEXT DEFAULT '',
  vendor_vat INTEGER DEFAULT 1, contract_amount REAL DEFAULT 0, egp_no TEXT DEFAULT '',
  date_request TEXT, date_approve TEXT, order_no TEXT DEFAULT '', order_date TEXT,
  contract_type TEXT DEFAULT '', due_date TEXT, inspect_date TEXT, inspect_note TEXT DEFAULT '',
  fine REAL DEFAULT 0, status TEXT DEFAULT 'ขออนุมัติ', rent_from TEXT, rent_to TEXT,
  exchange_asset_id INTEGER, committee TEXT DEFAULT '', requester TEXT DEFAULT '',
  note TEXT DEFAULT '', cancel_reason TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS procurement_lines(
  id INTEGER PRIMARY KEY, proc_id INTEGER NOT NULL REFERENCES procurements(id),
  name TEXT NOT NULL, qty REAL DEFAULT 1, unit TEXT DEFAULT '', unit_price REAL DEFAULT 0,
  target TEXT DEFAULT '', category_id INTEGER, registered INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS payments(
  id INTEGER PRIMARY KEY, proc_id INTEGER NOT NULL REFERENCES procurements(id),
  date TEXT NOT NULL, amount REAL NOT NULL, wht REAL DEFAULT 0, fine REAL DEFAULT 0,
  net REAL DEFAULT 0, voucher_no TEXT DEFAULT '', note TEXT DEFAULT '');
"""

FIELDS = ("fy", "number", "kind", "method", "title", "reason", "budget_item_id", "amount",
          "median_price", "vendor", "vendor_tax_id", "vendor_vat", "egp_no", "date_request",
          "due_date", "rent_from", "rent_to", "exchange_asset_id", "committee", "requester", "note",
          "division_id", "preparer", "preparer_pos", "installments", "inspect_mode", "committee_members")
INSPECT_MODES = ["ผู้ตรวจรับพัสดุ", "คณะกรรมการตรวจรับพัสดุ"]
COMMITTEE_ROLES = ["ประธานกรรมการ", "กรรมการ", "กรรมการและเลขานุการ"]


def parse_members(text) -> list[tuple[str, str, str]]:
    """«ชื่อ|ตำแหน่ง|หน้าที่» ทีละบรรทัด → [(ชื่อ, ตำแหน่ง, หน้าที่)]."""
    out = []
    for line in (text or "").splitlines():
        parts = (line.split("|") + ["", "", ""])[:3]
        if parts[0].strip():
            out.append(tuple(x.strip() for x in parts))
    return out


def members_text(members) -> str:
    return "\n".join("|".join(m) for m in members if m and str(m[0]).strip())


def check_inspectors(mode, members):
    """ผู้ตรวจรับพัสดุ 1 คน · คณะกรรมการตรวจรับพัสดุ 3–5 คน (ระเบียบฯ ข้อ 25 ข้อ 175 และกฎกระทรวงวงเงิน)."""
    n = len(members)
    if not n:
        return
    if mode == INSPECT_MODES[1] and not 3 <= n <= 5:
        raise ValueError(f"คณะกรรมการตรวจรับพัสดุต้องมี 3–5 คน (ตอนนี้ {n} คน)")
    if mode == INSPECT_MODES[0] and n != 1:
        raise ValueError(f"ผู้ตรวจรับพัสดุมีได้ 1 คน (ตอนนี้ {n} คน) — ถ้ามากกว่าให้เลือก «คณะกรรมการตรวจรับพัสดุ»")


BOND_NONE = "ไม่มีหลักประกัน"
BOND_KINDS = (BOND_NONE, "เงินสด", "เช็คหรือดราฟท์ที่ธนาคารเซ็นสั่งจ่าย", "หนังสือค้ำประกันของธนาคาร",
              "หนังสือค้ำประกันของบรรษัท/บริษัทเงินทุน", "พันธบัตรรัฐบาลไทย")


def _add_months(d, n):
    y, m = divmod(d.month - 1 + int(n), 12)
    y += d.year
    m += 1
    import calendar
    return _dt.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def _months_text(n):
    n = int(n)
    y, m = divmod(n, 12)
    return " ".join(x for x in ((f"{y} ปี" if y else ""), (f"{m} เดือน" if m else "")) if x) or "0 เดือน"


def suggest_method(amount, limit=SPECIFIC_LIMIT) -> str:
    return METHODS[0] if float(amount or 0) <= limit else METHODS[3]


def wht(amount, vendor_vat=True, rate=WHT_RATE, minimum=WHT_MIN) -> float:
    """ภาษีหัก ณ ที่จ่ายจากยอดก่อนภาษีมูลค่าเพิ่ม."""
    base = float(amount or 0) / (1 + VAT) if vendor_vat else float(amount or 0)
    return round(base * rate, 2) if float(amount or 0) >= minimum else 0.0



# หมวดรายจ่ายที่เกี่ยวข้องกับแต่ละประเภทการจัดหา (ค่าเริ่มต้นของตัวกรอง — เลือก «ทุกหมวด» ได้)
KIND_CATEGORIES = {
    "ซื้อ": ("ค่าวัสดุ", "ค่าครุภัณฑ์", "ค่าใช้สอย", "ค่าที่ดินและสิ่งก่อสร้าง"),
    "แลกเปลี่ยน": ("ค่าวัสดุ", "ค่าครุภัณฑ์"),
    "จ้าง": ("ค่าใช้สอย", "ค่าครุภัณฑ์", "ค่าที่ดินและสิ่งก่อสร้าง", "รายจ่ายอื่น"),
    "เช่า": ("ค่าใช้สอย",),
}

class ProcurementMixin:
    """Procurement methods of :class:`venitsupply.db.Store`."""

    def _proc_init(self):
        self.con.executescript(SQL)
        self.con.executescript("""CREATE TABLE IF NOT EXISTS staff(
  id INTEGER PRIMARY KEY, division_id INTEGER, name TEXT NOT NULL, position TEXT DEFAULT '', note TEXT DEFAULT '');""")
        cols = [r[1] for r in self.con.execute("PRAGMA table_info(procurements)")]
        for col, decl in (("preparer", "TEXT DEFAULT ''"), ("preparer_pos", "TEXT DEFAULT ''"),
                          ("installments", "INTEGER DEFAULT 1"), ("inspect_mode", "TEXT DEFAULT 'ผู้ตรวจรับพัสดุ'"),
                          ("committee_members", "TEXT DEFAULT ''"), ("division_id", "INTEGER"),
                          # หลักประกันสัญญา (ข้อ 166–169) และระยะเวลารับประกันความชำรุดบกพร่อง (เจ้าของ 25 ธ.ค. 2569)
                          ("warranty_months", "INTEGER"), ("bond_kind", "TEXT DEFAULT ''"),
                          ("bond_amount", "REAL DEFAULT 0"), ("bond_no", "TEXT DEFAULT ''"),
                          ("bond_issuer", "TEXT DEFAULT ''"), ("bond_date", "TEXT"), ("bond_until", "TEXT"),
                          ("bond_return_date", "TEXT"), ("bond_note", "TEXT DEFAULT ''")):
            if col not in cols:
                self.con.execute(f"ALTER TABLE procurements ADD COLUMN {col} {decl}")
        for tbl in ("assets", "moves"):             # ที่มาจากการจัดซื้อ — ใช้แสดงวันตรวจรับ/ประกันในเมนูอื่น
            if "proc_id" not in [r[1] for r in self.con.execute(f"PRAGMA table_info({tbl})")]:
                self.con.execute(f"ALTER TABLE {tbl} ADD COLUMN proc_id INTEGER")
        self.con.execute("""CREATE TABLE IF NOT EXISTS division_signers(
  division_id INTEGER NOT NULL, role TEXT NOT NULL, name TEXT DEFAULT '', position TEXT DEFAULT '',
  PRIMARY KEY(division_id, role))""")
        self.con.commit()

    def repair_procurements(self) -> int:
        """ซ่อมข้อมูลเก่า: วันที่ที่บันทึกก่อนแก้ช่องวันที่ พ.ศ. (ค่าว่างของ Qt = 14 ก.ย. 1752 → แสดง 2295)
        ให้เป็นค่าว่าง และเติมกองจากรายการงบประมาณที่ใช้."""
        n = 0
        for col in ("date_request", "date_approve", "order_date", "due_date", "inspect_date", "rent_from", "rent_to"):
            n += self.con.execute(f"UPDATE procurements SET {col}=NULL WHERE {col} IS NOT NULL AND {col}<>'' "
                                  f"AND {col} < '1900'").rowcount
        # เจ้าของ 22 ธ.ค. 2569 «เจ้าหน้าที่พัสดุ ตัดคำว่า พัสดุ ออกทุกรายการ» (ระเบียบฯ ใช้คำว่า «เจ้าหน้าที่»)
        self.con.execute("UPDATE settings SET value='เจ้าหน้าที่' WHERE key='officer_pos' AND value='เจ้าหน้าที่พัสดุ'")
        self.con.execute("UPDATE division_signers SET position='เจ้าหน้าที่' WHERE position='เจ้าหน้าที่พัสดุ'")
        bcols = [r[1] for r in self.con.execute("PRAGMA table_info(budget_items)")]
        if "division_id" in bcols:
            n += self.con.execute(
                "UPDATE procurements SET division_id=(SELECT b.division_id FROM budget_items b "
                "WHERE b.id=procurements.budget_item_id) WHERE division_id IS NULL AND budget_item_id IS NOT NULL "
                "AND (SELECT b.division_id FROM budget_items b WHERE b.id=procurements.budget_item_id) IS NOT NULL"
            ).rowcount
        self.con.commit()
        return n

    # ----------------------------------------------------------- ผู้ลงนามแยกตามกอง
    SIGN_ROLES = (("officer", "เจ้าหน้าที่"), ("head_officer", "หัวหน้าเจ้าหน้าที่"),
                  ("head", "หัวหน้าหน่วยงานของรัฐ"))

    def division_signers(self) -> dict:
        """{division_id: {role: (name, position)}} — กองที่ตั้งผู้ลงนามไว้."""
        out = {}
        for r in self.q("SELECT * FROM division_signers"):
            out.setdefault(r["division_id"], {})[r["role"]] = (r["name"] or "", r["position"] or "")
        return out

    def set_division_signers(self, did, values: dict):
        """values = {role: (name, position)}; ทุกช่องว่าง = ลบ (ใช้ค่าของหน่วยงาน)."""
        self.con.execute("DELETE FROM division_signers WHERE division_id=?", (did,))
        for role, (name, pos) in values.items():
            if (name or "").strip() or (pos or "").strip():
                self.con.execute("INSERT INTO division_signers(division_id, role, name, position) VALUES(?,?,?,?)",
                                 (did, role, (name or "").strip(), (pos or "").strip()))
        self.con.commit()

    def signer(self, role, division_id=None):
        """(ชื่อ, ตำแหน่ง) ของผู้ลงนาม: ของกอง (หรือกองแม่) ก่อน แล้วจึงใช้ค่าของหน่วยงานใน «ตั้งค่า»."""
        did = division_id
        seen = set()
        while did and did not in seen:
            seen.add(did)
            r = self.one("SELECT name, position FROM division_signers WHERE division_id=? AND role=?", (did, role))
            if r is not None and (r["name"] or r["position"]):
                return r["name"] or self.setting(role) or "", r["position"] or self.setting(role + "_pos") or ""
            d = self.one("SELECT parent_id FROM divisions WHERE id=?", (did,)) if hasattr(self, "division") else None
            did = d["parent_id"] if d is not None else None
        return self.setting(role) or "", self.setting(role + "_pos") or ""

    # ----------------------------------------------------------- staff (รายชื่อเจ้าหน้าที่ในกอง)
    def staff(self, division_id=None, include_sub=True):
        if not division_id:
            return self.q("SELECT s.*, d.name AS division FROM staff s LEFT JOIN divisions d ON d.id=s.division_id "
                          "ORDER BY d.seq, s.id")
        ids = self.descendants(division_id) if include_sub and hasattr(self, "descendants") else [division_id]
        return self.q(f"SELECT s.*, d.name AS division FROM staff s LEFT JOIN divisions d ON d.id=s.division_id "
                      f"WHERE s.division_id IN ({','.join('?' * len(ids))}) ORDER BY d.seq, s.id", ids)

    def save_staff(self, data: dict, sid=None) -> int:
        d = {k: data[k] for k in ("division_id", "name", "position", "note") if k in data}
        if "name" in d and not str(d["name"]).strip():
            raise ValueError("กรอกชื่อเจ้าหน้าที่")
        if sid:
            self.run(f"UPDATE staff SET {','.join(f'{k}=?' for k in d)} WHERE id=?", (*d.values(), sid))
            return sid
        return self.run(f"INSERT INTO staff({','.join(d)}) VALUES({','.join('?' * len(d))})", tuple(d.values()))

    def delete_staff(self, sid):
        self.run("DELETE FROM staff WHERE id=?", (sid,))

    def proc_budget_choices(self, fy, kind, did=None, category=None) -> list[dict]:
        """รายการงบที่จัดซื้อจัดจ้างได้ พร้อมเงินคงเหลือ — เจ้าของ 25 ธ.ค. 2569: «การจัดซื้อจัดจ้างทุกกรณี ให้สัมพันธ์กับ
        หมวดการเบิกจ่ายเงินที่มีเงินคงเหลือ». category=None → หมวดที่เกี่ยวข้องกับ *kind* (KIND_CATEGORIES),
        "*" → ทุกหมวดที่จัดซื้อจัดจ้างได้. คืน dict(item, available, usable) เรียงตามข้อบัญญัติ."""
        cats = KIND_CATEGORIES.get(kind) if category is None else (None if category == "*" else (category,))
        out = []
        for b in self.budget_items(fy, procurement_only=True):
            if did and "division_id" in b.keys() and b["division_id"] and b["division_id"] != did:
                continue
            if cats and b["category"] not in cats:
                continue
            av = self.balance(b["id"])["available"]
            out.append(dict(item=b, available=av, usable=av > 0))
        return out

    def category_totals(self, fy, did=None) -> dict:
        """เงินคงเหลือรวมแต่ละหมวด (ที่จัดซื้อจัดจ้างได้) ของกอง."""
        t = {}
        for x in self.proc_budget_choices(fy, None, did, "*"):
            t[x["item"]["category"]] = t.get(x["item"]["category"], 0.0) + x["available"]
        return t

    def category_balance(self, bid) -> dict:
        """เงินคงเหลือทั้งหมวด (เช่น ค่าใช้สอย) ของกองเดียวกันในปีงบประมาณเดียวกับรายการงบ *bid*."""
        b = self.budget_item(bid)
        if b is None:
            return {}
        did = b["division_id"] if "division_id" in b.keys() else None
        sql = "SELECT id FROM budget_items WHERE fy=? AND category=?"
        args = [b["fy"], b["category"]]
        if did:
            sql += " AND division_id=?"
            args.append(did)
        t = dict(budget=0.0, available=0.0, items=0, category=b["category"], fy=b["fy"],
                 division=(self.division(did)["name"] if did and hasattr(self, "division") and self.division(did) else ""))
        for r in self.q(sql, args):
            bal = self.balance(r["id"])
            t["budget"] += bal["budget"]
            t["available"] += bal["available"]
            t["items"] += 1
        return t

    # ----------------------------------------------------------- helpers
    def next_proc_number(self, kind, fy) -> str:
        pre = KIND_PREFIX.get(kind, "พ")
        n = 1
        while self.one("SELECT 1 FROM procurements WHERE number=?", (f"{pre}.{n:03d}/{fy}",)):
            n += 1
        return f"{pre}.{n:03d}/{fy}"

    def procurement(self, pid):
        return self.one("SELECT p.*, b.name AS budget_name, b.category, b.type, b.plan, b.task "
                        "FROM procurements p LEFT JOIN budget_items b ON b.id=p.budget_item_id "
                        "WHERE p.id=?", (pid,))

    def lines(self, pid):
        return self.q("SELECT * FROM procurement_lines WHERE proc_id=? ORDER BY id", (pid,))

    def payments(self, pid=None):
        if pid:
            return self.q("SELECT * FROM payments WHERE proc_id=? ORDER BY date, id", (pid,))
        return self.q("SELECT pay.*, p.number, p.title, p.vendor FROM payments pay "
                      "JOIN procurements p ON p.id=pay.proc_id ORDER BY pay.date, pay.id")

    def paid(self, pid) -> float:
        return self.one("SELECT IFNULL(SUM(amount),0) AS s FROM payments WHERE proc_id=?", (pid,))["s"]

    def procurements(self, fy=None, kind=None, status=None, text=""):
        sql = ("SELECT p.*, b.name AS budget_name, b.category, b.type, "
               "COALESCE(p.division_id, b.division_id) AS div_id FROM procurements p "
               "LEFT JOIN budget_items b ON b.id=p.budget_item_id WHERE 1=1")
        args = []
        for col, v in (("p.fy", fy), ("p.kind", kind), ("p.status", status)):
            if v:
                sql += f" AND {col}=?"
                args.append(v)
        if text:
            sql += " AND (p.number LIKE ? OR p.title LIKE ? OR p.vendor LIKE ? OR p.egp_no LIKE ?)"
            args += [f"%{text}%"] * 4
        return self.q(sql + " ORDER BY p.date_request DESC, p.id DESC", args)

    def check_budget(self, bid, amount, exclude_proc=None) -> dict:
        """มีเงินเท่าไร / ครั้งนี้ / เหลือเท่าไร — raises when the money is not enough."""
        b = self.balance(bid, exclude_proc=exclude_proc)
        after = round(b["available"] - float(amount or 0), 2)
        out = dict(b, this=float(amount or 0), after=after)
        if after < -0.004:
            raise ValueError(f"งบประมาณไม่พอ: คงเหลือ {b['available']:,.2f} บาท "
                             f"ครั้งนี้ {float(amount):,.2f} บาท ขาด {-after:,.2f} บาท")
        return out

    # -------------------------------------------------------------- flow
    def save_procurement(self, data: dict, lines=None, pid=None) -> int:
        d = {k: data[k] for k in FIELDS if k in data}
        if not str(d.get("title", "x")).strip():
            raise ValueError("กรอกชื่อรายการ/โครงการ")
        if d.get("kind") and d["kind"] not in KINDS:
            raise ValueError("ประเภทการจัดหาไม่ถูกต้อง")
        lines = lines if lines is not None else None
        if lines:
            total = round(sum(float(x.get("qty") or 0) * float(x.get("unit_price") or 0) for x in lines), 2)
            if not d.get("amount"):
                d["amount"] = total
        cur = self.procurement(pid) if pid else None
        if cur and cur["status"] not in ("ขออนุมัติ", "อนุมัติแล้ว"):
            # after the order only notes and dates may change
            d = {k: v for k, v in d.items() if k in ("note", "committee", "due_date", "egp_no", "vendor_tax_id",
                                                     "committee_members", "inspect_mode", "preparer", "preparer_pos")}
            lines = None
        if "committee_members" in d or "inspect_mode" in d:
            mem = d.get("committee_members")
            members = parse_members(mem) if isinstance(mem, str) else list(mem or [])
            check_inspectors(d.get("inspect_mode") or INSPECT_MODES[0], members)
            d["committee_members"] = members_text(members)
            if members:
                d["committee"] = ", ".join(f"{n} ({r or p})" if (r or p) else n for n, p, r in members)
        if "installments" in d:
            d["installments"] = max(1, int(d["installments"] or 1))
        if d.get("budget_item_id") and not d.get("division_id"):
            bi = self.budget_item(d["budget_item_id"])
            if bi is not None and "division_id" in bi.keys() and bi["division_id"]:
                d["division_id"] = bi["division_id"]          # the กอง that owns the budget
        if d.get("budget_item_id"):
            b = self.budget_item(d["budget_item_id"])
            when = d.get("date_request") or (cur["date_request"] if cur else None) or str(TD.today())
            fy = d.get("fy") or TD.fiscal_year(when)
            if b and b["fy"] != fy:
                raise ValueError(f"วันที่ขอ {TD.thai(when, False)} อยู่ในปีงบประมาณ พ.ศ. {fy} แต่เลือกรายการงบของปี "
                                 f"พ.ศ. {b['fy']} — ให้เลือกรายการงบตามข้อบัญญัติปี พ.ศ. {fy} "
                                 "(งบประมาณปีไหนใช้ปีนั้น ห้ามข้ามปี)")
            if cur and d.get("date_request"):
                d["fy"] = fy
        if d.get("budget_item_id") and "amount" in d:
            self.check_budget(d["budget_item_id"], d["amount"], exclude_proc=pid)
        if not pid and not d.get("method"):
            d["method"] = suggest_method(d.get("amount") or 0, self.fnum("specific_limit", SPECIFIC_LIMIT))
        if not pid:
            d.setdefault("fy", TD.fiscal_year(d.get("date_request") or TD.today()))
            d.setdefault("date_request", str(TD.today()))
            if not d.get("number"):
                d["number"] = self.next_proc_number(d.get("kind", "ซื้อ"), d["fy"])
            pid = self.run(f"INSERT INTO procurements({','.join(d)}) VALUES({','.join('?' * len(d))})",
                           tuple(d.values()))
        elif d:
            self.run(f"UPDATE procurements SET {','.join(f'{k}=?' for k in d)} WHERE id=?", (*d.values(), pid))
        if lines is not None:
            self.con.execute("DELETE FROM procurement_lines WHERE proc_id=?", (pid,))
            for x in lines:
                self.con.execute("INSERT INTO procurement_lines(proc_id,name,qty,unit,unit_price,target,"
                                 "category_id) VALUES(?,?,?,?,?,?,?)",
                                 (pid, x["name"], x.get("qty") or 1, x.get("unit", ""),
                                  x.get("unit_price") or 0, x.get("target", ""), x.get("category_id")))
            self.con.commit()
        return pid

    def _status(self, pid, want, new, **cols):
        p = self.procurement(pid)
        if p is None:
            raise ValueError("ไม่พบรายการ")
        if p["status"] not in want:
            raise ValueError(f"รายการอยู่ในขั้น «{p['status']}» ทำขั้นนี้ไม่ได้")
        cols["status"] = new
        self.run(f"UPDATE procurements SET {','.join(f'{k}=?' for k in cols)} WHERE id=?",
                 (*cols.values(), pid))
        return p

    def _in_year(self, p, date, step):
        """งบประมาณปีไหนใช้ปีนั้น: ขั้น «ขออนุมัติ / อนุมัติ / ก่อหนี้ผูกพัน» ต้องอยู่ในปีงบประมาณของรายการ
        (1 ต.ค. – 30 ก.ย.); เมื่อก่อหนี้ผูกพันในปีแล้ว ตรวจรับและเบิกจ่ายข้ามปีได้ (เบิกเหลื่อมปี)."""
        if not p or not p["fy"] or not date:
            return
        if TD.fiscal_year(date) != p["fy"]:
            s, e = TD.fiscal_range(p["fy"])
            raise ValueError(
                f"{step}วันที่ {TD.thai(date, False)} อยู่ในปีงบประมาณ พ.ศ. {TD.fiscal_year(date)} แต่รายการนี้ใช้งบประมาณ"
                f"ปี พ.ศ. {p['fy']} ({TD.thai(s, False)} – {TD.thai(e, False)}) — งบประมาณปีไหนใช้ปีนั้น "
                "ห้ามข้ามปี (ข้ามปีได้เฉพาะการตรวจรับ/เบิกจ่ายของรายการที่ก่อหนี้ผูกพันไว้แล้วในปีนั้น)")

    def approve(self, pid, date=None):
        p = self.procurement(pid)
        self._in_year(p, str(date or TD.today()), "อนุมัติ")
        if p and p["budget_item_id"]:
            self.check_budget(p["budget_item_id"], p["amount"], exclude_proc=pid)
        self._status(pid, ("ขออนุมัติ",), "อนุมัติแล้ว", date_approve=str(date or TD.today()))

    def order(self, pid, vendor, contract_amount, order_no="", date=None, due_date=None,
              contract_type=CONTRACT_TYPES[0], egp_no=None, vendor_vat=None, vendor_tax_id=None):
        """ก่อหนี้ผูกพัน: ออกใบสั่งซื้อ/สั่งจ้าง หรือทำสัญญา — ต้องภายในปีงบประมาณของรายการ."""
        p = self.procurement(pid)
        self._in_year(p, str(date or TD.today()), "ก่อหนี้ผูกพัน (ใบสั่ง/สัญญา) ")
        if p and p["budget_item_id"]:
            self.check_budget(p["budget_item_id"], contract_amount, exclude_proc=pid)
        cols = dict(vendor=vendor, contract_amount=float(contract_amount), order_no=order_no,
                    order_date=str(date or TD.today()), due_date=due_date or None,
                    contract_type=contract_type)
        if egp_no is not None:
            cols["egp_no"] = egp_no
        if vendor_vat is not None:
            cols["vendor_vat"] = int(bool(vendor_vat))
        if vendor_tax_id is not None:
            cols["vendor_tax_id"] = vendor_tax_id
        if not cols["order_no"]:
            cols["order_no"] = p["number"] if p else ""
        self._status(pid, ("อนุมัติแล้ว",), "ก่อหนี้ผูกพัน", **cols)

    def fine_for(self, pid, delivered) -> float:
        """ค่าปรับส่งมอบล่าช้า: ต่อวัน = ราคา × อัตรา (ซื้อ/เช่า ค่าเริ่มต้น 0.2 %, จ้าง 0.1 %
        ไม่ต่ำกว่าวันละ 100 บาทสำหรับงานจ้าง) — อัตราแก้ได้ในตั้งค่าตามที่ระบุในสัญญา."""
        p = self.procurement(pid)
        due, got = TD.parse(p["due_date"]), TD.parse(delivered)
        if not due or not got or got <= due:
            return 0.0
        hire = p["kind"] == "จ้าง"
        rate = self.fnum("fine_rate_hire" if hire else "fine_rate", 0.1 if hire else 0.2) / 100
        per_day = (p["contract_amount"] or p["amount"] or 0) * rate
        if hire:
            per_day = max(per_day, 100.0)
        return round(per_day * (got - due).days, 2)

    def inspect_proc(self, pid, date=None, note="", fine=None, register=True):
        """ตรวจรับ — ลงทะเบียนครุภัณฑ์/รับวัสดุเข้าคลังจากรายการที่เลือกไว้."""
        date = str(date or TD.today())
        if fine is None:
            fine = self.fine_for(pid, date)
        p = self._status(pid, ("ก่อหนี้ผูกพัน",), "ตรวจรับแล้ว", inspect_date=date,
                         inspect_note=note, fine=fine)
        if register:
            self.register_lines(pid, date)
        if p["kind"] == "แลกเปลี่ยน" and p["exchange_asset_id"]:
            self.dispose(p["exchange_asset_id"], date, "แลกเปลี่ยน", 0, p["number"])
        return fine

    # ------------------------------------------------- automatic registration
    def register_target(self, pid) -> tuple[str, int | None]:
        """Where a purchase goes by its budget: ค่าครุภัณฑ์ → ทะเบียนครุภัณฑ์, ค่าวัสดุ → บัญชีวัสดุ.

        Only ซื้อ / แลกเปลี่ยน; repairs and services (จ้าง, เช่า, ค่าบำรุงรักษา…) are not registered.
        Returns (target, category id of the asset/material type that best matches the budget type).
        """
        p = self.procurement(pid)
        return self.target_for(p["budget_item_id"], p["kind"]) if p else ("", None)

    def target_for(self, bid, kind) -> tuple[str, int | None]:
        b = self.budget_item(bid) if bid else None
        if b is None or kind not in ("ซื้อ", "แลกเปลี่ยน"):
            return "", None
        cat, typ = b["category"] or "", (b["type"] or "").replace(" ", "")
        if typ.startswith(("ค่าบำรุง", "ค่าซ่อม", "ค่าปรับปรุง")):
            return "", None
        cat = cat.replace(" ", "")              # ข้อบัญญัติบางเล่มเขียน «หมวดค่าวัสดุ» / ประเภท «วัสดุ…»
        kind = ("asset" if "ค่าครุภัณฑ์" in cat or (not cat and typ.startswith("ครุภัณฑ์")) else
                "material" if "ค่าวัสดุ" in cat or (not cat and typ.startswith("วัสดุ")) else "")
        if not kind:
            return "", None
        best, score = None, 0
        for c in self.categories(kind):
            name = c["name"].replace(" ", "")
            core = name.replace("ครุภัณฑ์", "").replace("วัสดุ", "")
            sc = 100 if name == typ else (len(core) if core and core in typ else 0)
            if sc > score:
                best, score = c["id"], sc
        if best is None:                          # «…อื่น» of that kind
            other = [c for c in self.categories(kind) if c["name"].endswith("อื่น")]
            best = other[0]["id"] if other else None
        return kind, best

    def auto_lines(self, pid):
        """Make sure a ซื้อ/แลกเปลี่ยน of ครุภัณฑ์/วัสดุ has lines that will be registered."""
        kind, cid = self.register_target(pid)
        if not kind:
            return
        p = self.procurement(pid)
        lines = self.lines(pid)
        if not lines:
            name = (p["title"] or "").strip()
            for pre in ("จัดซื้อ", "ซื้อ"):
                if name.startswith(pre):
                    name = name[len(pre):].strip()
            self.con.execute("INSERT INTO procurement_lines(proc_id,name,qty,unit,unit_price,target,category_id)"
                             " VALUES(?,?,?,?,?,?,?)",
                             (pid, name or p["title"], 1, "เครื่อง" if kind == "asset" else "หน่วย",
                              p["contract_amount"] or p["amount"] or 0, kind, cid))
        else:
            for ln in lines:
                if not ln["target"] and not ln["registered"]:
                    self.con.execute("UPDATE procurement_lines SET target=?, category_id=? WHERE id=?",
                                     (kind, ln["category_id"] or cid, ln["id"]))
        self.con.commit()

    # ---- หลักประกันสัญญา · ประกันความชำรุดบกพร่อง (เจ้าของ 25 ธ.ค. 2569)
    def save_guarantee(self, pid, data: dict):
        keys = ("warranty_months", "bond_kind", "bond_amount", "bond_no", "bond_issuer", "bond_date",
                "bond_until", "bond_return_date", "bond_note")
        d = {k: (data[k] or None) if k in ("bond_date", "bond_until", "bond_return_date") else data[k]
             for k in keys if k in data}
        if d.get("bond_kind") and d["bond_kind"] not in BOND_KINDS:
            raise ValueError("ประเภทหลักประกันไม่ถูกต้อง (ข้อ 166)")
        if d:
            self.con.execute(f"UPDATE procurements SET {', '.join(k + '=?' for k in d)} WHERE id=?",
                             (*d.values(), pid))
            self.con.commit()

    def default_warranty_months(self, pid):
        """จากเอกสาร Spec/TOR ในแฟ้ม (ข้อ 10 ระยะเวลารับประกัน) ถ้ามี — «1 ปี» / «6 เดือน»."""
        try:
            txt = self.case_info("proc", pid).get("tor_warranty", "")
        except Exception:  # noqa: BLE001
            txt = ""
        import re as _re
        m = _re.search(r"(\d+)\s*ปี", txt or "")
        n = _re.search(r"(\d+)\s*เดือน", txt or "")
        if m or n:
            return (int(m.group(1)) * 12 if m else 0) + (int(n.group(1)) if n else 0)
        return None

    def guarantee(self, pid, on=None) -> dict:
        """สถานะประกันความชำรุดบกพร่องและหลักประกันสัญญาของการจัดซื้อหนึ่งรายการ (ใช้แสดงทุกเมนู)."""
        p = self.procurement(pid)
        on = TD.parse(on) or TD.today()
        g = dict(pid=pid, number=p["number"], vendor=p["vendor"] or "", inspect_date=p["inspect_date"],
                 months=p["warranty_months"], end=None, left=None)
        insp = TD.parse(p["inspect_date"])
        # ระยะประกันความชำรุดบกพร่อง: นับถัดจากวันที่ตรวจรับ
        if p["warranty_months"] is None:
            g["w_state"], g["w_text"] = "ยังไม่ระบุ", "ยังไม่ระบุระยะประกันความชำรุดบกพร่อง"
        elif not p["warranty_months"]:
            g["w_state"], g["w_text"] = "ไม่มี", "ไม่มีการรับประกันความชำรุดบกพร่อง"
        elif not insp:
            g["w_state"] = "รอตรวจรับ"
            g["w_text"] = f"รับประกันความชำรุดบกพร่อง {_months_text(p['warranty_months'])} นับถัดจากวันตรวจรับ (ยังไม่ตรวจรับ)"
        else:
            end = _add_months(insp, p["warranty_months"])
            g["end"], g["left"] = end, (end - on).days
            g["w_state"] = "อยู่ในระยะประกัน" if end >= on else "พ้นระยะประกัน"
            g["w_text"] = (f"รับประกันความชำรุดบกพร่อง {_months_text(p['warranty_months'])} ถึง {TD.thai(end)} "
                           + (f"(เหลือ {g['left']:,} วัน)" if end >= on else "(พ้นระยะประกันแล้ว)"))
        # หลักประกันสัญญา
        kind = p["bond_kind"] or ""
        g["bond_kind"], g["bond_amount"] = kind, float(p["bond_amount"] or 0)
        g["return_from"] = g["return_by"] = None
        if not kind:
            g["b_state"], g["b_text"] = "ยังไม่ระบุ", "ยังไม่ระบุว่ามีหลักประกันสัญญาหรือไม่"
        elif kind == BOND_NONE:
            g["b_state"], g["b_text"] = "ไม่มี", "ไม่มีหลักประกันสัญญา" + (f" ({p['bond_note']})" if p["bond_note"] else "")
        else:
            desc = (f"หลักประกันสัญญา: {kind} {g['bond_amount']:,.2f} บาท"
                    + (f" เลขที่ {p['bond_no']}" if p["bond_no"] else "")
                    + (f" ({p['bond_issuer']})" if p["bond_issuer"] else ""))
            if p["bond_return_date"]:
                g["b_state"] = "คืนแล้ว"
                g["b_text"] = desc + f" — คืนแล้ว {TD.thai(p['bond_return_date'])}"
            else:
                # ข้อ 169: คืนเมื่อคู่สัญญาพ้นข้อผูกพัน (รวมระยะประกันความชำรุดบกพร่อง) ไม่เกิน 15 วัน
                free = g["end"] if g["end"] else insp
                if free:
                    g["return_from"] = free + _dt.timedelta(days=1)
                    g["return_by"] = free + _dt.timedelta(days=15)
                if g["return_from"] and on >= g["return_from"]:
                    g["b_state"] = "ถึงกำหนดคืน"
                    g["b_text"] = desc + f" — ถึงกำหนดคืน (ภายใน {TD.thai(g['return_by'])} ข้อ 169)"
                else:
                    g["b_state"] = "ถือไว้"
                    g["b_text"] = desc + (f" — ถือไว้ คืนได้ตั้งแต่ {TD.thai(g['return_from'])}"
                                          if g["return_from"] else " — ถือไว้ (คืนหลังพ้นข้อผูกพันตามสัญญา)")
        g["insp_text"] = (f"ได้มาจาก {p['number']} · ตรวจรับ {TD.thai(p['inspect_date'])}" if insp
                          else f"ได้มาจาก {p['number']} · ยังไม่ตรวจรับ")
        g["text"] = " · ".join((g["insp_text"], g["w_text"], g["b_text"]))
        return g

    @staticmethod
    def guarantee_short(g) -> str:
        """ข้อความสั้นสำหรับตาราง: ตรวจรับ · ประกัน · หลักประกัน."""
        if not g:
            return ""
        a = f"ตรวจรับ {TD.thai(g['inspect_date'])}" if g["inspect_date"] else "ยังไม่ตรวจรับ"
        w = {"อยู่ในระยะประกัน": f"ประกันถึง {TD.thai(g['end'])}", "พ้นระยะประกัน": f"พ้นประกัน {TD.thai(g['end'])}",
             "ไม่มี": "ไม่มีประกัน", "ยังไม่ระบุ": "ประกัน: ยังไม่ระบุ",
             "รอตรวจรับ": "ประกัน " + _months_text(g["months"] or 0)}[g["w_state"]]
        b = {"ไม่มี": "ไม่มีหลักประกัน", "ยังไม่ระบุ": "หลักประกัน: ยังไม่ระบุ", "คืนแล้ว": "คืนหลักประกันแล้ว",
             "ถึงกำหนดคืน": f"หลักประกัน {g['bond_amount']:,.0f} ถึงกำหนดคืน",
             "ถือไว้": f"หลักประกัน {g['bond_amount']:,.0f} ถือไว้"}[g["b_state"]]
        return f"{g['number']} · {a} · {w} · {b}"

    def source_proc(self, asset_id=None, material_move=None):
        """การจัดซื้อที่เป็นที่มาของครุภัณฑ์ (proc_id หรือเลขที่เอกสาร) — None ถ้าไม่ได้มาจากการจัดซื้อในโปรแกรม."""
        if asset_id is not None:
            a = self.one("SELECT proc_id, document_no FROM assets WHERE id=?", (asset_id,))
            if a is None:
                return None
            if a["proc_id"]:
                return a["proc_id"]
            if a["document_no"]:
                r = self.one("SELECT id FROM procurements WHERE number=? OR (order_no<>'' AND order_no=?)",
                             (a["document_no"], a["document_no"]))
                return r["id"] if r else None
        return None

    def asset_guarantee(self, asset_id, on=None):
        pid = self.source_proc(asset_id)
        return self.guarantee(pid, on) if pid else None

    def material_guarantees(self, material_id, on=None) -> list[dict]:
        out = []
        for r in self.q("SELECT DISTINCT m.proc_id AS pid, m.note FROM moves m WHERE material_id=? AND kind='in'",
                        (material_id,)):
            pid = r["pid"]
            if not pid and (r["note"] or "").startswith("ตรวจรับ "):
                x = self.one("SELECT id FROM procurements WHERE number=?", (r["note"][8:].strip(),))
                pid = x["id"] if x else None
            if pid and pid not in [g["pid"] for g in out]:
                out.append(self.guarantee(pid, on))
        return out

    def guarantee_alerts(self, on=None, days=60) -> dict:
        """หน้าหลัก: หลักประกันถึงกำหนดคืน · ประกันจะสิ้นสุดภายใน N วัน · ตรวจรับแล้วแต่ยังไม่ระบุหลักประกัน."""
        on = TD.parse(on) or TD.today()
        out = dict(bond_due=[], warranty_soon=[], unknown=[])
        for p in self.q("SELECT id FROM procurements WHERE inspect_date IS NOT NULL AND status<>'ยกเลิก'"):
            g = self.guarantee(p["id"], on)
            if g["b_state"] == "ถึงกำหนดคืน":
                out["bond_due"].append(g)
            if g["w_state"] == "อยู่ในระยะประกัน" and g["left"] is not None and g["left"] <= days:
                out["warranty_soon"].append(g)
            if g["b_state"] == "ยังไม่ระบุ" or g["w_state"] == "ยังไม่ระบุ":
                out["unknown"].append(g)
        return out

    def material_purchases(self, fy=None) -> list[dict]:
        """การซื้อวัสดุ (ตามงบค่าวัสดุ) พร้อมสถานะ: ลงบัญชีวัสดุแล้ว (ตรวจรับแล้ว) / รอตรวจรับ — แสดงในหน้าวัสดุ."""
        out = []
        for p in self.q("SELECT * FROM procurements WHERE kind IN ('ซื้อ','แลกเปลี่ยน') AND status<>'ยกเลิก' "
                        "ORDER BY date_request DESC, id DESC"):
            if self.target_for(p["budget_item_id"], p["kind"])[0] != "material":
                continue
            if fy and TD.fiscal_year(TD.parse(p["date_request"])) != fy:
                continue
            done = p["status"] in ("ตรวจรับแล้ว", "เบิกจ่ายแล้ว")
            n = self.one("SELECT COUNT(*) AS n FROM procurement_lines WHERE proc_id=? AND registered=1", (p["id"],))["n"]
            out.append(dict(p=p, done=done, registered=n))
        return out

    def register_missing(self) -> int:
        """ลงทะเบียนย้อนหลัง: purchases already inspected or paid whose ครุภัณฑ์/วัสดุ are not recorded."""
        n = 0
        for p in self.q("SELECT id, inspect_date, order_date, date_request FROM procurements "
                        "WHERE status IN ('ตรวจรับแล้ว','เบิกจ่ายแล้ว') AND kind IN ('ซื้อ','แลกเปลี่ยน')"):
            before = self.one("SELECT COUNT(*) AS n FROM procurement_lines WHERE proc_id=? AND registered=1",
                              (p["id"],))["n"]
            self.auto_lines(p["id"])
            self.register_lines(p["id"], p["inspect_date"] or p["order_date"] or p["date_request"])
            after = self.one("SELECT COUNT(*) AS n FROM procurement_lines WHERE proc_id=? AND registered=1",
                             (p["id"],))["n"]
            n += after - before
        return n

    def proc_stage(self, fy) -> dict:
        """Per budget item: (stage, text). stage 1 = รอตรวจรับ (เทา), 2 = ตรวจรับแล้ว ยังจ่ายไม่ครบ (ส้มอ่อน),
        3 = เบิกจ่ายครบแล้ว (ฟ้า) — the stage still outstanding when an item has several purchases."""
        out: dict[int, list] = {}
        for p in self.q("SELECT p.budget_item_id AS bid, p.status FROM procurements p "
                        "JOIN budget_items b ON b.id=p.budget_item_id WHERE b.fy=? AND p.status<>'ยกเลิก'", (fy,)):
            st = 3 if p["status"] == "เบิกจ่ายแล้ว" else 2 if p["status"] == "ตรวจรับแล้ว" else 1
            out.setdefault(p["bid"], []).append(st)
        res = {}
        for bid, sts in out.items():
            parts = [f"{lab} {sts.count(k)}" for k, lab in ((1, "รอตรวจรับ"), (2, "ตรวจรับแล้ว"),
                                                             (3, "เบิกจ่ายแล้ว")) if sts.count(k)]
            res[bid] = (min(sts), " · ".join(parts))
        return res

    def register_lines(self, pid, date):
        self.auto_lines(pid)
        p = self.procurement(pid)
        for ln in self.lines(pid):
            if ln["registered"] or ln["target"] not in ("asset", "material"):
                continue
            if ln["target"] == "asset":
                for _ in range(max(1, int(round(ln["qty"] or 1)))):
                    aid = self.save_asset(dict(name=ln["name"], category_id=ln["category_id"],
                                         unit=ln["unit"] or "เครื่อง", price=ln["unit_price"],
                                         acquire_date=date, vendor=p["vendor"],
                                         document_no=p["order_no"] or p["number"],
                                         method=p["method"], budget="เงินงบประมาณ", status="ใช้งาน"))
                    self.con.execute("UPDATE assets SET proc_id=? WHERE id=?", (pid, aid))
            else:
                m = self.one("SELECT id FROM materials WHERE name=?", (ln["name"],))
                mid = m["id"] if m else self.save_material(dict(name=ln["name"], unit=ln["unit"] or "ชิ้น",
                                                                category_id=ln["category_id"]))
                mv = self.receive(mid, date, ln["qty"], ln["unit_price"], p["order_no"] or p["number"],
                                  p["vendor"], f"ตรวจรับ {p['number']}")
                self.con.execute("UPDATE moves SET proc_id=? WHERE id=?", (pid, mv))
            self.con.execute("UPDATE procurement_lines SET registered=1 WHERE id=?", (ln["id"],))
        self.con.commit()

    def pay(self, pid, amount=None, date=None, voucher_no="", note="", final=None) -> int:
        """เบิกจ่าย (จ่ายได้หลายงวด) — หักภาษี ณ ที่จ่ายและค่าปรับ."""
        p = self.procurement(pid)
        if p["status"] not in ("ก่อหนี้ผูกพัน", "ตรวจรับแล้ว"):
            raise ValueError("ต้องออกใบสั่ง/ทำสัญญาก่อนจึงเบิกจ่ายได้")
        total = p["contract_amount"] or p["amount"]
        done = self.paid(pid)
        amount = round(total - done, 2) if amount is None else float(amount)
        if amount <= 0 or done + amount > total + 0.004:
            raise ValueError(f"จำนวนเงินเกินยอดตามใบสั่ง/สัญญา (คงค้าง {total - done:,.2f} บาท)")
        taken = self.one("SELECT IFNULL(SUM(fine),0) AS s FROM payments WHERE proc_id=?", (pid,))["s"]
        fine = max(0.0, (p["fine"] or 0) - taken)
        tax = wht(amount, bool(p["vendor_vat"]), self.fnum("wht_rate", 1) / 100,
                  self.fnum("wht_min", WHT_MIN))
        net = round(amount - tax - fine, 2)
        mid = self.run("INSERT INTO payments(proc_id,date,amount,wht,fine,net,voucher_no,note) "
                       "VALUES(?,?,?,?,?,?,?,?)",
                       (pid, str(date or TD.today()), amount, tax, fine, net, voucher_no, note))
        if final or (final is None and done + amount >= total - 0.004):
            self.run("UPDATE procurements SET status='เบิกจ่ายแล้ว' WHERE id=?", (pid,))
            # paid without a separate inspection step: record what was received now
            self.register_lines(pid, p["inspect_date"] or str(date or TD.today()))
        return mid

    def cancel(self, pid, reason=""):
        if self.paid(pid) > 0:
            raise ValueError("รายการนี้เบิกจ่ายแล้ว ยกเลิกไม่ได้")
        self.run("UPDATE procurements SET status='ยกเลิก', cancel_reason=? WHERE id=?", (reason, pid))

    def delete_procurement(self, pid):
        if self.paid(pid) > 0:
            raise ValueError("รายการนี้เบิกจ่ายแล้ว ลบไม่ได้")
        self.con.execute("DELETE FROM procurement_lines WHERE proc_id=?", (pid,))
        self.run("DELETE FROM procurements WHERE id=?", (pid,))

    # -------------------------------------------------------- statistics
    def _events(self, start: _dt.date, end: _dt.date):
        """(date, kind, amount, proc) for requests, commitments and payments in [start, end]."""
        s, e = str(start), str(end)
        ev = []
        for p in self.q("SELECT p.*, b.category FROM procurements p LEFT JOIN budget_items b "
                        "ON b.id=p.budget_item_id WHERE p.status<>'ยกเลิก'"):
            if p["date_request"] and s <= p["date_request"] <= e:
                ev.append((p["date_request"], "request", p["amount"] or 0, p))
            if p["order_date"] and s <= p["order_date"] <= e:
                ev.append((p["order_date"], "commit", p["contract_amount"] or 0, p))
        for pay in self.q("SELECT pay.*, p.kind, p.method, b.category FROM payments pay "
                          "JOIN procurements p ON p.id=pay.proc_id "
                          "LEFT JOIN budget_items b ON b.id=p.budget_item_id "
                          "WHERE pay.date BETWEEN ? AND ?", (s, e)):
            ev.append((pay["date"], "paid", pay["amount"], pay))
        return ev

    def stats(self, mode, fy=None, year=None, month=None, fy_from=None, fy_to=None) -> list[dict]:
        """mode 'day' (year, month ค.ศ.), 'month' (fy), 'year' (fy_from..fy_to).

        Each bucket: label, count (requests), requested, committed, paid.
        """
        if mode == "day":
            start = _dt.date(year, month, 1)
            end = (_dt.date(year + (month == 12), month % 12 + 1, 1) - _dt.timedelta(days=1))
            keys = [start + _dt.timedelta(days=i) for i in range((end - start).days + 1)]
            label = {k: str(k.day) for k in keys}
            key = TD.parse
        elif mode == "month":
            start, end = TD.fiscal_range(fy)
            keys = [(start.year + (start.month + i - 1) // 12, (start.month + i - 1) % 12 + 1) for i in range(12)]
            label = {k: f"{TD.MONTHS_SHORT[k[1] - 1]} {str(k[0] + 543)[2:]}" for k in keys}
            key = (lambda d: (TD.parse(d).year, TD.parse(d).month))
        else:
            start, end = TD.fiscal_range(fy_from)[0], TD.fiscal_range(fy_to)[1]
            keys = list(range(fy_from, fy_to + 1))
            label = {k: str(k) for k in keys}
            key = TD.fiscal_year
        out = {k: dict(label=label[k], count=0, requested=0.0, committed=0.0, paid=0.0) for k in keys}
        for d, kind, amt, _ in self._events(start, end):
            k = key(d)
            if k not in out:
                continue
            if kind == "request":
                out[k]["count"] += 1
                out[k]["requested"] += amt
            elif kind == "commit":
                out[k]["committed"] += amt
            else:
                out[k]["paid"] += amt
        return [out[k] for k in keys]

    def breakdown(self, fy_from, fy_to, by="method") -> list[dict]:
        """Commitments of fiscal years fy_from..fy_to grouped by method / kind / category / vendor."""
        start, end = TD.fiscal_range(fy_from)[0], TD.fiscal_range(fy_to)[1]
        out: dict[str, dict] = {}
        for p in self.q("SELECT p.*, b.category FROM procurements p LEFT JOIN budget_items b "
                        "ON b.id=p.budget_item_id WHERE p.status<>'ยกเลิก' "
                        "AND p.date_request BETWEEN ? AND ?", (str(start), str(end))):
            k = p[by] or "-"
            t = out.setdefault(k, dict(label=k, count=0, amount=0.0, committed=0.0, paid=0.0))
            t["count"] += 1
            t["amount"] += p["amount"] or 0
            t["committed"] += p["contract_amount"] or 0
            t["paid"] += self.paid(p["id"])
        return sorted(out.values(), key=lambda x: -x["amount"])
