# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""อายุการใช้งาน WANICNSURVEY — one year of use from the first start, as
ReadWanicn2027, but only one month before the first renewal (owner, 17 Dec); after that the programs ask for a renewal code from the
developer, which opens another year.

The year is kept in the settings folder, a backup copy in the local
application data and (on Windows) the registry. An update, a reinstall over
the old one or a cleaned settings folder therefore never starts a new year:
the count goes on from the first installation. A computer with none of the
three but with folders of an earlier installation (one older than this
licence) counts from the day those folders were made; only a computer with no
trace at all starts a new year on the first start.

The renewal code is ``HMAC-SHA256(key, "WANICNSURVEY:<id>:<n>")`` cut to 12
hex digits: bound to this installation's ID, the renewal number and the
program (a ReadWanicn2027 code does not open WANICNSURVEY). The key is
written into ``_wanic_license_key.py`` when the installer is built (from a
secret of the build, never from the repository); the developer makes codes
with ``tools/wanicnsurvey_code.py`` and the same key.

The same file is shipped in launcher/, cad/core/ and 3d/core/ (the three
programs are frozen apart); a test keeps the copies identical.

Owner, 3 Dec: the renewal is a user name and a password the developer gives for the computer's own
number (หมายเลขเครื่อง, :func:`machine_number` — from Windows' MachineGuid, so a reinstall keeps it):
``password_for(machine, user, n)`` = ``HMAC-SHA256(key, "WANICNSURVEY:<machine>:<USER>:<n>")`` cut to
12 hex digits. The older code on the installation ID alone is still taken.

Owner, 8 Dec «ผู้ใช้แจ้ง e-mail มา และรหัสเครื่อง · พาสเวอร์ผมจะกำหนดให้เอง · ทั้ง 3 จุดต้องใช้ในเครื่องเดียว
เท่านั้น · โชว์ว่าใครเป็นผู้ใช้ มีช่องผู้ใช้กับพาสเวอร์ และจำ»: the user is the user's e-mail; the password is the
developer's — the printed one, or a word he picks with a check of 4 characters on its end
(:func:`custom_password`, «word-XXXX») — and works only for that e-mail on that computer. The record keeps
the computer it was signed in on: a record carried to another computer (a copied settings folder) is not
signed in there, and the CAD and 3D programs read the same record, so all three run on that one computer.
A password for this year's number (:attr:`License.request_n` before the last 30 days) signs the user in;
one for the next number, in the last 30 days or after the end, opens another year. «จำ» keeps the e-mail
and the password for the next start.

Owner, 24 Dec «เอารหัสผ่านที่มีปัญหาออกให้หมด ไม่ต้องมีรหัสผ่านแล้ว ให้เปิดได้ และหยุดที่ 1 ปี ก็เพียงพอแล้ว»:
:data:`PASSWORD` is False — no password, no sign-in box, no one-computer binding; the programs open for
one year from the first start (still never restarted by a reinstall), a reminder in the last 30 days on the
start screen, then a notice and they close. A record already renewed keeps its end. The password code above
stays for :data:`PASSWORD` True and the developer's tools.

This is a reminder to renew, not copy protection.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json
import os
import secrets
import sys
from pathlib import Path

PRODUCT = "WANICNSURVEY"
PERIOD_DAYS = 365
WARN_DAYS = 30
CONTACT_PHONE = "093-5838348"
CONTACT_LINE = "https://line.me/ti/p/E-p-C9tCEx"
REG_KEY = r"Software\WANICNSURVEY"
FIRST_RELEASE = dt.date(2026, 10, 28)  # no WANICNSURVEY existed before this day
#: Owner, 17 Dec «แก้ไข ให้ใช้ 1 เดือนนับจากวันที่ลงโปรแกรม ครับ» (from the new installer on): an installation
#: that has not been renewed runs one calendar month from its first start (a reinstall or an update does not
#: start a new month — the start is kept as before); the developer's password for renewal 1 opens a year.
TRIAL_MONTHS = 12
#: owner, 24 Dec «เอารหัสผ่านที่มีปัญหาออกให้หมด ไม่ต้องมีรหัสผ่านแล้ว ให้เปิดได้ และหยุดที่ 1 ปี»: no password,
#: no sign-in and no one-computer binding — the programs open for one year from the first start, then stop.
#: True brings the developer's passwords (and the binding) back.
PASSWORD = False


def add_months(d: dt.date, n: int) -> dt.date:
    """The same day ``n`` months on (the month's last day when it is shorter)."""
    import calendar
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    return dt.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))

