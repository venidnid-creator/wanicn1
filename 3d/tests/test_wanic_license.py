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
    monkeypatch.setattr(L, "TRIAL_MONTHS", 1200)   # the year count itself
    start = dt.date(2026, 11, 19)
    lic = L.License(tmp_path / "a.json", today=start)
    assert not lic.expired and lic.days_left == 365
    later = L.License(tmp_path / "a.json", today=start + dt.timedelta(days=366))
    assert later.expired and later.install_id == lic.install_id
    text, _c = L.badge_text(L.License(tmp_path / "a.json", today=start + dt.timedelta(days=7)))
    assert text == "🔑 ใช้ได้ถึง 19 พ.ย. 70 · เหลือ 358 วัน"


def test_a_reinstall_goes_on_counting(tmp_path, monkeypatch):
    """The settings file lost (reinstall / clean-up): the backup keeps the first year."""
    monkeypatch.setattr(L, "TRIAL_MONTHS", 1200)   # the year count itself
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


def test_an_older_installation_counts_from_its_first_day(tmp_path, monkeypatch):
    """An update of an installation older than the licence (no record) counts
    the year from the day its folders were made, not from the update."""
    monkeypatch.setattr(L, "TRIAL_MONTHS", 1200)   # the year count itself (unrenewed = 1 month since 17 Dec)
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
    monkeypatch.setattr(L, "TRIAL_MONTHS", 1200)   # the year count itself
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


def test_email_machine_and_password_on_one_computer_only(tmp_path, monkeypatch):
    """Owner, 8 Dec «ผู้ใช้แจ้ง e-mail มา และรหัสเครื่อง · พาสเวอร์ผมจะกำหนดให้เอง · ทั้ง 3 จุดต้องใช้ในเครื่องเดียว
    เท่านั้น · โชว์ว่าใครเป็นผู้ใช้ มีช่องผู้ใช้กับพาสเวอร์ และจำด้วย»."""
    monkeypatch.setattr(L, "TRIAL_MONTHS", 1200)   # the yearly passwords themselves
    monkeypatch.setattr(L, "PASSWORD", True)       # the passwords as they were before 24 Dec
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


def test_one_month_from_the_first_start_then_the_developers_password(tmp_path, monkeypatch):
    """Owner, 17 Dec «แก้ไข ให้ใช้ 1 เดือนนับจากวันที่ลงโปรแกรม ครับ»: an unrenewed installation runs one
    month from its first start, then stops; a reinstall does not start a new month; the developer's password
    for renewal 1 opens a year."""
    monkeypatch.setattr(L, "TRIAL_MONTHS", 1)      # the 17 Dec rule, kept behind the PASSWORD switch
    monkeypatch.setattr(L, "PASSWORD", True)
    path = tmp_path / "a.json"
    lic = L.License(path, today=dt.date(2026, 12, 18))
    assert lic.until == dt.date(2027, 1, 18) and not lic.expired and lic.days_left == 31
    assert lic.request_n == 1                                     # the user may ask for the password now
    assert not L.License(path, today=dt.date(2027, 1, 18)).expired
    stopped = L.License(path, today=dt.date(2027, 1, 19))
    assert stopped.expired and stopped.start == dt.date(2026, 12, 18)   # the same record: no new month
    m, u = stopped.machine, "ผู้ใช้ ทดสอบ"
    assert not stopped.renew("0000-0000-0000", u) and stopped.expired
    assert stopped.renew(L.password_for(m, u, 1), u) and not stopped.expired
    assert stopped.until == dt.date(2028, 1, 19)                  # a year from the day it was renewed
    assert L.add_months(dt.date(2027, 1, 31), 1) == dt.date(2027, 2, 28)


