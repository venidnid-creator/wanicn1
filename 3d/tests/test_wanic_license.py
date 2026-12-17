# SPDX-License-Identifier: GPL-3.0-or-later
"""อายุการใช้งาน WANICNSURVEY: one year from the first start, kept through a
reinstall, renewed by the developer's code."""
import datetime as dt
from pathlib import Path

from core import wanic_license as L

ROOT = Path(__file__).resolve().parents[2]


def test_the_three_copies_are_the_same():
    me = (ROOT / "3d" / "core" / "wanic_license.py").read_bytes()
    assert (ROOT / "launcher" / "wanic_license.py").read_bytes() == me
    assert (ROOT / "cad" / "core" / "wanic_license.py").read_bytes() == me


def test_one_year_from_the_first_start(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "FIRST_YEAR_END", dt.date(2099, 12, 31))   # the year count itself
    start = dt.date(2026, 11, 19)
    lic = L.License(tmp_path / "a.json", today=start)
    assert not lic.expired and lic.days_left == 365
    later = L.License(tmp_path / "a.json", today=start + dt.timedelta(days=366))
    assert later.expired and later.install_id == lic.install_id
    text, _c = L.badge_text(L.License(tmp_path / "a.json", today=start + dt.timedelta(days=7)))
    assert text == "🔑 ใช้ได้ถึง 19 พ.ย. 70 · เหลือ 358 วัน"


def test_a_reinstall_goes_on_counting(tmp_path, monkeypatch):
    """The settings file lost (reinstall / clean-up): the backup keeps the first year."""
    monkeypatch.setattr(L, "FIRST_YEAR_END", dt.date(2099, 12, 31))   # the year count itself
    start = dt.date(2026, 1, 1)
    main, bak = tmp_path / "s" / "license.json", tmp_path / "b" / "license-backup.json"
    lic = L.License(main, today=start, backups=[bak], registry=False)
    main.unlink()
    again = L.License(main, today=start + dt.timedelta(days=200), backups=[bak], registry=False)
    assert again.install_id == lic.install_id and again.until == lic.until and again.days_left == 165
    assert main.exists()                                   # written back


def test_the_renewal_code(tmp_path):
    start = dt.date(2026, 1, 1)
    lic = L.License(tmp_path / "a.json", today=start + dt.timedelta(days=400))
    lic.data["until"] = (start + dt.timedelta(days=365)).isoformat()
    assert not lic.renew("0000-0000-0000")
    code = L.renewal_code(lic.install_id, 1)
    assert lic.renew(code) and not lic.expired and lic.renewals == 1
    assert not lic.renew(code)                             # a code opens one year only
    import hashlib
    import hmac
    rw = hmac.new(L._KEY.encode(), f"{lic.install_id}:1".encode(), hashlib.sha256).hexdigest()[:12].upper()
    assert L._clean(code) != rw                            # not ReadWanicn2027's code


def test_an_older_installation_counts_from_its_first_day(tmp_path):
    """An update of an installation older than the licence (no record) counts
    the year from the day its folders were made, not from the update."""
    old = tmp_path / "WANICNSURVEY-install"
    old.mkdir()
    made = L._born(old)
    if made is None:                      # this system keeps no birth time
        import pytest
        pytest.skip("no folder creation time here")
    today = made + dt.timedelta(days=40)
    lic = L.License(tmp_path / "a.json", today=today, traces=[old])
    assert lic.start == max(made, L.FIRST_RELEASE)
    assert lic.days_left == 365 - (today - lic.start).days


def test_a_fresh_year_made_by_the_update_is_moved_back(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "FIRST_YEAR_END", dt.date(2099, 12, 31))   # the year count itself
    first = dt.date(2026, 11, 2)
    monkeypatch.setattr(L, "_born", lambda f: first)
    path = tmp_path / "a.json"
    L.License(path, today=dt.date(2026, 11, 25), traces=[])     # the year the update started
    lic = L.License(path, today=dt.date(2026, 11, 27), traces=[tmp_path])
    assert lic.start == first and lic.until == first + dt.timedelta(days=365)
    # a renewed licence is never touched
    lic.data["n"] = 1
    lic._save(lic.data)
    monkeypatch.setattr(L, "_born", lambda f: dt.date(2026, 10, 30))
    assert L.License(path, today=dt.date(2026, 11, 28), traces=[tmp_path]).start == first