try:                                   # written by the build (in a package: cad/core, 3d/core)
    from ._wanic_license_key import KEY as _KEY  # type: ignore
except ImportError:
    try:                               # the start screen (a top-level module)
        from _wanic_license_key import KEY as _KEY  # type: ignore
    except ImportError:                # running from source
        _KEY = "wanicnsurvey-development-key"
# the key as the developer's password program (tools/wanicnsurvey_passgen.py) and the build's fingerprint use it:
# without the spaces or the line break a pasted secret can end with (owner, 24 Dec: a password refused)
_KEY = str(_KEY).strip()


def key_fingerprint(key: str | None = None) -> str:
    """8 characters of the key this program checks passwords with — the same as the password program and the
    build log show (sha256, never the key itself): when they differ, the password was made with another key."""
    import hashlib
    h = hashlib.sha256((key or _KEY).strip().encode()).hexdigest()[:8].upper()
    return f"{h[:4]}-{h[4:]}"

THAI_MONTHS = ("มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน", "กรกฎาคม", "สิงหาคม",
               "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม")
THAI_MONTHS_SHORT = ("ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค.")


def thai_date(d, short: bool = False) -> str:
    """19 พฤศจิกายน 2570 / 19 พ.ย. 70"""
    if d is None:
        return "—"
    if short:
        return f"{d.day} {THAI_MONTHS_SHORT[d.month - 1]} {(d.year + 543) % 100:02d}"
    return f"{d.day} {THAI_MONTHS[d.month - 1]} {d.year + 543}"


def state_file() -> Path:
    base = os.environ.get("APPDATA") or os.path.join(Path.home(), ".config")
    return Path(base) / PRODUCT / "license.json"


def backup_files(path: Path) -> list:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(Path.home(), ".local", "share")
    out = [Path(base) / PRODUCT / "license-backup.json"]
    return [b for b in out if b.resolve() != Path(path).resolve()]


def _reg_read():
    if os.name != "nt" or os.environ.get("WANIC_NO_REGISTRY"):
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY) as k:
            return json.loads(winreg.QueryValueEx(k, "license")[0])
    except (OSError, ValueError):
        return None


def _reg_write(data: dict) -> None:
    if os.name != "nt" or os.environ.get("WANIC_NO_REGISTRY"):
        return
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_KEY) as k:
            winreg.SetValueEx(k, "license", 0, winreg.REG_SZ, json.dumps(data))
    except OSError:
        pass


def _born(path) -> "dt.date | None":
    """The day a folder was created (Windows; a birth time elsewhere when the
    system keeps one), None when unknown."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    t = getattr(st, "st_birthtime", None)
    if t is None and os.name == "nt":
        t = st.st_ctime                 # creation time on Windows
    if not t:
        return None
    try:
        return dt.date.fromtimestamp(t)
    except (OverflowError, OSError, ValueError):
        return None


def trace_folders() -> list:
    """Folders an earlier WANICNSURVEY leaves on the computer: the install
    folder (its root above launcher/ cad/ 3d/, kept by an update or a
    reinstall over the old one) and the settings folders of the start screen,
    the 2D and the 3D program (kept even by an uninstall)."""
    out = []
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).resolve()
        out += [exe.parent, exe.parent.parent]
    for env, names in (("APPDATA", (PRODUCT, "IngeCAD", "IngeTrazo")),
                       ("LOCALAPPDATA", (PRODUCT, "IngeCAD", "IngeTrazo"))):
        base = os.environ.get(env)
        if base:
            out += [Path(base) / n for n in names]
    return out


def earliest_trace(folders=None, today: dt.date | None = None):
    """The first day an earlier installation was on this computer (between the
    first release and today), None when there is no trace."""
    today = today or dt.date.today()
    days = [d for d in (_born(f) for f in (trace_folders() if folders is None else folders)) if d]
    if not days:
        return None
    return min(max(min(days), FIRST_RELEASE), today)


def _valid(data) -> bool:
    return isinstance(data, dict) and {"id", "until", "n"} <= set(data)


def _best(records: list):
    """The record to keep: the most renewals, then the earliest start (a fresh
    year made by a lost file never wins over the first installation)."""
    good = [r for r in records if _valid(r)]
    if not good:
        return None
    return max(good, key=lambda r: (int(r.get("n", 0)), [-ord(c) for c in str(r.get("start", "9999"))]))


def renewal_code(install_id: str, n: int, key: str | None = None) -> str:
    digest = hmac.new((key or _KEY).strip().encode(), f"{PRODUCT}:{install_id.upper()}:{n}".encode(),
                      hashlib.sha256).hexdigest()[:12].upper()
    return "-".join(digest[i:i + 4] for i in range(0, 12, 4))


def _machine_guid() -> str:
    """The computer's own ID: Windows' MachineGuid, else /etc/machine-id, else the network card's."""
    if sys.platform == "win32":
        try:
            import winreg
            flags = winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0)
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0, flags) as k:
                return str(winreg.QueryValueEx(k, "MachineGuid")[0])
        except OSError:
            pass
    for f in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        try:
            t = Path(f).read_text().strip()
            if t:
                return t
        except OSError:
            pass
    import uuid
    return f"{uuid.getnode():012x}"