def test_the_developers_password_program(tmp_path, monkeypatch):
    """Owner, 23 Dec «ใช้ทาง ก ทำโปรแกรมสร้างรหัสผ่านให้ผม»: machine + e-mail + renewal (+ his own word) with
    the key kept on his computer → the password the program accepts, for that computer and e-mail only."""
    import importlib.util
    monkeypatch.setenv("APPDATA", str(tmp_path))
    spec = importlib.util.spec_from_file_location("wpass", ROOT / "tools" / "wanicnsurvey_passgen.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    key = "k" * 64
    mod.save_key(key)
    assert mod.load_key() == key and mod.key_file().parent.parent == tmp_path
    pw = mod.make(" wn-c5b3-f5f0 ", "User@Example.com", 1, "", mod.load_key())
    assert L.password_ok("WN-C5B3-F5F0", "user@example.com", 1, pw, key)
    assert not L.password_ok("WN-C5B3-F5F1", "user@example.com", 1, pw, key)        # another computer
    assert not L.password_ok("WN-C5B3-F5F0", "other@example.com", 1, pw, key)       # another e-mail
    assert not L.password_ok("WN-C5B3-F5F0", "user@example.com", 1, pw)             # another key
    own = mod.make("WN-C5B3-F5F0", "user@example.com", 1, "venit2570", key)
    assert own.startswith("venit2570-") and L.password_ok("WN-C5B3-F5F0", "user@example.com", 1, own, key)
    assert "รหัสผ่าน: " + own in mod.message("WN-C5B3-F5F0", "user@example.com", 1, own)
    import pytest
    with pytest.raises(ValueError):
        mod.make("WN-C5B3-F5F0", "not-an-email", 1, "", key)
    with pytest.raises(ValueError):
        mod.make("WN-C5B3-F5F0", "user@example.com", 1, "", "")


def test_the_key_fingerprint_matches_the_builds():
    """The password program and the build print the same 8 characters for the same key (owner 23 Dec: a
    password was refused — the two keys can be compared without showing either)."""
    import hashlib
    import importlib.util
    spec = importlib.util.spec_from_file_location("wpass2", ROOT / "tools" / "wanicnsurvey_passgen.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    k = "ab" * 32
    h = hashlib.sha256(k.encode()).hexdigest()[:8].upper()
    assert mod.fingerprint(k) == mod.fingerprint(k + "\n") == h[:4] + "-" + h[4:]
    wf = (ROOT / ".github" / "workflows" / "build-windows.yml").read_text(encoding="utf-8")
    assert "hexdigest()[:8].upper()" in wf


def test_the_program_checks_with_the_key_as_the_password_program_keeps_it(monkeypatch):
    """Owner 24 Dec: a password from the password program was refused. The program says its key's fingerprint
    on the refusal (to compare with the password program's «ลายนิ้วมือคีย์»), and a key pasted with a line
    break checks the same as the password program's (which keeps it trimmed) — the build writes it trimmed."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("wpass3", ROOT / "tools" / "wanicnsurvey_passgen.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    k = "cd" * 32
    monkeypatch.setattr(L, "_KEY", k)
    assert L.key_fingerprint() == mod.fingerprint(k + "\n")
    pw = mod.make("WN-C5B3-F5F0", "a@b.co", 1, "", k + "\n")
    assert L.password_ok("WN-C5B3-F5F0", "a@b.co", 1, pw)
    assert L.key_fingerprint() in L.SIGN_IN_ERRORS["password"] or "ลายนิ้วมือคีย์ของโปรแกรม" in L.SIGN_IN_ERRORS["password"]
    wf = (ROOT / ".github" / "workflows" / "build-windows.yml").read_text(encoding="utf-8")
    assert "os.environ['LICENSE_KEY'].strip()" in wf
    src = (ROOT / "launcher" / "wanic_license.py").read_text(encoding="utf-8")
    assert "_KEY = str(_KEY).strip()" in src


def test_no_password_one_year_from_the_first_start_then_it_stops(tmp_path, monkeypatch):
    """Owner, 24 Dec «เอารหัสผ่านที่มีปัญหาออกให้หมด ไม่ต้องมีรหัสผ่านแล้ว ให้เปิดได้ และหยุดที่ 1 ปี ก็เพียงพอแล้ว»:
    no password and no one-computer binding; the programs open for a year from the first start (a reinstall
    does not start a new one), then a notice and they close."""
    assert L.PASSWORD is False and L.TRIAL_MONTHS == 12
    path = tmp_path / "a.json"
    lic = L.License(path, today=dt.date(2026, 12, 24))
    assert lic.until == dt.date(2027, 12, 24) and not lic.expired
    # a record bound to another computer (signed in there before 24 Dec) is not locked any more
    lic.data.update(bound="WN-OTHER-0000"); lic._save(lic.data)
    there = L.License(path, today=dt.date(2027, 6, 1))
    there._machine = "WN-THIS-1111"
    assert there.elsewhere and not there.expired
    assert not L.badge_text(there)[0].startswith("🔑 ใช้ได้เฉพาะ")
    shown = []
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a: shown.append(("info", a[2]))))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a: shown.append(("end", a[2]))))
    assert L.require(lic=there) and not shown                          # inside the year: opens, nothing asked
    near = L.License(path, today=dt.date(2027, 12, 1))
    assert L.require(lic=near) and shown[-1][0] == "info" and "24 ธันวาคม 2570" in shown[-1][1]
    assert L.require(lic=near, warn=False) and len(shown) == 1        # the CAD / 3D programs: no reminder
    assert L.License(path, today=dt.date(2027, 12, 24)).expired is False
    end = L.License(path, today=dt.date(2027, 12, 25))
    assert end.expired and not L.require(lic=end) and shown[-1][0] == "end"
    assert "1 ปี" in shown[-1][1] and "ไม่เริ่มนับใหม่" in shown[-1][1]
    # a computer already renewed with a password keeps its year
    renewed = tmp_path / "b.json"
    r = L.License(renewed, today=dt.date(2026, 12, 24))
    r.data.update(n=1, until="2028-01-10"); r._save(r.data)
    assert L.License(renewed, today=dt.date(2028, 1, 10)).until == dt.date(2028, 1, 10)