def test_no_trace_starts_today_and_traces_are_clamped(tmp_path, monkeypatch):
    lic = L.License(tmp_path / "a.json", today=dt.date(2026, 12, 1), traces=[])
    assert lic.start == dt.date(2026, 12, 1)
    monkeypatch.setattr(L, "_born", lambda f: dt.date(2020, 1, 1))
    assert L.earliest_trace([tmp_path], dt.date(2026, 12, 1)) == L.FIRST_RELEASE
    monkeypatch.setattr(L, "_born", lambda f: dt.date(2030, 1, 1))
    assert L.earliest_trace([tmp_path], dt.date(2026, 12, 1)) == dt.date(2026, 12, 1)


def test_user_and_password_for_this_computers_number(tmp_path):
    """Owner, 3 Dec «เมื่อครบ 1 ปี โปรแกรมจะหยุดทำงาน หากจะทำงานต่อ จะต้องรหัสผ่าน โดยให้ผู้ใช้แสดงหมายเลขเครื่อง
    … เป็น ผู้ใช้ และ รหัสผ่าน ขอได้ที่ผม»."""
    start = dt.date(2026, 1, 1)
    lic = L.License(tmp_path / "a.json", today=start + dt.timedelta(days=400))
    lic.data["until"] = (start + dt.timedelta(days=365)).isoformat()
    assert lic.expired
    m = lic.machine
    assert m.startswith("WN-") and len(m) == 12
    assert L.machine_number("abc") == L.machine_number(" ABC ") != L.machine_number("abd")
    pw = L.password_for(m, "บริษัท ทดสอบ จำกัด", 1)
    assert not lic.renew(pw, "บริษัท อื่น")                       # another user's name
    assert not lic.renew(L.password_for("WN-0000-0000", "บริษัท ทดสอบ จำกัด", 1), "บริษัท ทดสอบ จำกัด")
    assert lic.renew(pw.lower().replace("-", ""), "  บริษัท  ทดสอบ จำกัด ")  # spacing and case do not matter
    assert not lic.expired and lic.renewals == 1 and lic.user == "บริษัท ทดสอบ จำกัด"
    assert not lic.renew(pw, "บริษัท ทดสอบ จำกัด")                # one password, one year
    again = L.License(tmp_path / "a.json", today=lic.today)
    assert again.machine == m and again.user == "บริษัท ทดสอบ จำกัด" and again.renewals == 1


def test_the_developers_tool_prints_the_password():
    import importlib.util
    from pathlib import Path
    tool = Path(__file__).resolve().parents[2] / "tools" / "wanicnsurvey_code.py"
    spec = importlib.util.spec_from_file_location("wcode", tool)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main(["WN-1A2B-3C4D", "บริษัท", "ทดสอบ", "2"]) == L.password_for("WN-1A2B-3C4D", "บริษัท ทดสอบ", 2)
    assert mod.main(["ABCD1234", "1", "--old"]) == L.renewal_code("ABCD1234", 1)


def test_a_password_once_a_year_and_a_new_one_every_year(tmp_path):
    """Owner, 3 Dec «การให้รหัสผ่าน จะสามารถใช้ได้ปีละ 1 ครั้ง … เมื่อครบกำหนด ให้ขอใหม่ทุกปี»."""
    start = dt.date(2026, 1, 1)
    lic = L.License(tmp_path / "a.json", today=start + dt.timedelta(days=370))
    lic.data["until"] = (start + dt.timedelta(days=365)).isoformat()
    m, u = lic.machine, "ผู้ใช้ ทดสอบ"
    assert lic.renew(L.password_for(m, u, 1), u)
    assert lic.days_left > L.WARN_DAYS
    # next year's password, given early, does not stack a second year now
    assert not lic.renew(L.password_for(m, u, 2), u) and lic.renewals == 1
    assert not lic.renew(L.password_for(m, u, 1), u)                 # last year's never again
    lic.today = lic.until + dt.timedelta(days=1)                     # a year on: stopped, ask again
    assert lic.expired
    assert not lic.renew(L.password_for(m, u, 1), u)
    assert lic.renew(L.password_for(m, u, 2), u) and lic.renewals == 2 and not lic.expired