def machine_number(guid: str | None = None) -> str:
    """หมายเลขเครื่อง the user reads out to the developer: «WN-XXXX-XXXX» from the computer's own ID."""
    g = (guid if guid is not None else _machine_guid()).strip().lower()
    d = hashlib.sha256(f"{PRODUCT}:{g}".encode()).hexdigest()[:8].upper()
    return f"WN-{d[:4]}-{d[4:]}"


def _user(name: str) -> str:
    return " ".join(str(name or "").split()).upper()


def password_for(machine: str, user: str, n: int, key: str | None = None) -> str:
    """The password of user ``user`` on computer ``machine`` for renewal ``n`` (the developer's tool)."""
    m = _clean(machine)
    digest = hmac.new((key or _KEY).strip().encode(), f"{PRODUCT}:{m}:{_user(user)}:{n}".encode(),
                      hashlib.sha256).hexdigest()[:12].upper()
    return "-".join(digest[i:i + 4] for i in range(0, 12, 4))


def _clean(code: str) -> str:
    return "".join(c for c in str(code or "").upper() if c.isalnum())


def email_of(text: str) -> str:
    """The e-mail as kept: trimmed, lower case."""
    return "".join(str(text or "").split()).lower()


def valid_email(text: str) -> bool:
    e = email_of(text)
    if e.count("@") != 1:
        return False
    name, _, host = e.partition("@")
    return bool(name) and "." in host and not host.startswith(".") and not host.endswith(".")


def _check(machine: str, user: str, n: int, word: str, key: str | None = None) -> str:
    return hmac.new((key or _KEY).strip().encode(), f"{PRODUCT}:{_clean(machine)}:{_user(user)}:{n}:{word}".encode(),
                    hashlib.sha256).hexdigest()[:4].upper()


def custom_password(machine: str, user: str, n: int, word: str, key: str | None = None) -> str:
    """The developer's own password (owner, 8 Dec «พาสเวอร์ ผมจะกำหนดให้เอง»): the word he picks and a check
    of 4 characters for this computer, e-mail and renewal — «word-XXXX»."""
    w = "".join(str(word or "").split())
    return f"{w}-{_check(machine, user, n, w, key)}"


def password_ok(machine: str, user: str, n: int, pw: str, key: str | None = None) -> bool:
    """``pw`` is the developer's password of ``user`` on ``machine`` for renewal ``n`` — printed or his own."""
    if not _user(user) or not str(pw or "").strip():
        return False
    if hmac.compare_digest(_clean(pw).encode(), _clean(password_for(machine, user, n, key)).encode()):
        return True
    text = "".join(str(pw).split())
    word, sep, chk = text.rpartition("-")
    if not sep or not word or len(chk) != 4:
        return False
    return hmac.compare_digest(chk.upper().encode(), _check(machine, user, n, word, key).encode())


