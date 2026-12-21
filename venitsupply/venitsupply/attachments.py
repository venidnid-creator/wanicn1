"""เอกสารแนบ — เก็บไว้อ้างอิงทุกฉบับ.

ทุกไฟล์ที่แนบเก็บสองที่: (1) ในไฟล์ข้อมูล .vsdb (คัดลอกไฟล์ข้อมูลไปเครื่องอื่นแล้วเอกสารไปด้วย)
(2) เป็นไฟล์ในโฟลเดอร์ «<ชื่อไฟล์ข้อมูล>_เอกสารแนบ» ข้างไฟล์ข้อมูล แยกโฟลเดอร์ตามเรื่อง เปิดดูด้วยโปรแกรมใดก็ได้
ฉบับเก่าไม่ลบทิ้งเมื่อแนบฉบับใหม่ (ลบได้เฉพาะเมื่อผู้ใช้สั่งลบเอง).
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from . import thaidate as TD

KINDS = ["จัดซื้อจัดจ้าง", "จ้างเหมาบริการ", "ครุภัณฑ์", "ประกาศอายุการใช้งาน", "ระเบียบ/หนังสือสั่งการ",
         "ข้อบัญญัติงบประมาณ", "อื่น ๆ"]
NOTICE_KIND = "ประกาศอายุการใช้งาน"

SQL = """
CREATE TABLE IF NOT EXISTS attachments(
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, ref_id INTEGER, title TEXT NOT NULL, doc_date TEXT,
  filename TEXT DEFAULT '', data BLOB, sha1 TEXT DEFAULT '', note TEXT DEFAULT '', added TEXT);
"""


def _safe(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", name).strip(" .") or "ไฟล์"


class AttachmentMixin:
    """Methods of :class:`venitsupply.db.Store`."""

    def _attach_init(self):
        self.con.executescript(SQL)
        self.con.commit()

    # ---------------------------------------------------------------- folder
    def attach_folder(self) -> Path | None:
        if not self.path or self.path == ":memory:":
            return None
        p = Path(self.path)
        return p.parent / f"{p.stem}_เอกสารแนบ"

    def _file_for(self, kind, aid, filename) -> Path | None:
        root = self.attach_folder()
        return root / _safe(kind) / f"{aid:04d}_{_safe(filename or 'ไฟล์')}" if root else None

    def _write_copy(self, kind, aid, filename, data) -> Path | None:
        f = self._file_for(kind, aid, filename)
        if f is None:
            return None
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            if not f.exists() or f.stat().st_size != len(data):
                f.write_bytes(data)
        except OSError:
            return None
        return f

    # ---------------------------------------------------------------- records
    def attach_file(self, kind, path_or_bytes, title="", doc_date=None, ref_id=None, filename="", note="") -> int:
        if isinstance(path_or_bytes, (bytes, bytearray)):
            data = bytes(path_or_bytes)
        else:
            data = Path(path_or_bytes).read_bytes()
            filename = filename or Path(path_or_bytes).name
        title = (title or Path(filename).stem or "เอกสาร").strip()
        aid = self.run("INSERT INTO attachments(kind,ref_id,title,doc_date,filename,data,sha1,note,added) "
                       "VALUES(?,?,?,?,?,?,?,?,?)",
                       (kind, ref_id, title, doc_date, filename, data, hashlib.sha1(data).hexdigest(), note,
                        str(TD.today())))
        self._write_copy(kind, aid, filename, data)
        return aid

    def attachments(self, kind=None, ref_id=None) -> list[dict]:
        """ทุกฉบับ (รวมประกาศกำหนดอายุการใช้งานที่แนบไว้) — ใหม่ก่อน."""
        out = []
        for r in self.q("SELECT id,kind,ref_id,title,doc_date,filename,note,added,length(data) AS size "
                        "FROM attachments"):
            out.append(dict(r, source="a", file=self._file_for(r["kind"], r["id"], r["filename"])))
        if hasattr(self, "notices"):
            for n in self.notices():
                out.append(dict(id=n["id"], kind=NOTICE_KIND, ref_id=None, title=n["title"], doc_date=n["notice_date"],
                                filename=n["filename"], note=n["note"], added=n["added"], size=n["size"],
                                source="n", file=self._file_for(NOTICE_KIND, n["id"], n["filename"])))
        if kind:
            out = [r for r in out if r["kind"] == kind]
        if ref_id is not None:
            out = [r for r in out if r["ref_id"] == ref_id]
        out.sort(key=lambda r: (r["added"] or "", r["doc_date"] or "", r["id"]), reverse=True)
        return out

    def attachment_data(self, source, aid) -> bytes:
        if source == "n":
            return self.notice_data(aid)
        r = self.one("SELECT data FROM attachments WHERE id=?", (aid,))
        return bytes(r["data"]) if r and r["data"] else b""

    def attachment_file(self, source, aid) -> Path | None:
        """ไฟล์ในโฟลเดอร์เอกสารแนบ (สร้างใหม่ถ้าถูกลบไป) — ใช้เปิดดู."""
        row = next((r for r in self.attachments() if r["source"] == source and r["id"] == aid), None)
        if row is None:
            return None
        return self._write_copy(row["kind"], aid, row["filename"], self.attachment_data(source, aid))

    def export_attachments(self) -> int:
        """เขียนทุกฉบับลงโฟลเดอร์เอกสารแนบ (ฉบับที่ยังไม่มีไฟล์)."""
        n = 0
        for r in self.attachments():
            if r["file"] is not None and not r["file"].exists():
                n += self.attachment_file(r["source"], r["id"]) is not None
        return n

    def delete_attachment(self, source, aid):
        row = next((r for r in self.attachments() if r["source"] == source and r["id"] == aid), None)
        if source == "n":
            self.delete_notice(aid)
        else:
            self.run("DELETE FROM attachments WHERE id=?", (aid,))
        if row and row["file"] is not None:
            try:
                row["file"].unlink(missing_ok=True)
            except OSError:
                pass