def test_email_machine_and_password_on_one_computer_only(tmp_path):
    """Owner, 8 Dec «ผู้ใช้แจ้ง e-mail มา และรหัสเครื่อง · พาสเวอร์ผมจะกำหนดให้เอง · ทั้ง 3 จุดต้องใช้ในเครื่องเดียว
    เท่านั้น · โชว์ว่าใครเป็นผู้ใช้ มีช่องผู้ใช้กับพาสเวอร์ และจำด้วย»."""
    start = dt.date(2026, 1, 1)
    f = tmp_path / "a.json"
    lic = L.License(f, today=start + dt.timedelta(days=100))
    lic._machine = "WN-AAAA-1111"
    assert lic.request_n == 0 and not lic.signed_in
    assert L.user_text(lic) == "ยังไม่ได้ลงทะเบียนผู้ใช้"
    e = "Somchai@Example.com"
    assert lic.sign_in("not-an-email", L.password_for(lic.machine, e, 0)) == "email"
    assert lic.sign_in(e, L.password_for("WN-BBBB-2222", e, 0)) == "password"          # another computer's
    assert lic.sign_in("other@example.com", L.password_for(lic.machine, e, 0)) == "password"
    assert lic.sign_in(e, L.password_for(lic.machine, e, 1)) == "password"              # next year's, too early
    # the developer's own word, with its check
    pw = L.custom_password(lic.machine, e, 0, "venit2027")
    assert pw.startswith("venit2027-") and len(pw) == len("venit2027-") + 4
    assert lic.sign_in(" somchai@example.com ", "venit2027-0000") == "password"
    assert lic.sign_in(" somchai@example.com ", pw, remember=True) == "signed"
    assert lic.signed_in and lic.user == "somchai@example.com" and lic.renewals == 0
    assert L.user_text(lic) == "ผู้ใช้: somchai@example.com"
    again = L.License(f, today=lic.today)
    again._machine = "WN-AAAA-1111"
    assert again.signed_in and again.remember and again.saved_password == pw              # «จำ»
    again.forget()
    assert L.License(f, today=lic.today).saved_password == ""
    # the record carried to another computer: not signed in there, and the programs stop
    other = L.License(f, today=lic.today)
    other._machine = "WN-BBBB-2222"
    assert other.elsewhere and other.expired and not other.signed_in
    assert L.badge_text(other)[0] == "🔑 ใช้ได้เฉพาะเครื่องที่ลงทะเบียน"
    assert other.sign_in(e, L.password_for("WN-BBBB-2222", e, 0)) == "signed"            # a password for it
    assert not other.expired and other.signed_in
    # the last 30 days: the next number renews the year
    lic2 = L.License(f, today=start + dt.timedelta(days=450))
    lic2._machine = "WN-BBBB-2222"
    assert lic2.request_n == 1
    assert "หมายเลขเครื่อง WN-BBBB-2222 ครั้งที่ต่ออายุ 1" in L.request_text(lic2)
    assert lic2.sign_in(e, L.custom_password("WN-BBBB-2222", e, 1, "ปี2")) == "renewed"
    assert lic2.renewals == 1 and lic2.days_left > 300


def test_the_developers_tool_with_his_own_password():
    import importlib.util
    tool = ROOT / "tools" / "wanicnsurvey_code.py"
    spec = importlib.util.spec_from_file_location("wcode2", tool)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = mod.main(["WN-1A2B-3C4D", "A@B.co", "1", "--password", "mypass"])
    assert out == L.custom_password("WN-1A2B-3C4D", "a@b.co", 1, "mypass")
    assert L.password_ok("WN-1A2B-3C4D", "a@b.co", 1, out)


def test_no_installation_runs_past_2569_unrenewed(tmp_path):
    """Owner, 17 Dec «เวอร์ชั่นที่แล้ว กับ เวอร์ชั่นนี้เป็นต้นไป … อายุ แค่ สิ้นปี 2569 จากนั้น ให้ล๊อคทั้งหมด และผู้ใช้
    จะใช้ต่อ ให้ขอรหัสมาที่ผม»: whatever day it started, an unrenewed installation stops after 31 Dec 2569;
    the developer's password for renewal 1 opens a year from then."""
    path = tmp_path / "a.json"
    lic = L.License(path, today=dt.date(2026, 12, 17))
    assert lic.until == dt.date(2026, 12, 31) and not lic.expired and lic.days_left == 14
    assert lic.request_n == 1                                     # in the last 30 days: ask for renewal 1
    stopped = L.License(path, today=dt.date(2027, 1, 1))
    assert stopped.expired
    m, u = stopped.machine, "ผู้ใช้ ทดสอบ"
    assert not stopped.renew("0000-0000-0000", u) and stopped.expired
    assert stopped.renew(L.password_for(m, u, 1), u) and not stopped.expired
    assert stopped.until == dt.date(2028, 1, 1)                   # a year from the day it was renewed
    early = L.License(tmp_path / "b.json", today=dt.date(2026, 12, 20))
    assert early.renew(L.password_for(early.machine, u, 1), u)
    assert early.until == dt.date(2027, 12, 31)                   # renewed early: a year from the end of 2569