class License:
    def __init__(self, path: Path | None = None, today: dt.date | None = None, backups: list | None = None,
                 registry: bool | None = None, traces: list | None = None):
        self.traces = traces if traces is not None else (trace_folders() if path is None else [])
        self.backups = backups if backups is not None else (backup_files(state_file()) if path is None else [])
        self.registry = (path is None) if registry is None else registry
        self.path = path or state_file()
        self.today = today or dt.date.today()
        self.data = self._load()

    def _load(self) -> dict:
        records = []
        for f in [self.path] + list(self.backups):
            try:
                records.append(json.loads(Path(f).read_text(encoding="utf-8")))
            except (OSError, ValueError):
                pass
        if self.registry:
            records.append(_reg_read())
        data = _best(records)
        first = earliest_trace(self.traces, self.today)
        if data is None:
            start = first or self.today
            data = {"id": secrets.token_hex(4).upper(), "start": start.isoformat(),
                    "until": (start + dt.timedelta(days=PERIOD_DAYS)).isoformat(), "n": 0}
        elif first and int(data.get("n", 0)) == 0:
            # A year started by an update of an installation older than the
            # licence (or a lost record): count from the first installation.
            try:
                started = dt.date.fromisoformat(str(data.get("start", "")))
            except ValueError:
                started = None
            if started is None or first < started:
                data = dict(data, start=first.isoformat(),
                            until=(first + dt.timedelta(days=PERIOD_DAYS)).isoformat())
        self._save(data)
        return data

    def _save(self, data: dict) -> None:
        text = json.dumps(data, indent=1)
        for f in [self.path] + list(self.backups):
            try:
                Path(f).parent.mkdir(parents=True, exist_ok=True)
                Path(f).write_text(text, encoding="utf-8")
            except OSError:
                pass
        if self.registry:
            _reg_write(data)

    @property
    def install_id(self) -> str:
        return self.data["id"]

    @property
    def machine(self) -> str:
        """หมายเลขเครื่อง of the computer this runs on (a record carried elsewhere does not bring its number)."""
        m = getattr(self, "_machine", None)
        if m is None:
            try:
                m = machine_number()
            except Exception:
                m = "WN-" + self.install_id[:4] + "-" + self.install_id[4:8]
            self._machine = m
            if not self.data.get("machine"):
                self.data["machine"] = m
                self._save(self.data)
        return m

    @property
    def user(self) -> str:
        return str(self.data.get("user") or "")

    @property
    def elsewhere(self) -> bool:
        """The record was signed in on another computer (owner, 8 Dec «ต้องใช้ในเครื่องเดียวเท่านั้น»)."""
        bound = str(self.data.get("bound") or "")
        return bool(bound) and _clean(bound) != _clean(self.machine)

    @property
    def signed_in(self) -> bool:
        """A user is signed in on this computer."""
        return bool(self.user) and bool(self.data.get("bound")) and not self.elsewhere

    @property
    def remember(self) -> bool:
        return bool(self.data.get("remember"))

    @property
    def saved_password(self) -> str:
        return str(self.data.get("pw") or "") if self.remember else ""

    @property
    def request_n(self) -> int:
        """The renewal number the user asks the developer's password for: the next one in the last 30 days
        (or after the end), this year's one before that (to sign in)."""
        return self.renewals + (1 if self.renewable else 0)

    @property
    def renewable(self) -> bool:
        """The next renewal number opens a year now: the last 30 days (or after the end), or any day of the
        first month (owner, 17 Dec: the user asks the developer for the password during that month)."""
        return self.days_left <= WARN_DAYS or (self.renewals == 0 and TRIAL_MONTHS < 12)

    def sign_in(self, email: str, pw: str, remember: bool = True) -> str:
        """Sign ``email`` in on this computer with the developer's password: ``"renewed"`` (another year),
        ``"signed"`` (this year's password), else the reason it failed — ``"email"``, ``"password"``."""
        if not valid_email(email):
            return "email"
        e = email_of(email)
        n = self.renewals
        if self.renewable and password_ok(self.machine, e, n + 1, pw):
            start = max(self.today, self.until)
            self.data.update(n=n + 1, until=(start + dt.timedelta(days=PERIOD_DAYS)).isoformat())
            result = "renewed"
        elif password_ok(self.machine, e, n, pw):
            result = "signed"
        else:
            return "password"
        self.data.update(user=e, bound=self.machine, remember=bool(remember))
        if remember:
            self.data["pw"] = "".join(str(pw).split())
        else:
            self.data.pop("pw", None)
        self._save(self.data)
        return result

    def forget(self) -> None:
        """«จำ» off: the password is not kept (the e-mail stays as the computer's user)."""
        self.data["remember"] = False
        self.data.pop("pw", None)
        self._save(self.data)

    @property
    def until(self) -> dt.date:
        u = dt.date.fromisoformat(self.data["until"])
        if self.renewals == 0 and self.start is not None:     # not renewed: one month from the first start
            u = min(u, add_months(self.start, TRIAL_MONTHS))
        return u

    @property
    def start(self):
        try:
            return dt.date.fromisoformat(self.data.get("start", ""))
        except ValueError:
            return None

    @property
    def renewals(self) -> int:
        return int(self.data.get("n", 0))

    @property
    def days_left(self) -> int:
        return (self.until - self.today).days

    @property
    def expired(self) -> bool:
        return self.days_left < 0 or (PASSWORD and self.elsewhere)

    def renew(self, code: str, user: str = "") -> bool:
        """Another year (from today, or from the old end when it is still ahead) when ``code`` is the
        password the developer gave ``user`` for this computer's number and the next renewal — or, with no
        user, the older renewal code of this installation."""
        if not self.renewable:
            return False                     # once a year (owner, 3 Dec «ใช้ได้ปีละ 1 ครั้ง … ให้ขอใหม่ทุกปี»)
        n = int(self.data["n"]) + 1
        if _user(user):
            right = password_for(self.machine, user, n)
        else:
            right = renewal_code(self.install_id, n)
        if not hmac.compare_digest(_clean(code).encode(), _clean(right).encode()):
            return False
        start = max(self.today, self.until)
        self.data.update(n=n, until=(start + dt.timedelta(days=PERIOD_DAYS)).isoformat())
        if _user(user):
            self.data["user"] = " ".join(user.split())
            self.data["bound"] = self.machine
        self._save(self.data)
        return True


