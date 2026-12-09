# SPDX-License-Identifier: GPL-3.0-or-later
"""One year of use from the first start; after that the program asks for
a renewal code from the developer, which opens another year.

The code is bound to this installation's ID and to the renewal number, so
a code given to one office does not open another or open a second year.
It is ``HMAC-SHA256(key, "<id>:<n>")`` cut to 12 hex digits; the key is
written into ``_license_key.py`` when the installer is built (from a
secret of the build, not from the repository), and the developer makes
codes with ``tools/readwanicn_code.py`` and the same key.

This is a reminder to renew, not copy protection: someone who deletes the
program's settings, or edits it, can get round it.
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

PERIOD_DAYS = 365
WARN_DAYS = 30
CONTACT_PHONE = "093-5838348"
CONTACT_LINE = "https://line.me/ti/p/E-p-C9tCEx"

try:                                   # written by the build
    from ._license_key import KEY as _KEY
except ImportError:                    # running from source
    _KEY = "readwanicn-development-key"


THAI_MONTHS = ("มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน", "กรกฎาคม", "สิงหาคม",
               "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม")
THAI_MONTHS_SHORT = ("ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค.")


def thai_date(d: dt.date | None, short: bool = False) -> str:
    """18 พฤศจิกายน 2570 / 18 พ.ย. 70"""
    if d is None:
        return "—"
    if short:
        return f"{d.day} {THAI_MONTHS_SHORT[d.month - 1]} {(d.year + 543) % 100:02d}"
    return f"{d.day} {THAI_MONTHS[d.month - 1]} {d.year + 543}"


def state_file() -> Path:
    base = os.environ.get("APPDATA") or os.path.join(Path.home(), ".config")
    return Path(base) / "ReadWanicn2027" / "license.json"


def backup_files(path: Path) -> list:
    """Other places the year is kept, so that an update, a reinstall or a cleaned settings folder
    never starts a new year: beside the local application data, and the registry on Windows."""
    base = os.environ.get("LOCALAPPDATA") or os.path.join(Path.home(), ".local", "share")
    out = [Path(base) / "ReadWanicn2027" / "license-backup.json"]
    return [b for b in out if b.resolve() != Path(path).resolve()]


REG_KEY = r"Software\ReadWanicn2027"


def _reg_read() -> dict | None:
    if os.name != "nt" or os.environ.get("READWANICN_NO_REGISTRY"):
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY) as k:
            return json.loads(winreg.QueryValueEx(k, "license")[0])
    except (OSError, ValueError):
        return None


def _reg_write(data: dict) -> None:
    if os.name != "nt" or os.environ.get("READWANICN_NO_REGISTRY"):
        return
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_KEY) as k:
            winreg.SetValueEx(k, "license", 0, winreg.REG_SZ, json.dumps(data))
    except OSError:
        pass


def _valid(data) -> bool:
    return isinstance(data, dict) and {"id", "until", "n"} <= set(data)


def _best(records: list) -> dict | None:
    """The record to keep: the most renewals, then the earliest start (a fresh year made by a lost
    file never wins over the real first installation)."""
    good = [r for r in records if _valid(r)]
    if not good:
        return None
    return max(good, key=lambda r: (int(r.get("n", 0)), [-ord(c) for c in str(r.get("start", "9999"))]))


def renewal_code(install_id: str, n: int, key: str | None = None) -> str:
    digest = hmac.new((key or _KEY).encode(), f"{install_id.upper()}:{n}".encode(),
                      hashlib.sha256).hexdigest()[:12].upper()
    return "-".join(digest[i:i + 4] for i in range(0, 12, 4))


def _clean(code: str) -> str:
    return "".join(c for c in str(code or "").upper() if c.isalnum())


PRODUCT = "ReadWanicn2027"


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
    """หมายเลขเครื่อง «WN-XXXX-XXXX» -- the same number WANICNSURVEY shows on the same computer
    (owner, 9 Dec «ให้เหมือน wanicnsurvey»)."""
    g = (guid if guid is not None else _machine_guid()).strip().lower()
    d = hashlib.sha256(f"WANICNSURVEY:{g}".encode()).hexdigest()[:8].upper()
    return f"WN-{d[:4]}-{d[4:]}"


def _user(name: str) -> str:
    return " ".join(str(name or "").split()).upper()


def email_of(text: str) -> str:
    return "".join(str(text or "").split()).lower()


def valid_email(text: str) -> bool:
    e = email_of(text)
    if e.count("@") != 1:
        return False
    name, _, host = e.partition("@")
    return bool(name) and "." in host and not host.startswith(".") and not host.endswith(".")


def password_for(machine: str, user: str, n: int, key: str | None = None) -> str:
    """The developer's password of ``user`` on computer ``machine`` for renewal ``n`` (a WANICNSURVEY
    password does not open ReadWanicn2027)."""
    digest = hmac.new((key or _KEY).encode(), f"{PRODUCT}:{_clean(machine)}:{_user(user)}:{n}".encode(),
                      hashlib.sha256).hexdigest()[:12].upper()
    return "-".join(digest[i:i + 4] for i in range(0, 12, 4))


def _check(machine: str, user: str, n: int, word: str, key: str | None = None) -> str:
    return hmac.new((key or _KEY).encode(), f"{PRODUCT}:{_clean(machine)}:{_user(user)}:{n}:{word}".encode(),
                    hashlib.sha256).hexdigest()[:4].upper()


def custom_password(machine: str, user: str, n: int, word: str, key: str | None = None) -> str:
    """The developer's own word with a check of 4 characters: «word-XXXX»."""
    w = "".join(str(word or "").split())
    return f"{w}-{_check(machine, user, n, w, key)}"


