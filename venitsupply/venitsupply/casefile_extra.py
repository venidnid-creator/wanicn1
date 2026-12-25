# SPDX-License-Identifier: GPL-3.0-or-later
"""เอกสารเพิ่มเติมของแฟ้มการจัดหา — จากชุดตัวอย่างงานจริงของเจ้าของ (25 ธ.ค. 2569):

* งานซ่อมบำรุงรักษา (ชุดที่ 1 จ้างซ่อมรถยนต์ส่วนกลาง): ขออนุญาตนำพัสดุเข้าตรวจเช็ค/ประเมินราคา · หนังสือถึง
  ศูนย์บริการ/อู่ · ใบแจ้งรายการซ่อมและประเมินราคา · ขออนุมัติในหลักการ พร้อมตารางเปรียบเทียบศูนย์บริการกับอู่
  (ระเบียบกระทรวงมหาดไทยว่าด้วยการใช้และรักษายานพาหนะของ อปท. พ.ศ. 2569 · ว 6384 · ว 2600)
* คณะกรรมการจัดทำ Spec/TOR และกำหนดราคากลาง (ชุดที่ 2–4): คำสั่งแต่งตั้ง · บันทึกขอเชิญประชุม · รายงานการประชุม
  · รายงานผลลงชื่อครบทุกคน
* การตรวจรับ (ชุดที่ 3, 6): คำสั่งแต่งตั้งคณะกรรมการตรวจรับ · หนังสือเชิญประชุม · รายงานการประชุม (ข้อ 175)
  · บันทึกรายงานผลการตรวจรับพัสดุ (ผู้ตรวจรับคนเดียวหรือคณะกรรมการ)
* บันทึกหลักฐานการต่อรองราคา (ชุดที่ 5)

ข้อความทั้งหมดเป็นค่าเริ่มต้นที่แก้ไขได้ในหน้าต่าง «ข้อมูลแฟ้ม…» และ «แก้ไขข้อความบันทึก…»."""
from __future__ import annotations

from . import thaidate as TD
from .hire_reports import DOTS, _e, _p, _thai_long, baht_text, memo
from .reports import Report, money

TOR_MODES = [("ผู้จัดทำ", "ผู้จัดทำคนเดียว (บันทึกมอบหมาย)"), ("คณะกรรมการ", "คณะกรรมการ (คำสั่งแต่งตั้ง · ประชุม)")]
ROLES3 = ("ประธานกรรมการ", "กรรมการ", "กรรมการ")

# ตารางเปรียบเทียบศูนย์บริการมาตรฐานกับอู่ซ่อมทั่วไป (ตัวอย่างของเจ้าของ — แก้ไขได้): หัวข้อ|ศูนย์บริการ|อู่
COMPARE_DEFAULT = "\n".join([
    "1. ความคุ้มค่า (Value for Money)|ข้อดี: ได้รับอะไหล่แท้ตรงตามรุ่น ช่างผ่านการฝึกอบรมจากผู้ผลิต มีเครื่องมือ"
    "ตรวจวิเคราะห์เฉพาะทาง ลดความเสี่ยงจากการซ่อมไม่ตรงจุด · ข้อเสีย: ค่าแรงและราคาอะไหล่สูงกว่าตามโครงสร้างราคา"
    "ของผู้ผลิต|ข้อดี: ค่าบริการและราคาอะไหล่ต่ำกว่า มีทางเลือกอะไหล่ทดแทนคุณภาพเทียบเท่า (OEM) ช่วยประหยัด"
    "งบประมาณ · ข้อเสีย: ความเสี่ยงเรื่องมาตรฐานอะไหล่หากไม่มีการควบคุมที่ดี",
    "2. ความรวดเร็ว (Speed & Efficiency)|ข้อดี: มีระบบนัดหมาย ขั้นตอนชัดเจน มีคลังอะไหล่สำรอง · ข้อเสีย: ช่วงที่มี"
    "ผู้ใช้บริการหนาแน่นหรือรออนุมัติเคลมอาจใช้เวลานาน|ข้อดี: ยืดหยุ่นเวลาได้ อนุมัติงานซ่อมได้ทันที เหมาะกับงาน"
    "เร่งด่วน อยู่ในพื้นที่ใกล้เคียง · ข้อเสีย: อะไหล่เฉพาะรุ่นที่ไม่มีในสต็อกอาจต้องรอจัดหา",
    "3. การรับประกัน (Warranty & Security)|ข้อดี: รับประกันงานซ่อมและอะไหล่อย่างเป็นระบบ ตรวจสอบประวัติการซ่อม"
    "ย้อนหลังได้ · ข้อเสีย: เงื่อนไขการรับประกันเข้มงวด|ข้อดี: รับประกันงานซ่อมตามข้อตกลงร่วมกัน · ข้อเสีย: ขอบเขต"
    "การรับประกันจำกัดเฉพาะตามข้อตกลง ขึ้นอยู่กับความน่าเชื่อถือของอู่",
])

INSPECT_DUTIES_175 = [
    "(1) ตรวจรับพัสดุ ณ ที่ทำการของผู้ใช้พัสดุนั้น หรือสถานที่ซึ่งกำหนดไว้ในสัญญาหรือข้อตกลง",
    "(2) ตรวจรับพัสดุให้ถูกต้องครบถ้วนตามหลักฐานที่ตกลงกันไว้",
    "(3) ให้ตรวจรับพัสดุในวันที่ผู้ขายหรือผู้รับจ้างนำพัสดุมาส่ง และให้ดำเนินการให้เสร็จสิ้นโดยเร็วที่สุด",
    "(4) เมื่อตรวจถูกต้องครบถ้วนแล้ว ให้รับพัสดุไว้ แล้วมอบแก่เจ้าหน้าที่พร้อมกับทำใบตรวจรับโดยลงชื่อไว้เป็นหลักฐาน"
    "อย่างน้อย 2 ฉบับ และรายงานให้หัวหน้าหน่วยงานของรัฐทราบ",
    "(5) กรณีส่งมอบถูกต้องแต่ไม่ครบจำนวน หรือครบจำนวนแต่ไม่ถูกต้องทั้งหมด ให้ตรวจรับไว้เฉพาะจำนวนที่ถูกต้อง "
    "และรายงานหัวหน้าหน่วยงานของรัฐผ่านหัวหน้าเจ้าหน้าที่ เพื่อแจ้งผู้ขายหรือผู้รับจ้างทราบภายใน 3 วันทำการ",
    "(6) พัสดุที่ประกอบกันเป็นชุดหรือหน่วย ถ้าขาดส่วนประกอบจนใช้การไม่ได้โดยสมบูรณ์ ให้ถือว่ายังมิได้ส่งมอบ",
    "(7) ถ้ากรรมการตรวจรับพัสดุบางคนไม่ยอมรับพัสดุ โดยทำความเห็นแย้งไว้ ให้เสนอหัวหน้าหน่วยงานของรัฐพิจารณาสั่งการ",
]


# ------------------------------------------------------------------ ค่าเริ่มต้น / ตัวช่วย
def is_repair(c) -> bool:
    text = f"{c.verb}{c.title} {c.p['reason'] or ''}"
    return c.verb == "จ้าง" and any(w in text for w in ("ซ่อม", "บำรุงรักษา"))