SIGN_IN_ERRORS = {
    "email": "กรุณากรอกอีเมลให้ถูกต้อง เช่น name@example.com",
    "password": "อีเมลหรือรหัสผ่านไม่ถูกต้อง กรุณาตรวจสอบกับผู้พัฒนา (รหัสผ่านใช้ได้กับอีเมลนี้ บนเครื่องนี้เท่านั้น"
                f" · ลายนิ้วมือคีย์ของโปรแกรม {key_fingerprint()} ต้องตรงกับในโปรแกรมสร้างรหัสผ่าน)",
}


def request_text(lic: License, email: str = "") -> str:
    """What the user sends the developer for a password: e-mail, หมายเลขเครื่อง and the renewal number."""
    e = email_of(email) or lic.user or "(อีเมลของท่าน)"
    return f"{PRODUCT} อีเมล {e} หมายเลขเครื่อง {lic.machine} ครั้งที่ต่ออายุ {lic.request_n}"


def user_text(lic: License) -> str:
    """Who uses the program on this computer (the start screen's panel)."""
    if lic.signed_in:
        return f"ผู้ใช้: {lic.user}"
    if lic.elsewhere:
        return "ลงทะเบียนไว้กับเครื่องอื่น"
    return "ยังไม่ได้ลงทะเบียนผู้ใช้"


def badge_text(lic: License) -> tuple:
    """(text, colour) of the badge on the start screen."""
    if PASSWORD and lic.elsewhere:
        return "🔑 ใช้ได้เฉพาะเครื่องที่ลงทะเบียน", "#DC2626"
    if lic.expired:
        return "🔑 หมดอายุการใช้งาน", "#DC2626"
    color = "#B45309" if lic.days_left <= WARN_DAYS else "#15803D"
    return f"🔑 ใช้ได้ถึง {thai_date(lic.until, short=True)} · เหลือ {lic.days_left:,} วัน", color