def password_ok(machine: str, user: str, n: int, pw: str, key: str | None = None) -> bool:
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
                 registry: bool | None = None):
        # the real settings file keeps backup copies (and the registry on Windows); a file given
        # explicitly (tests) keeps only the backups given with it
        self.backups = backups if backups is not None else (backup_files(state_file()) if path is None else [])
        self.registry = (path is None) if registry is None else registry
        self.path = path or state_file()
        self.today = today or dt.date.today()
        self.data = self._load()

    def _load(self) -> dict:
        """The year as first installed: from the settings file, or — when it was lost in an update,
        a reinstall or a clean-up — from its backup copies. Only a computer with none of them
        starts a new year."""
        records = []
        for f in [self.path] + list(self.backups):
            try:
                records.append(json.loads(Path(f).read_text(encoding="utf-8")))
            except (OSError, ValueError):
                pass
        if self.registry:
            records.append(_reg_read())
        data = _best(records)
        if data is None:
            data = {"id": secrets.token_hex(4).upper(), "start": self.today.isoformat(),
                    "until": (self.today + dt.timedelta(days=PERIOD_DAYS)).isoformat(), "n": 0}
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
        """หมายเลขเครื่อง of the computer this runs on."""
        m = getattr(self, "_machine", None)
        if m is None:
            try:
                m = machine_number()
            except Exception:
                m = "WN-" + self.install_id[:4] + "-" + self.install_id[4:8]
            self._machine = m
        return m

    @property
    def user(self) -> str:
        return str(self.data.get("user") or "")

    @property
    def elsewhere(self) -> bool:
        bound = str(self.data.get("bound") or "")
        return bool(bound) and _clean(bound) != _clean(self.machine)

    @property
    def signed_in(self) -> bool:
        return bool(self.user) and bool(self.data.get("bound")) and not self.elsewhere

    @property
    def remember(self) -> bool:
        return bool(self.data.get("remember"))

    @property
    def saved_password(self) -> str:
        return str(self.data.get("pw") or "") if self.remember else ""

    @property
    def request_n(self) -> int:
        """The renewal number to ask the developer's password for."""
        return self.renewals + (1 if self.days_left <= WARN_DAYS else 0)

    def sign_in(self, email: str, pw: str, remember: bool = True) -> str:
        """``"renewed"`` (another year), ``"signed"`` (this year's password), else ``"email"`` / ``"password"``."""
        if not valid_email(email):
            return "email"
        e = email_of(email)
        n = self.renewals
        if self.days_left <= WARN_DAYS and password_ok(self.machine, e, n + 1, pw):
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
        """«จำ» off: the password is not kept."""
        self.data["remember"] = False
        self.data.pop("pw", None)
        self._save(self.data)

    @property
    def until(self) -> dt.date:
        return dt.date.fromisoformat(self.data["until"])

    @property
    def start(self) -> dt.date | None:
        try:
            return dt.date.fromisoformat(self.data.get("start", ""))
        except ValueError:
            return None

    @property
    def renewals(self) -> int:
        return int(self.data.get("n", 0))

    @property
    def status(self) -> str:
        if self.expired:
            return "หมดอายุการใช้งาน"
        if self.days_left <= WARN_DAYS:
            return "ใกล้หมดอายุ"
        return "ใช้งานได้"

    @property
    def days_left(self) -> int:
        return (self.until - self.today).days

    @property
    def expired(self) -> bool:
        """The year is up, or the record was signed in on another computer (same as WANICNSURVEY)."""
        return self.days_left < 0 or self.elsewhere

    def renew(self, code: str) -> bool:
        """Another year (from today, or from the old end when it is still
        ahead) when ``code`` is the next renewal code of this installation."""
        n = int(self.data["n"]) + 1
        if not hmac.compare_digest(_clean(code), _clean(renewal_code(self.install_id, n))):
            return False
        start = max(self.today, self.until)
        self.data.update(n=n, until=(start + dt.timedelta(days=PERIOD_DAYS)).isoformat())
        self._save(self.data)
        return True


SIGN_IN_ERRORS = {
    "email": "กรุณากรอกอีเมลให้ถูกต้อง เช่น name@example.com",
    "password": "อีเมลหรือรหัสผ่านไม่ถูกต้อง กรุณาตรวจสอบกับผู้พัฒนา (รหัสผ่านใช้ได้กับอีเมลนี้ บนเครื่องนี้เท่านั้น)",
}


def request_text(lic: License, email: str = "") -> str:
    """What the user sends the developer for a password: e-mail, หมายเลขเครื่อง and the renewal number."""
    e = email_of(email) or lic.user or "(อีเมลของท่าน)"
    return f"{PRODUCT} อีเมล {e} หมายเลขเครื่อง {lic.machine} ครั้งที่ต่ออายุ {lic.request_n}"


def user_text(lic: License) -> str:
    if lic.signed_in:
        return f"ผู้ใช้: {lic.user}"
    if lic.elsewhere:
        return "ลงทะเบียนไว้กับเครื่องอื่น"
    return "ยังไม่ได้ลงทะเบียนผู้ใช้"
