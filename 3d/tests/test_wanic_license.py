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


def test_one_year_from_the_first_start(tmp_path):
    start = dt.date(2026, 11, 19)
    lic = L.License(tmp_path / "a.json", today=start)
    assert not lic.expired and lic.days_left == 365
    later = L.License(tmp_path / "a.json", today=start + dt.timedelta(days=366))
    assert later.expired and later.install_id == lic.install_id
    text, _c = L.badge_text(L.License(tmp_path / "a.json", today=start + dt.timedelta(days=7)))
    assert text == "🔑 ใช้ได้ถึง 19 พ.ย. 70 · เหลือ 358 วัน"


def test_a_reinstall_goes_on_counting(tmp_path):
    """The settings file lost (reinstall / clean-up): the backup keeps the first year."""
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