def _dialog(lic: License, parent=None, warning: bool = False):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                                   QPushButton, QVBoxLayout)

    class ExpiredDialog(QDialog):
        def __init__(self):
            super().__init__(parent)
            self.setWindowTitle(f"{PRODUCT} — " + ("ใกล้หมดอายุการใช้งาน" if warning else "หมดอายุการใช้งาน"))
            self.setFixedWidth(540)
            self.setStyleSheet("QDialog, QLabel { background: white; color: #0F2A44; font-size: 11pt; }"
                               "QLineEdit { background:white; color:#0F2A44; border:1px solid #C9CED6;"
                               " border-radius:5px; padding:5px; font-size:13pt; }")
            lay = QVBoxLayout(self)
            lay.setContentsMargins(24, 20, 24, 18)
            head = (f"อายุการใช้งานจะหมดในอีก {lic.days_left} วัน (วันที่ {thai_date(lic.until)})"
                    if warning else "ใช้ได้เฉพาะเครื่องที่ลงทะเบียนไว้" if lic.elsewhere else "หมดอายุการใช้งาน")
            title = QLabel(head)
            title.setAlignment(Qt.AlignCenter)
            title.setWordWrap(True)
            title.setStyleSheet(f"font-size:17pt; font-weight:bold; color:{'#B45309' if warning else '#DC2626'};")
            title.ensurePolished()
            title.setMinimumHeight(int(title.heightForWidth(540 - 48) * 1.2) + 8)
            lay.addWidget(title)
            msg = QLabel(("โปรแกรม WANICNSURVEY ทดลองใช้ได้ 1 เดือน นับจากวันที่เริ่มใช้งานครั้งแรก "
                          if lic.renewals == 0 and TRIAL_MONTHS < 12 else
                          "โปรแกรม WANICNSURVEY ใช้งานได้ครั้งละ 1 ปี ")
                         + "(ติดตั้งทับหรือติดตั้งใหม่ ยังนับต่อเนื่อง) "
                         + ("เมื่อครบกำหนด โปรแกรมจะหยุดทำงาน " if warning else "")
                         + "หากต้องการใช้งานต่อ กรุณาแจ้ง<b>อีเมล</b>และ<b>หมายเลขเครื่อง</b>ด้านล่างแก่ผู้พัฒนา "
                         "เพื่อขอ<b>รหัสผ่าน</b> — อีเมล หมายเลขเครื่อง และรหัสผ่าน ใช้ได้กับเครื่องนี้เครื่องเดียว "
                         "รหัสผ่านใช้ได้ 1 ปี (ต่ออายุได้ปีละ 1 ครั้ง) เมื่อครบกำหนดต้องขอใหม่ทุกปี")
            msg.setWordWrap(True)
            msg.setAlignment(Qt.AlignCenter)
            msg.ensurePolished()
            msg.setMinimumHeight(int(msg.heightForWidth(540 - 48) * 1.3) + 16)   # Thai marks above and below
            lay.addWidget(msg)
            idl = QLabel(f"หมายเลขเครื่อง<br><b style='font-size:20pt; color:#1D4ED8'>{lic.machine}</b><br>"
                         f"ครั้งที่ต่ออายุ <b>{lic.request_n}</b>")
            idl.setAlignment(Qt.AlignCenter)
            idl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            idl.setStyleSheet("background:#EFF6FF; border:1px solid #BFDBFE; border-radius:8px; padding:8px;")
            lay.addWidget(idl)
            mrow = QHBoxLayout()
            mrow.addStretch(1)
            cp = QPushButton("📋 คัดลอก")
            cp.setToolTip("คัดลอกอีเมล หมายเลขเครื่อง และครั้งที่ต่ออายุ เพื่อส่งให้ผู้พัฒนาทาง LINE")

            def _copy():
                from PySide6.QtWidgets import QApplication
                QApplication.clipboard().setText(request_text(lic, self.user.text()))
                cp.setText("✓ คัดลอกแล้ว")
            cp.clicked.connect(_copy)
            mrow.addWidget(cp)
            mrow.addStretch(1)
            lay.addLayout(mrow)
            contact = QLabel(f"ติดต่อผู้พัฒนา โทร <b>{CONTACT_PHONE}</b> · "
                             f"<a href='{CONTACT_LINE}'>LINE</a>")
            contact.setOpenExternalLinks(True)
            contact.setAlignment(Qt.AlignCenter)
            lay.addWidget(contact)
            lay.addWidget(QLabel("ผู้ใช้ (อีเมล):"))
            self.user = QLineEdit(lic.user)
            self.user.setPlaceholderText("name@example.com")
            lay.addWidget(self.user)
            lay.addWidget(QLabel("รหัสผ่าน (จากผู้พัฒนา):"))
            self.code = QLineEdit(lic.saved_password)
            self.code.setEchoMode(QLineEdit.Password)
            self.code.setPlaceholderText("รหัสผ่านที่ได้รับ")
            lay.addWidget(self.code)
            self.keep = QCheckBox("จำผู้ใช้และรหัสผ่าน")
            self.keep.setChecked(lic.remember or not lic.user)
            lay.addWidget(self.keep)
            self.error = QLabel("")
            self.error.setStyleSheet("color:#DC2626;")
            lay.addWidget(self.error)
            row = QHBoxLayout()
            ok = QPushButton("ยืนยันรหัสผ่าน")
            ok.setStyleSheet("background:#C9A14A; color:white; border:none; border-radius:6px; padding:7px 14px;")
            ok.clicked.connect(self.try_code)
            row.addWidget(ok)
            later = QPushButton("ใช้งานต่อ" if warning else "ปิดโปรแกรม")
            later.clicked.connect(self.reject)
            row.addWidget(later)
            lay.addLayout(row)
            self.code.returnPressed.connect(self.try_code)

        def try_code(self):
            res = lic.sign_in(self.user.text(), self.code.text(), self.keep.isChecked())
            if res in ("renewed", "signed") and not lic.expired:
                QMessageBox.information(self, PRODUCT, (
                    f"ต่ออายุแล้ว ใช้งานได้ถึงวันที่ {thai_date(lic.until)}"
                    " — เมื่อครบกำหนด กรุณาขอรหัสผ่านใหม่สำหรับปีถัดไป") if res == "renewed" else
                    f"ลงทะเบียนผู้ใช้ {lic.user} บนเครื่องนี้แล้ว ใช้งานได้ถึงวันที่ {thai_date(lic.until)}")
                self.accept()
            elif res in ("renewed", "signed"):
                self.error.setText(f"รหัสผ่านนี้เป็นของปีปัจจุบัน — กรุณาขอรหัสผ่านต่ออายุ ครั้งที่ {lic.request_n}")
            else:
                self.error.setText(SIGN_IN_ERRORS[res])

    return ExpiredDialog()