def is_vehicle(c) -> bool:
    text = f"{c.title} {c.value('veh_desc') if hasattr(c, '_d') else ''}"
    return any(w in text for w in ("รถยนต์", "รถจักรยานยนต์", "ยานพาหนะ", "รถบรรทุก", "รถกระเช้า", "รถขยะ"))


def members(text) -> list[tuple[str, str, str]]:
    """«ชื่อ|ตำแหน่ง|หน้าที่» → [(ชื่อ, ตำแหน่ง, หน้าที่)] — หน้าที่ว่าง = ประธานกรรมการ/กรรมการ ตามลำดับ."""
    out = []
    for i, line in enumerate(x for x in (text or "").splitlines() if x.strip()):
        a = (line.split("|") + ["", "", ""])[:3]
        role = a[2].strip() or ("ประธานกรรมการ" if i == 0 else "กรรมการ")
        out.append((a[0].strip(), a[1].strip(), role))
    return out


def extra_defaults(c) -> dict:
    """ค่าเริ่มต้นของช่องเพิ่มเติม (รวมเข้า ``ProcCase.defaults``)."""
    p, s = c.p, c.s
    from .procurement import parse_members
    insp = parse_members(p["committee_members"]) if "committee_members" in p.keys() else []
    tor = c.get("tor_by", p["preparer"] if "preparer" in p.keys() else "")
    d = {
        "tor_mode": "ผู้จัดทำ",
        "tor_members": f"{tor}|{c.get('tor_by_pos', p['preparer_pos'] if 'preparer_pos' in p.keys() else '')}|ประธานกรรมการ"
        if tor else "",
        "tor_order_no": "", "tor_order_date": "", "tor_meet_no": "", "tor_meet_date": "",
        "tor_meet_on": "", "tor_meet_time": "10.00 น.", "tor_meet_place": f"ห้องประชุม{c.top_name or c.org}",
        "insp_order_no": "", "insp_order_date": "",
        "insp_deliver_date": p["inspect_date"] or "", "insp_meet_no": "", "insp_meet_date": "",
        "insp_meet_on": p["inspect_date"] or "", "insp_meet_time": "10.00 น.",
        "insp_meet_place": f"ห้องประชุม{c.top_name or c.org}",
        "insp_report_no": "", "insp_report_date": p["inspect_date"] or "",
        "insp_result": "ถูกต้องครบถ้วนตามใบสั่ง/สัญญาทุกประการ",
        "nego_date": "", "nego_result": "ยืนราคาเดิม", "nego_price": "",
        "vendor_addr": "", "vendor_taxid": "", "prev_contract": "", "item_specs": "",
        # งานซ่อม
        "veh_asset": "", "veh_desc": "", "veh_keeper": "", "veh_keeper_pos": "", "veh_years": "", "veh_km": "",
        "veh_issue": "ถึงกำหนดระยะเวลาตรวจเช็คและเปลี่ยนถ่ายน้ำมันเครื่อง ยางรถยนต์ และอะไหล่ที่เสื่อมสภาพตามอายุ"
                     "การใช้งาน และตรวจเช็คอะไหล่ต่าง ๆ ที่อาจเกิดการชำรุดเสียหาย",
        "garage": p["vendor"] or "", "garage_addr": "", "check_date": "",
        "pre1_no": "", "pre1_date": "", "pre2_no": "", "pre2_date": "",
        "est_by": "", "est_date": "", "pr_no": "", "pr_date": "",
        "compare": COMPARE_DEFAULT,
        "pr_choice": "อู่/บริษัท",
    }
    if len(insp) > 1:
        d["insp_members"] = "\n".join("|".join(m) for m in insp)
    else:
        d["insp_members"] = ""
    a = _asset_of(c)
    if a is not None:                              # เชื่อมกับทะเบียนครุภัณฑ์ (เจ้าของ: ทุกเมนูต้องเชื่อมโยงกัน)
        acq = TD.parse(a["acquire_date"])
        d["veh_desc"] = f"{a['name']}{' ' + a['brand'] if a['brand'] else ''} หมายเลขครุภัณฑ์ {a['number']}"
        d["veh_keeper"] = a["custodian"] or ""
        if acq:
            d["veh_years"] = str(max(0, (TD.today() - acq).days // 365))
    return d


def _asset_of(c):
    num = (c.info.get("veh_asset") or "").strip()
    if not num:
        return None
    r = c.s.one("SELECT a.*, p.name AS custodian FROM assets a LEFT JOIN people p ON p.id=a.custodian_id "
                "WHERE a.number=?", (num,))
    return r


def _sig(role, name, pos):
    return (f"<p align=center style='margin:6px 0'>(ลงชื่อ)........................................{_e(role)}"
            f"<br>( {_e(name) or DOTS} )<br>{_e(pos)}</p>")


def _sig_grid(ms):
    """ลายมือชื่อคณะกรรมการ: ประธานบนสุดกลาง แล้วกรรมการทีละ 2 คน."""
    if not ms:
        return _sig("", "", "")
    out = [_sig(ms[0][2], ms[0][0], ms[0][1])]
    rest = ms[1:]
    for i in range(0, len(rest), 2):
        cells = "".join(f"<td width='50%' align=center>{_sig(m[2], m[0], m[1])}</td>" for m in rest[i:i + 2])
        out.append(f"<table width='100%'><tr>{cells}</tr></table>")
    return "".join(out)


def _doc(store, title, head, body) -> Report:
    r = Report(store, title, "")
    r.head_html = head
    r.before = body
    r.signers = []
    return r


def _order_head(c, no, date, subject):
    return (f"<p align=center style='font-size:20pt'><b>คำสั่ง{_e(c.org)}</b></p>"
            f"<p align=center style='margin:0'>ที่ {_e(no or '........')}/{_e(_be_year(date))}</p>"
            f"<p align=center style='margin:0'>เรื่อง {_e(subject)}</p>"
            "<p align=center>-------------------------------</p>")


def _be_year(date):
    d = TD.parse(date) or TD.today()
    return str(d.year + 543)


def _ms_lines(ms):
    return [f"{i}. {_e(n) or DOTS} ตำแหน่ง {_e(p) or DOTS} {_e(r)}" for i, (n, p, r) in enumerate(ms, 1)]


def _head_signer(c):
    st = c.s.settings()
    return st.get("head") or "", st.get("head_pos") or c.boss()


# ------------------------------------------------------------------ คณะกรรมการจัดทำ Spec/TOR และราคากลาง
def tor_committee(c):
    return c.value("tor_mode") == "คณะกรรมการ"


def tor_members(c):
    return members(c.value("tor_members")) or [(c.value("tor_by"), c.value("tor_by_pos"), "ประธานกรรมการ")]


def committee_name(c):
    return (f"คณะกรรมการจัดทำ{'รายละเอียดคุณลักษณะเฉพาะของพัสดุ' if c.spec else 'ร่างขอบเขตของงาน'}และกำหนดราคากลาง")


def tor_order(store, pid) -> Report:
    """คำสั่งแต่งตั้งคณะกรรมการจัดทำรายละเอียดคุณลักษณะเฉพาะ/ร่างขอบเขตของงาน และกำหนดราคากลาง."""
    from .casefile import ProcCase
    c = ProcCase(store, pid)
    ms = tor_members(c)
    what = "รายละเอียดคุณลักษณะเฉพาะของพัสดุ" if c.spec else "ร่างขอบเขตของงาน (TOR)"
    subj = f"แต่งตั้ง{committee_name(c)} สำหรับการ{c.verb}{c.title} โดย{c.p['method'] or 'วิธีเฉพาะเจาะจง'}"
    date = c.value("tor_order_date") or c.value("doc1_date")
    head = _order_head(c, c.value("tor_order_no"), date, subj)
    body = [_p(f"ด้วย{_e(c.top_name + ' ') if c.top_name else ''}{_e(c.org)} มีความประสงค์จะดำเนินการ{_e(c.verb)}{_e(c.title)} "
               f"โดย{_e(c.p['method'] or 'วิธีเฉพาะเจาะจง')}"),
            _p("เพื่อให้การดำเนินการดังกล่าวเป็นไปด้วยความเรียบร้อย จึงอาศัยอำนาจตามพระราชบัญญัติการจัดซื้อจัดจ้างและ"
               "การบริหารพัสดุภาครัฐ พ.ศ. 2560 มาตรา 4 มาตรา 8 และระเบียบกระทรวงการคลังว่าด้วยการจัดซื้อจัดจ้างและ"
               "การบริหารพัสดุภาครัฐ พ.ศ. 2560 ข้อ 21 แต่งตั้งบุคคลดังต่อไปนี้เป็น" + _e(committee_name(c)))]
    body += [f"<p style='margin:0 0 0 4em'>{x}</p>" for x in _ms_lines(ms)]
    body += [_p("โดยมีอำนาจและหน้าที่ ดังนี้"),
             _p(f"1. จัดทำ{what} สำหรับการ{_e(c.verb)}{_e(c.title)} พร้อมทั้งกำหนดหลักเกณฑ์การพิจารณาคัดเลือกข้อเสนอ "
                f"แล้วรายงานให้{_e(c.boss())} พิจารณาให้ความเห็นชอบ"),
             _p(f"2. เมื่อ{_e(c.boss())} เห็นชอบกับ{what}แล้ว ให้คณะกรรมการฯ ดำเนินการกำหนดราคากลาง ตามหนังสือกรมบัญชีกลาง "
                "ด่วนที่สุด ที่ กค 0433.2/ว 206 ลงวันที่ 1 พฤษภาคม 2562 แล้วรายงานผลให้ทราบ"),
             _p(f"ทั้งนี้ ตั้งแต่วันที่ {_e(_thai_long(date).replace('เดือน ', ''))} เป็นต้นไป"),
             f"<p align=center>สั่ง ณ วันที่ {_e(_thai_long(date).replace('เดือน ', ''))}</p>",
             _sig("", *_head_signer(c))]
    return _doc(store, "คำสั่งแต่งตั้งคณะกรรมการ", head, "".join(body))


def _meet_memo(store, c, no, date, subject, order_ref, ms, on, time, place, what):
    head_m = ms[0] if ms else ("", "", "ประธานกรรมการ")
    secs = [("", [f"ตาม{order_ref} เรื่อง {subject.replace('ขอเชิญประชุม', 'แต่งตั้ง')}",
                  f"เพื่อให้เป็นไปตามพระราชบัญญัติการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560 และระเบียบ"
                  f"กระทรวงการคลังว่าด้วยการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560 จึงขอเชิญประชุม{what} "
                  f"ในวันที่ {_thai_long(on) if on else DOTS} เวลา {time or DOTS} ณ {place or DOTS}"])]
    r = memo(store, c.did, no, date, subject, secs, (head_m[2], head_m[0], head_m[1]), [],
             closing="จึงเรียนมาเพื่อโปรดทราบ")
    r.memo_parts["to"] = what
    from .hire_reports import render_memo
    r = render_memo(store, r.memo_parts)
    ack = "".join(f"<p style='margin:0'>{i}. {_e(n)} ตำแหน่ง {_e(p)} ลงชื่อ............................รับทราบ</p>"
                  for i, (n, p, _) in enumerate(ms[1:], 1))
    r.before += "<p><b>คณะกรรมการลงนามรับทราบ</b></p>" + ack
    r.division_id = c.did
    return r


def tor_meeting_invite(store, pid) -> Report:
    from .casefile import ProcCase
    c = ProcCase(store, pid)
    ms = tor_members(c)
    subj = f"ขอเชิญประชุม{committee_name(c)} สำหรับการ{c.verb}{c.title}"
    ref = f"คำสั่ง{c.org} ที่ {c.value('tor_order_no') or '....'}/{_be_year(c.value('tor_order_date'))} " \
          f"ลงวันที่ {_thai_long(c.value('tor_order_date')) if c.value('tor_order_date') else DOTS}"
    return _meet_memo(store, c, c.value("tor_meet_no"), c.value("tor_meet_date") or c.value("tor_meet_on"), subj,
                      ref, ms, c.value("tor_meet_on"), c.value("tor_meet_time"), c.value("tor_meet_place"),
                      committee_name(c))


def _minutes(store, c, title, sub, on, time, place, ms, agenda3, agenda4, resolution):
    head = (f"<p align=center style='font-size:18pt'><b>{_e(title)}</b></p>"
            f"<p align=center style='margin:0'>{_e(sub)}</p>"
            f"<p align=center style='margin:0'>ครั้งที่ 1/{_e(_be_year(on))}</p>"
            f"<p align=center style='margin:0'>วันที่ {_e(_thai_long(on).replace('เดือน ', '') if on else DOTS)} "
            f"เวลา {_e(time or DOTS)}</p>"
            f"<p align=center style='margin:0'>ณ {_e(place or DOTS)}</p><p align=center>-------------------------</p>")
    sec = (ms[-1][0] if len(ms) > 1 else (ms[0][0] if ms else ""))
    body = ["<p><b>ผู้มาประชุม</b></p>"] + [f"<p style='margin:0 0 0 3em'>{x}</p>" for x in _ms_lines(ms)]
    body += ["<p><b>ผู้ไม่มาประชุม</b> - ไม่มี -</p>", f"<p><b>เริ่มประชุมเวลา</b> {_e(time or DOTS)}</p>",
             _p(f"เมื่อที่ประชุมพร้อมแล้ว {_e(ms[0][0] if ms else DOTS)} ในฐานะประธานกรรมการ ขอเปิดการประชุมตามระเบียบวาระ "
                f"และมอบหมายให้ {_e(sec or DOTS)} เป็นผู้จดรายงานการประชุม"),
             "<p><b>ระเบียบวาระที่ 1 เรื่องที่ประธานแจ้งให้ที่ประชุมทราบ</b></p>", _p("- ไม่มี -"),
             "<p><b>ระเบียบวาระที่ 2 เรื่องรับรองรายงานการประชุมครั้งที่ผ่านมา</b></p>", _p("- ไม่มี -"),
             "<p><b>ระเบียบวาระที่ 3 เรื่องเพื่อทราบ</b></p>"] + [_p(_e(x)) for x in agenda3] + [
             "<p><b>มติที่ประชุม</b> รับทราบ</p>", "<p><b>ระเบียบวาระที่ 4 เรื่องเพื่อพิจารณา</b></p>"] + [
             _p(_e(x)) for x in agenda4] + [
             f"<p><b>มติที่ประชุม</b> {_e(resolution)}</p>", "<p><b>ระเบียบวาระที่ 5 เรื่องอื่น ๆ</b></p>", _p("- ไม่มี -"),
             "<p><b>ปิดประชุมเวลา</b> ........ น.</p>",
             _sig("ผู้จดรายงานการประชุม", sec, ms[-1][1] if ms else ""),
             _sig("ผู้ตรวจรายงานการประชุม (ประธานกรรมการ)", ms[0][0] if ms else "", ms[0][1] if ms else "")]
    return _doc(store, title, head, "".join(body))


def tor_minutes(store, pid) -> Report:
    from .casefile import ProcCase
    c = ProcCase(store, pid)
    ms = tor_members(c)
    what = "รายละเอียดคุณลักษณะเฉพาะของพัสดุ" if c.spec else "ร่างขอบเขตของงาน (TOR)"
    a3 = [f"ตามคำสั่ง{c.org} ที่ {c.value('tor_order_no') or '....'}/{_be_year(c.value('tor_order_date'))} "
          f"ได้แต่งตั้ง{committee_name(c)} สำหรับการ{c.verb}{c.title} ให้มีหน้าที่จัดทำ{what} กำหนดหลักเกณฑ์การพิจารณา"
          "คัดเลือกข้อเสนอ และกำหนดราคากลาง ตามระเบียบกระทรวงการคลังฯ ข้อ 21 และหนังสือ ว 206"]
    a4 = [f"ที่ประชุมร่วมกันพิจารณาจัดทำ{what} จำนวน {max(1, len(c.lines))} รายการ ตามความต้องการใช้งานของ"
          f"{c.top_name or c.org} โดยคำนึงถึงหลักความคุ้มค่า โปร่งใส และตรวจสอบได้ พร้อมกำหนดหลักเกณฑ์การพิจารณา"
          f"คัดเลือกข้อเสนอโดยใช้เกณฑ์ราคา และกำหนดราคากลางจากการสืบราคาจากท้องตลาด เป็นเงิน {money(c.median())} บาท "
          f"({baht_text(c.median())})"]
    return _minutes(store, c, "รายงานการประชุม", f"{committee_name(c)} สำหรับการ{c.verb}{c.title}",
                    c.value("tor_meet_on"), c.value("tor_meet_time"), c.value("tor_meet_place"), ms, a3, a4,
                    f"เห็นชอบ{what}และราคากลางตามที่เสนอ และให้รายงานผลต่อ{c.boss()}")


def committee_signers_html(c):
    return _sig_grid(tor_members(c))


def sign_as_committee(r, ms):
    """แทนลายมือชื่อผู้เสนอของบันทึกด้วยลายมือชื่อคณะกรรมการทุกคน."""
    i = r.before.find("<p align=center><br>(ลงชื่อ)")
    if i < 0:
        return r
    j = r.before.find("</p>", i) + 4
    r.before = r.before[:i] + _sig_grid(ms) + r.before[j:]
    return r


# ------------------------------------------------------------------ การตรวจรับ
def insp_members(c):
    ms = members(c.value("insp_members"))
    return ms or [(c.value("inspector"), c.value("inspector_pos"), "ผู้ตรวจรับพัสดุ")]


def insp_committee(c):
    return len(members(c.value("insp_members"))) > 1


def _order_ref(c):
    return (f"บันทึกข้อความ {c.ref(1)}" if not insp_committee(c) else
            f"คำสั่ง{c.org} ที่ {c.value('insp_order_no') or '....'}/{_be_year(c.value('insp_order_date'))} "
            f"ลงวันที่ {_thai_long(c.value('insp_order_date')) if c.value('insp_order_date') else DOTS}")


def insp_order(store, pid) -> Report:
    from .casefile import ProcCase
    c = ProcCase(store, pid)
    ms = insp_members(c)
    date = c.value("insp_order_date") or c.p["order_date"] or c.value("doc1_date")
    subj = f"แต่งตั้งคณะกรรมการตรวจรับพัสดุ สำหรับการ{c.verb}{c.title}"
    body = [_p(f"ด้วย{_e(c.org)} ได้ดำเนินการ{_e(c.verb)}{_e(c.title)} โดย{_e(c.p['method'] or 'วิธีเฉพาะเจาะจง')}"),
            _p("เพื่อให้การตรวจรับพัสดุเป็นไปด้วยความเรียบร้อย อาศัยอำนาจตามระเบียบกระทรวงการคลังว่าด้วยการจัดซื้อจัดจ้าง"
               "และการบริหารพัสดุภาครัฐ พ.ศ. 2560 ข้อ 25 และข้อ 175 จึงแต่งตั้งคณะกรรมการตรวจรับพัสดุ ดังนี้")]
    body += [f"<p style='margin:0 0 0 4em'>{x}</p>" for x in _ms_lines(ms)]
    body += [_p("โดยให้มีอำนาจหน้าที่ตามระเบียบฯ ข้อ 175 และให้ดำเนินการตรวจรับให้แล้วเสร็จภายใน 5 วันทำการ "
                "นับถัดจากวันที่ได้รับแจ้งการส่งมอบ"),
             f"<p align=center>สั่ง ณ วันที่ {_e(_thai_long(date).replace('เดือน ', ''))}</p>",
             _sig("", *_head_signer(c))]
    return _doc(store, "คำสั่งแต่งตั้งคณะกรรมการตรวจรับพัสดุ",
                _order_head(c, c.value("insp_order_no"), date, subj), "".join(body))


def insp_meeting_invite(store, pid) -> Report:
    from .casefile import ProcCase
    c = ProcCase(store, pid)
    ms = insp_members(c)
    subj = f"ขอเชิญประชุมคณะกรรมการตรวจรับพัสดุ สำหรับการ{c.verb}{c.title}"
    return _meet_memo(store, c, c.value("insp_meet_no"), c.value("insp_meet_date") or c.value("insp_meet_on"), subj,
                      _order_ref(c), ms, c.value("insp_meet_on"), c.value("insp_meet_time"), c.value("insp_meet_place"),
                      "คณะกรรมการตรวจรับพัสดุ")


def insp_minutes(store, pid) -> Report:
    from .casefile import ProcCase
    c = ProcCase(store, pid)
    ms = insp_members(c)
    p = c.p
    a3 = [f"ตาม{_order_ref(c)} ได้แต่งตั้งคณะกรรมการตรวจรับพัสดุ สำหรับการ{c.verb}{c.title} "
          "ซึ่งมีหน้าที่ตามระเบียบกระทรวงการคลังว่าด้วยการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560 ข้อ 175 ดังนี้"
          ] + INSPECT_DUTIES_175 + ["ให้คณะกรรมการฯ ดำเนินการให้แล้วเสร็จภายใน 5 วันทำการ นับถัดจากวันที่ได้รับแจ้งการส่งมอบ"]
    deliver = c.value("insp_deliver_date")
    a4 = [f"ขอให้คณะกรรมการตรวจรับพัสดุร่วมกันพิจารณาตรวจรับ{c.title} ตามใบสั่ง{c.verb}/สัญญาเลขที่ "
          f"{p['order_no'] or DOTS} ลงวันที่ {_thai_long(p['order_date']) if p['order_date'] else DOTS} "
          f"ซึ่ง{p['vendor'] or c.seller} ได้ส่งมอบเมื่อวันที่ {_thai_long(deliver) if deliver else DOTS}",
          f"คณะกรรมการได้ร่วมกันตรวจรับแล้ว ปรากฏว่า{c.value('insp_result')}"]
    return _minutes(store, c, "บันทึกรายงานการประชุม", f"คณะกรรมการตรวจรับพัสดุ สำหรับการ{c.verb}{c.title}",
                    c.value("insp_meet_on"), c.value("insp_meet_time"), c.value("insp_meet_place"), ms, a3, a4,
                    "ตรวจรับพัสดุไว้ และให้รายงานผลการตรวจรับต่อหัวหน้าหน่วยงานของรัฐ")


def insp_report_memo(store, pid) -> Report:
    """บันทึกรายงานผลการตรวจรับพัสดุ (ซื้อ จ้าง เช่า) — ผู้ตรวจรับคนเดียวหรือคณะกรรมการลงชื่อครบ."""
    from .casefile import ProcCase
    c = ProcCase(store, pid)
    ms = insp_members(c)
    p = c.p
    total = float(p["contract_amount"] or p["amount"] or 0)
    deliver = c.value("insp_deliver_date")
    who = "คณะกรรมการตรวจรับพัสดุ" if insp_committee(c) else "ผู้ตรวจรับพัสดุ"
    secs = [("1. เรื่องเดิม", [f"1.1 ตาม{_order_ref(c)} ได้{'แต่งตั้ง' if insp_committee(c) else 'มอบหมาย'}{who} "
                               f"สำหรับการ{c.verb}{c.title} ดังนี้"] + [x for x in _ms_lines(ms)] +
             [f"1.2 {c.org} ได้{c.verb}{c.title} ตามใบสั่ง{c.verb}/สัญญาเลขที่ {p['order_no'] or DOTS} ลงวันที่ "
              f"{_thai_long(p['order_date']) if p['order_date'] else DOTS} กับ{p['vendor'] or DOTS} "
              f"เป็นเงิน {money(total)} บาท ({baht_text(total)})"]),
            ("2. ข้อเท็จจริง", [f"2.1 {p['vendor'] or c.seller} ได้ส่งมอบพัสดุเมื่อวันที่ "
                               f"{_thai_long(deliver) if deliver else DOTS}",
                               f"2.2 {who}ได้ตรวจรับพัสดุแล้ว เมื่อวันที่ "
                               f"{_thai_long(p['inspect_date']) if p['inspect_date'] else DOTS} ปรากฏว่า"
                               f"{c.value('insp_result')}"]),
            ("3. ระเบียบกฎหมาย", ["ระเบียบกระทรวงการคลังว่าด้วยการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560 "
                                 "หมวด 6 การบริหารสัญญาและการตรวจรับพัสดุ ข้อ 175"]),
            ("4. ข้อพิจารณา", [f"{who}ได้ดำเนินการตรวจรับพัสดุเรียบร้อยแล้ว ปรากฏว่า{c.value('insp_result')} "
                               "จึงรายงานผลการตรวจรับพัสดุให้ทราบ และเห็นควรเบิกจ่ายเงินให้แก่"
                               f"{p['vendor'] or c.seller}ต่อไป"])]
    _, rest = c.route()
    r = memo(store, c.did, c.value("insp_report_no"), c.value("insp_report_date") or p["inspect_date"],
             f"รายงานผลการตรวจรับพัสดุ {c.verb}{c.title}", secs, ("", "", ""), rest,
             closing="จึงเรียนมาเพื่อโปรดทราบและพิจารณา", order_text="อนุมัติตามที่เสนอ")
    r.memo_parts["sender"] = ["", "", ""]
    from .hire_reports import render_memo
    r = render_memo(store, r.memo_parts)
    sign_as_committee(r, ms)
    r.division_id = c.did
    return r


# ------------------------------------------------------------------ ต่อรองราคา
def negotiation(store, pid) -> Report:
    from .casefile import ProcCase
    c = ProcCase(store, pid)
    p, st = c.p, c.s.settings()
    offer = float(p["amount"] or 0)
    head = (f"<p align=center style='font-size:18pt'><b>บันทึกหลักฐานการต่อรองราคา</b></p>"
            f"<p align=right style='margin:0'>{_e(c.org)}<br>{_e(st.get('org_address') or '')}</p>"
            f"<p align=right>วันที่ {_e(_thai_long(c.value('nego_date')).replace('เดือน ', '') if c.value('nego_date') else DOTS)}</p>")
    lower = c.value("nego_result") != "ยืนราคาเดิม"
    price = float(c.value("nego_price") or 0)
    body = [_p(f"ตามที่ {_e(p['vendor'] or DOTS)} ที่อยู่ {_e(c.value('vendor_addr') or DOTS)} "
               f"เลขประจำตัวผู้เสียภาษี/เลขบัตรประชาชน {_e(c.value('vendor_taxid') or DOTS)} ได้เสนอราคา"
               f"{_e(c.verb)}{_e(c.title)} เป็นเงิน {money(offer)} บาท ({_e(baht_text(offer))})"),
            _p("เจ้าหน้าที่ได้ต่อรองราคากับผู้เสนอรายนี้แล้ว ปรากฏว่า"),
            f"<p style='margin:0 0 0 4em'>{'☐' if lower else '☑'} ขอยืนราคาเดิม</p>",
            f"<p style='margin:0 0 0 4em'>{'☑' if lower else '☐'} ยินยอมลดราคาลง คงเหลือ "
            f"{money(price) if lower and price else DOTS} บาท ({_e(baht_text(price)) if lower and price else DOTS})</p>",
            _p("ทั้งนี้ ข้อเสนออื่นผู้เสนอราคายังคงให้ถือตามใบเสนอราคาที่กล่าวข้างต้น พร้อมกันนี้จึงให้ผู้เสนอราคาลงชื่อไว้"
               "เป็นหลักฐาน"),
            _sig("ผู้เสนอราคา", p["vendor"] or "", ""),
            _sig("เจ้าหน้าที่", st.get("officer") or "", st.get("officer_pos") or "")]
    _, rest = c.route()
    for role, name, pos in rest:
        if role == "ความเห็นเจ้าหน้าที่":
            continue
        body.append(f"<p style='margin:0'>☐ {'อนุมัติ' if role.startswith('คำสั่ง') else 'ควรพิจารณาอนุมัติ'}</p>"
                    + _sig("", name, pos))
    return _doc(store, "บันทึกหลักฐานการต่อรองราคา", head, "".join(body))


# ------------------------------------------------------------------ งานซ่อมบำรุงรักษา (ชุดที่ 1)
def _veh(c):
    return c.value("veh_desc") or c.title


def repair_check_memo(store, pid) -> Report:
    """ขออนุญาตนำพัสดุ (รถยนต์ส่วนกลาง) เข้ารับบริการตรวจเช็คและประเมินราคาค่าซ่อมบำรุง."""
    from .casefile import ProcCase
    c = ProcCase(store, pid)
    keeper = c.value("veh_keeper")
    secs = [("", [f"ด้วย {c.top_name or c.org} ได้รับแจ้งจาก{keeper or DOTS} ตำแหน่ง{c.value('veh_keeper_pos') or DOTS} "
                  f"ผู้รับผิดชอบดูแล{_veh(c)} ว่า{c.value('veh_issue')} เพื่อให้อยู่ในสภาพพร้อมใช้งานและปลอดภัยสำหรับ"
                  "เจ้าหน้าที่ผู้ปฏิบัติงานที่ต้องเดินทางไปปฏิบัติราชการ",
                  f"ในการนี้ จึงขออนุญาตนำ{_veh(c)} เข้าตรวจเช็คและประเมินราคาที่ {c.value('garage') or DOTS} "
                  "เพื่อบำรุงรักษาและซ่อมแซมให้สามารถใช้งานได้อย่างมีประสิทธิภาพ และเพื่อตรวจสอบสภาพความชำรุดบกพร่อง "
                  f"ในวันที่ {_thai_long(c.value('check_date')).replace('เดือน ', '') if c.value('check_date') else DOTS}"])]
    sender, rest = c.route()
    r = memo(store, c.did, c.value("pre1_no"), c.value("pre1_date"),
             f"ขออนุญาตนำ{_veh(c).split(' หมายเลข')[0]}เข้ารับบริการตรวจเช็คและประเมินราคาค่าซ่อมบำรุง",
             secs, sender, rest, closing="จึงเรียนมาเพื่อโปรดพิจารณาอนุมัติ", order_text="อนุมัติ")
    r.division_id = c.did
    return r


def repair_letter(store, pid) -> Report:
    """หนังสือภายนอกถึงศูนย์บริการ/อู่ ขอนำพัสดุเข้าตรวจสภาพและประเมินราคาค่าซ่อมแซม."""
    from .casefile import ProcCase
    c = ProcCase(store, pid)
    st = c.s.settings()
    pre = st.get("doc_prefix") or ""
    date = c.value("pre2_date") or c.value("pre1_date")
    head = (f"<table width='100%'><tr><td>ที่ {_e(pre)}{'/' if pre else ''}{_e(c.value('pre2_no') or '')}</td>"
            f"<td align=right>{_e(c.org)}<br>{_e(st.get('org_address') or '')}</td></tr></table>"
            f"<p align=center>{_e(_thai_long(date).replace('เดือน ', '') if date else DOTS)}</p>"
            f"<p style='margin:0'><b>เรื่อง</b> ขอนำ{_e(_veh(c))} เข้าตรวจสภาพและประเมินราคาค่าซ่อมแซม</p>"
            f"<p><b>เรียน</b> กรรมการผู้จัดการ {_e(c.value('garage') or DOTS)}</p>")
    body = [_p(f"ด้วย {_e(c.org)} มีความประสงค์นำ{_e(_veh(c))} เข้าตรวจสภาพ เนื่องจาก{_e(c.value('veh_issue'))}"),
            _p(f"ในการนี้ {_e(c.org)} จึงมอบหมายให้ {_e(c.value('veh_keeper') or DOTS)} "
               f"{_e(c.value('veh_keeper_pos'))} นำพัสดุดังกล่าวไปให้บริษัท ในวันที่ "
               f"{_e(_thai_long(c.value('check_date')).replace('เดือน ', '') if c.value('check_date') else DOTS)} "
               "เพื่อดำเนินการตรวจสภาพ พร้อมทั้งประเมินราคาค่าซ่อมบำรุงรักษาและซ่อมแซม หากดำเนินการแล้วเสร็จ "
               f"ขอให้แจ้ง{_e(c.org)}ทราบด้วย"),
            _p("จึงเรียนมาเพื่อโปรดทราบและดำเนินการต่อไป"),
            "<p align=center>ขอแสดงความนับถือ</p>", _sig("", *_head_signer(c)),
            f"<p style='margin:0'>{_e(c.top_name)}<br>โทร. {_e(st.get('org_phone') or '')}</p>"]
    return _doc(store, "หนังสือขอนำพัสดุเข้าตรวจสภาพ", head, "".join(body))


def repair_estimate(store, pid) -> Report:
    """ใบแจ้งรายการซ่อมและประเมินราคาเบื้องต้น (จากรายการพัสดุในใบจัดจ้าง — ใช้เป็นแหล่งที่มาของราคากลาง)."""
    from .casefile import ProcCase
    c = ProcCase(store, pid)
    r = Report(store, "ใบแจ้งรายการซ่อมและประเมินราคา", "")
    r.head_html = (f"<p align=center style='font-size:18pt'><b>ใบแจ้งรายการซ่อมและประเมินราคา</b></p>"
                   f"<p><b>เรียน</b> {_e(c.boss())}</p>"
                   f"<p style='margin:0'>บริษัท/อู่ {_e(c.value('garage') or DOTS)} {_e(c.value('garage_addr'))}</p>"
                   f"<p>พัสดุ: {_e(_veh(c))}</p>")
    r.header = ["ลำดับที่", "รายการซ่อม", "จำนวน", "หน่วยนับ", "ราคา/หน่วย", "ราคารวม"]
    r.align = ["center", "left", "right", "center", "right", "right"]
    tot = 0.0
    for i, ln in enumerate(c.lines, 1):
        amt = float(ln["qty"] or 0) * float(ln["unit_price"] or 0)
        tot += amt
        r.rows.append([i, ln["name"], f"{ln['qty']:g}", ln["unit"] or "", float(ln["unit_price"] or 0), amt])
    if not c.lines:
        tot = c.amount
        r.rows.append([1, c.title, "1", "งาน", tot, tot])
    pre_vat = round(tot / 1.07, 2)
    r.totals = ["", f"รวมเงินทั้งสิ้น ({baht_text(tot)}) · ราคาสินค้า {money(pre_vat)} · ภาษี 7% {money(tot - pre_vat)}",
                "", "", "", tot]
    r.after = (_p("หมายเหตุ: เป็นรายการซ่อมและราคาประเมินค่าซ่อมเบื้องต้น หากตรวจสอบแล้วพบว่าจำเป็นต้องซ่อมแซมรายการเพิ่มเติม "
                  f"ให้แจ้งต่อ{_e(c.top_name or c.org)} ทราบก่อน")
               + _sig("ผู้ประเมินเบื้องต้น", c.value("est_by"), "")
               + f"<p align=center>วันที่ {_e(_thai_long(c.value('est_date')).replace('เดือน ', '') if c.value('est_date') else DOTS)}</p>")
    r.signers = []
    return r


def repair_principle_memo(store, pid) -> Report:
    """ขออนุมัติในหลักการซ่อมบำรุงรักษา + ตารางวิเคราะห์ข้อดี-ข้อเสีย ศูนย์บริการมาตรฐาน กับ อู่ซ่อมทั่วไป."""
    from .casefile import ProcCase, legal_for
    c = ProcCase(store, pid)
    veh = is_vehicle(c)
    legal = ["พระราชบัญญัติการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560 มาตรา 4 (ราคากลาง) และมาตรา 6",
             "ระเบียบกระทรวงการคลังว่าด้วยการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560 ข้อ 21",
             "หนังสือกรมบัญชีกลาง ด่วนที่สุด ที่ กค 0433.2/ว 206 ลงวันที่ 1 พฤษภาคม 2562 (แบบ บก.06)",
             "หนังสือคณะกรรมการวินิจฉัยปัญหาการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ ด่วนที่สุด ที่ กค (กวจ) 0405.4/ว 159 "
             "ลงวันที่ 20 มีนาคม 2566 เรื่อง แนวทางปฏิบัติในการจัดทำร่างขอบเขตของงาน (TOR)"]
    if veh:
        legal += [VEH_V2600, VEH_V6384]
    km = c.value("veh_km")
    yrs = c.value("veh_years")
    secs = [("1. เรื่องเดิม", [c.budget()]),
            ("2. ข้อเท็จจริง", [f"ด้วย{_veh(c)} ซึ่งอยู่ในความรับผิดชอบของ{c.top_name or c.org} โดยมี"
                               f"{c.value('veh_keeper') or DOTS} ตำแหน่ง{c.value('veh_keeper_pos') or DOTS} เป็นผู้ดูแลรับผิดชอบ"
                               + (f" ได้ใช้งานเป็นระยะเวลา {yrs} ปี" if yrs else "")
                               + (f" มีระยะทางการใช้งานสะสม {km} กิโลเมตร" if km else "")
                               + " ปัจจุบันเกิดการชำรุดบกพร่องตามสภาพการใช้งาน หากไม่ได้รับการตรวจเช็คและซ่อมบำรุงรักษา "
                               "อาจส่งผลกระทบต่อภารกิจของหน่วยงานและความปลอดภัยของผู้ปฏิบัติงาน และอาจเสียค่าใช้จ่าย"
                               "ในการซ่อมแซมสูงขึ้นในอนาคต"]),
            ("3. หลักเกณฑ์และแนวทางปฏิบัติ", [
                ("เพื่อให้เป็นไปตาม" + (VEH_RULE + " " if veh else "") +
                 "โดยคำนึงถึงหลักความคุ้มค่า (Value for Money) ความโปร่งใส มีประสิทธิภาพและประสิทธิผล และตรวจสอบได้ "
                 "เจ้าหน้าที่จึงได้รวบรวมข้อมูลและจัดทำรายงานวิเคราะห์เปรียบเทียบข้อดี-ข้อเสีย ระหว่างการส่งซ่อม ณ "
                 "ศูนย์บริการมาตรฐาน และอู่ซ่อมทั่วไป โดยพิจารณาปัจจัยสำคัญ 3 ด้าน คือ ความคุ้มค่า ความรวดเร็ว และ"
                 "การรับประกัน (ตารางแนบท้าย)")]),
            ("4. ข้อระเบียบ/ข้อกฎหมาย/หนังสือสั่งการ", [f"4.{i} {x}" for i, x in enumerate(legal, 1)]),
            ("5. ข้อพิจารณา/ข้อเสนอแนะ", [
                "จากการวิเคราะห์เปรียบเทียบข้อดี-ข้อเสียข้างต้น เพื่อประโยชน์สูงสุดของทางราชการ ความคุ้มค่า และความปลอดภัย "
                "เห็นควรดำเนินการดังนี้",
                f"5.1 อนุมัติให้ส่งซ่อม {c.value('pr_choice')} {c.value('garage') or DOTS} ซึ่งสามารถดำเนินการซ่อมได้ "
                "มีความคุ้มค่า รวดเร็วทันต่อการใช้งานราชการ และประหยัดงบประมาณ",
                f"5.2 อนุมัติในหลักการเพื่อดำเนินการซ่อมบำรุงรักษา{_veh(c)} ภายในวงเงินประมาณการ {money(c.amount)} บาท "
                f"({baht_text(c.amount)}) โดยจะดำเนินการจัดซื้อจัดจ้างตามพระราชบัญญัติการจัดซื้อจัดจ้างและการบริหาร"
                "พัสดุภาครัฐ พ.ศ. 2560 และระเบียบที่เกี่ยวข้องต่อไป"])]
    sender, rest = c.route()
    r = memo(store, c.did, c.value("pr_no"), c.value("pr_date"),
             f"ขออนุมัติในหลักการเพื่อดำเนินการซ่อมบำรุงรักษา{_veh(c).split(' หมายเลข')[0]}", secs, sender, rest,
             closing="จึงเรียนมาเพื่อโปรดพิจารณาอนุมัติ", order_text="อนุมัติ")
    rows = [(x.split("|") + ["", "", ""])[:3] for x in (c.value("compare") or "").splitlines() if x.strip()]
    tbl = ("<p align=center><b>ตารางวิเคราะห์เปรียบเทียบข้อดี-ข้อเสีย</b></p>"
           "<table border=1 cellspacing=0 cellpadding=4 width='100%' style='border-collapse:collapse; font-size:13pt'>"
           "<tr style='background:#E8EEF5'><th width='20%'>ปัจจัยที่พิจารณา</th><th width='40%'>ศูนย์บริการมาตรฐาน</th>"
           "<th width='40%'>อู่ซ่อมทั่วไป</th></tr>"
           + "".join(f"<tr><td valign=top>{_e(a)}</td><td valign=top>{_e(b).replace(' · ', '<br>')}</td>"
                     f"<td valign=top>{_e(d).replace(' · ', '<br>')}</td></tr>" for a, b, d in rows) + "</table>")
    r.before += tbl
    r.division_id = c.did
    return r


VEH_RULE = "ระเบียบกระทรวงมหาดไทยว่าด้วยการใช้และรักษายานพาหนะขององค์กรปกครองส่วนท้องถิ่น พ.ศ. 2569"
VEH_V6384 = ("หนังสือกระทรวงมหาดไทย ด่วนที่สุด ที่ มท 0808.2/ว 6384 ลงวันที่ 31 กรกฎาคม 2569 เรื่อง กำหนดหลักเกณฑ์และ"
             "วิธีปฏิบัติตามระเบียบกระทรวงมหาดไทยว่าด้วยการใช้และรักษายานพาหนะขององค์กรปกครองส่วนท้องถิ่น พ.ศ. 2569")
VEH_V2600 = ("หนังสือกระทรวงมหาดไทย ที่ มท 0808.2/ว 2600 ลงวันที่ 2 มิถุนายน 2569 เรื่อง ซักซ้อมแนวทางปฏิบัติเกี่ยวกับ"
             "การจัดหาและบำรุงรักษารถขององค์กรปกครองส่วนท้องถิ่น")
RENT_V347 = ("หนังสือคณะกรรมการวินิจฉัยปัญหาการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ กรมบัญชีกลาง ด่วนที่สุด ที่ กค (กวจ) "
             "0405.2/ว 347 ลงวันที่ 8 กันยายน 2560 เรื่อง การเช่าและการจ้างเหมาบริการที่มีความจำเป็นต่อเนื่อง")
RENT_V630 = ("หนังสือคณะกรรมการวินิจฉัยปัญหาการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ กรมบัญชีกลาง ด่วนที่สุด ที่ กค (กวจ) "
             "0405.2/ว 630 ลงวันที่ 20 สิงหาคม 2569 เรื่อง การอนุมัติยกเว้นให้สัญญาเช่า สัญญาจ้างบริการ หรือสัญญาจ้างเหมา"
             "บริการ หรือข้อตกลงเป็นหนังสือ มีผลย้อนหลัง กรณีไม่สามารถลงนามในสัญญาหรือข้อตกลงเป็นหนังสือได้ทันภายใน"
             "วันเริ่มต้นปีงบประมาณ")
RENT_RATES = ("หนังสือกองมาตรฐานงบประมาณ 1 สำนักงบประมาณ ธันวาคม 2568 หลักเกณฑ์และอัตราค่าใช้จ่ายประกอบการพิจารณา"
              "งบประมาณรายจ่ายประจำปีที่เบิกจ่ายในลักษณะค่าใช้สอย วัสดุ และค่าสาธารณูปโภค")


# ------------------------------------------------------------------ รายการพัสดุแนบท้าย (ชุดที่ 3–4: 32 / 70 รายการ)
LONG_LIST = 10          # รายการเกินนี้ → TOR/Spec ข้อ 4 และ บก.06 อ้าง «ตามเอกสารแนบท้าย» แทนการพิมพ์ทุกรายการ


def item_specs(c) -> dict:
    """คุณลักษณะเฉพาะของแต่ละรายการ {ชื่อรายการ: ข้อความ} (กรอกในหน้าต่าง «ข้อมูลเอกสาร»)."""
    import json
    try:
        d = json.loads(c.value("item_specs") or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def item_rows(c) -> list[dict]:
    """รายการพัสดุสำหรับเอกสารแนบ: ชื่อ จำนวน หน่วย ราคา/หน่วย (ราคาอ้างอิง) คุณลักษณะ.
    ราคาอ้างอิง = ราคาของร้านที่สืบราคาได้ต่ำสุดรวม (ตรงกับราคากลาง) ถ้ามี ไม่เช่นนั้นราคาในหน้าจัดซื้อจัดจ้าง."""
    specs = item_specs(c)
    vendors, rows = c.survey()
    _, tot = c.survey_totals()
    pos = [(t, i) for i, t in enumerate(tot) if t > 0]
    best = min(pos)[1] if pos else None
    by_name = {}
    if best is not None:
        for r in rows:
            p = float((r[3 + best] if 3 + best < len(r) else 0) or 0)
            if p > 0:
                by_name[str(r[0]).strip()] = p
    out = []
    for ln in c.lines:
        name = ln["name"]
        out.append(dict(name=name, qty=float(ln["qty"] or 0), unit=ln["unit"] or "",
                        price=by_name.get(name.strip(), float(ln["unit_price"] or 0)),
                        spec=(specs.get(name) or "").strip()))
    if not out:
        out.append(dict(name=c.title, qty=1.0, unit="งาน", price=c.amount, spec=""))
    return out


def _count(c, rows):
    return "" if "รายการ" in c.title else f" จำนวน {len(rows)} รายการ"


def _signers_tor(c, price=False):
    if tor_committee(c):
        return _sig_grid(tor_members(c))
    if price:
        by, pos = c.value("price_by") or c.value("tor_by"), c.value("price_by_pos") or c.value("tor_by_pos")
        return _sig("ผู้กำหนดราคากลาง", by, pos)
    return _sig(f"{c.maker}ฯ", c.value("tor_by"), c.value("tor_by_pos"))


def _tbl(head, widths, rows, aligns, foot=None):
    h = ("<table border=1 cellspacing=0 cellpadding=3 width='100%' style='border-collapse:collapse; font-size:13pt'>"
         "<tr style='background:#E8EEF5'>" + "".join(f"<th width='{w}%'>{_e(x)}</th>" for x, w in zip(head, widths))
         + "</tr>")
    for r in rows:
        h += "<tr>" + "".join(f"<td align={a} valign=top>{v}</td>" for v, a in zip(r, aligns)) + "</tr>"
    if foot:
        h += "<tr style='background:#F4F1E8'>" + foot + "</tr>"
    return h + "</table>"


def items_attachment(store, pid) -> Report:
    """เอกสารแนบท้ายรายละเอียดคุณลักษณะเฉพาะ / ขอบเขตของงาน — รายการพัสดุทุกรายการพร้อมคุณลักษณะ."""
    from .casefile import ProcCase
    c = ProcCase(store, pid)
    rows = item_rows(c)
    what = ("รายละเอียดคุณลักษณะเฉพาะของพัสดุที่จะ" + c.verb) if c.spec else f"รายละเอียดของพัสดุที่จะ{c.verb}"
    r = Report(store, what, "")
    r.head_html = (f"<p align=right>เอกสารแนบท้าย{_e(c.doc_name.split(' (')[0])}</p>"
                   f"<p align=center style='font-size:18pt'><b>{_e(what)}</b><br>{_e(c.verb)}{_e(c.title)}"
                   f"{_count(c, rows)}<br>{_e(c.top_name)} {_e(c.org)}</p>")
    body = []
    for i, x in enumerate(rows, 1):
        txt = f"<b>{_e(x['name'])}</b>" + "".join(f"<br>- {_e(s)}" for s in x["spec"].splitlines() if s.strip())
        body.append([str(i), txt, f"{x['qty']:,g}", _e(x["unit"])])
    r.before = (_tbl(["ลำดับ", "รายการและคุณลักษณะเฉพาะ", "จำนวน", "หน่วยนับ"], [8, 70, 11, 11], body,
                     ["center", "left", "right", "center"])
                + _p("หมายเหตุ: พัสดุทุกรายการต้องเป็นของใหม่ ไม่เคยใช้งานมาก่อน มีคุณภาพตามมาตรฐาน และส่งมอบตามจำนวน"
                     "ที่กำหนด") + _signers_tor(c))
    r.signers = []
    r.division_id = c.did
    return r


def bk06_1(store, pid) -> Report:
    """แบบ บก.06.1 — รายละเอียดการคำนวณราคากลาง (ราคาอ้างอิง) รายรายการ แนบท้ายแบบ บก.06 (ว 206)."""
    from .casefile import ProcCase
    c = ProcCase(store, pid)
    rows = item_rows(c)
    tot = sum(x["qty"] * x["price"] for x in rows)
    r = Report(store, "รายละเอียดการคำนวณราคากลาง", "")
    r.head_html = (f"<p align=right><b>แบบ บก.06.1</b> (เอกสารแนบท้ายแบบ บก.06)</p>"
                   f"<p align=center style='font-size:18pt'><b>รายละเอียดการคำนวณราคากลาง (ราคาอ้างอิง)</b><br>"
                   f"{_e(c.verb)}{_e(c.title)}{_count(c, rows)}<br>{_e(c.top_name)} {_e(c.org)}</p>")
    body = [[str(i), _e(x["name"]), f"{x['qty']:,g}", _e(x["unit"]), money(x["price"]), money(x["qty"] * x["price"])]
            for i, x in enumerate(rows, 1)]
    foot = (f"<td colspan=5 align=center><b>รวมเป็นเงินทั้งสิ้น ({_e(baht_text(tot))})</b></td>"
            f"<td align=right><b>{money(tot)}</b></td>")
    mp = c.median()
    note = "" if abs(mp - tot) < 0.5 else (
        _p(f"หมายเหตุ: ราคากลางตามแบบ บก.06 เป็นเงิน {money(mp)} บาท — ตรวจสอบราคาต่อหน่วยให้ตรงกัน"))
    vendors, _ = c.survey()
    src = c.value("price_sources") or "\n".join(v for v in vendors if v)
    r.before = (_tbl(["ลำดับ", "รายการ", "จำนวน", "หน่วยนับ", "ราคา/หน่วย (บาท)", "จำนวนเงิน (บาท)"],
                     [7, 47, 9, 9, 14, 14], body, ["center", "left", "right", "center", "right", "right"], foot)
                + note + (_p("แหล่งที่มาของราคา: " + _e(" · ".join(x.strip() for x in src.splitlines() if x.strip())))
                          if src.strip() else "")
                + _signers_tor(c, price=True))
    r.signers = []
    r.division_id = c.did
    return r