END_TITLE = "ครบกำหนดการใช้งาน 1 ปี"


def end_text(lic: License) -> str:
    return (f"โปรแกรม {PRODUCT} ใช้งานได้ 1 ปี นับจากวันที่เริ่มใช้งานครั้งแรก "
            f"({thai_date(lic.start) if lic.start else '-'}) และครบกำหนดเมื่อ {thai_date(lic.until)} แล้ว\n"
            f"ติดตั้งทับหรือติดตั้งใหม่ไม่เริ่มนับใหม่ · ติดต่อผู้พัฒนา โทร {CONTACT_PHONE}")


def warn_text(lic: License) -> str:
    return (f"โปรแกรม {PRODUCT} ใช้งานได้ถึง {thai_date(lic.until)} (เหลือ {max(lic.days_left, 0):,} วัน)\n"
            f"ครบ 1 ปีแล้วโปรแกรมจะหยุดทำงาน · ติดต่อผู้พัฒนา โทร {CONTACT_PHONE}")


def _notice(lic: License, parent=None, warn: bool = True) -> bool:
    """No password (PASSWORD False): within the year the programs open; the last 30 days a reminder; after the
    year a notice, and the program closes."""
    if not lic.expired and not (warn and lic.days_left <= WARN_DAYS):
        return True
    from PySide6.QtWidgets import QMessageBox
    if lic.expired:
        QMessageBox.critical(parent, f"{PRODUCT} — {END_TITLE}", end_text(lic))
        return False
    QMessageBox.information(parent, f"{PRODUCT} — อายุการใช้งาน", warn_text(lic))
    return True


def require(parent=None, lic: License | None = None, warn: bool = True) -> bool:
    """False when the year is up and no renewal code was given (the program
    then closes). ``warn``: show the 30-day reminder (the start screen only)."""
    lic = lic or License()
    if not PASSWORD:
        return _notice(lic, parent, warn)
    if lic.expired:
        from PySide6.QtWidgets import QDialog
        return _dialog(lic, parent).exec() == QDialog.Accepted
    if warn and lic.days_left <= WARN_DAYS:
        _dialog(lic, parent, warning=True).exec()
    return True
