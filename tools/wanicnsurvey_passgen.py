# SPDX-License-Identifier: GPL-3.0-or-later
"""โปรแกรมสร้างรหัสผ่าน WANICNSURVEY — for the developer only (owner 23 Dec «ใช้ทาง ก ทำโปรแกรมสร้างรหัสผ่านให้ผม»).

The user sends the หมายเลขเครื่อง and e-mail shown in the program's expiry window; the developer types them here
with ครั้งที่ต่ออายุ and gets the password (or his own word with its 4-character check). The password opens one
year on that computer for that e-mail and that renewal only.

The key (the READWANICN_LICENSE_KEY secret the installer is built with) is typed once and kept in this
computer's user folder (``%APPDATA%\\WANICNSURVEY-developer\\key.txt``) — never in the program, the repository or
an installer. «สร้างคีย์ใหม่» makes a fresh random key to put into the GitHub secret before the next build.

Run:  python tools/wanicnsurvey_passgen.py      (or the built wanicnsurvey-passgen.exe)
"""
from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path

if getattr(sys, "frozen", False):                       # PyInstaller: the module is bundled next to us
    sys.path.insert(0, str(Path(getattr(sys, "_MEIPASS", "."))))
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "launcher"))
import wanic_license as L  # noqa: E402

TITLE = "สร้างรหัสผ่าน WANICNSURVEY (สำหรับผู้พัฒนา)"
#: the page where the key is pasted (GitHub → Settings → Secrets → Actions → READWANICN_LICENSE_KEY)
SECRET_PAGE = "https://github.com/venidnid-creator/wanicn1/settings/secrets/actions/READWANICN_LICENSE_KEY"


def key_file() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / "WANICNSURVEY-developer" / "key.txt"


def load_key() -> str:
    try:
        return key_file().read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def save_key(key: str) -> None:
    p = key_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(key.strip() + "\n", encoding="utf-8")


def fingerprint(key: str) -> str:
    """8 characters to compare the key here with the one GitHub builds with (they cannot give the key back)."""
    import hashlib
    h = hashlib.sha256(key.strip().encode()).hexdigest()[:8].upper()
    return f"{h[:4]}-{h[4:]}"


def make(machine: str, email: str, n: int, word: str, key: str) -> str:
    """The password for this computer, e-mail and renewal number (the same as the program checks)."""
    machine = "".join(machine.split()).upper()
    user = L.email_of(email)
    if not machine or not L.valid_email(email):
        raise ValueError("ใส่หมายเลขเครื่อง และอีเมลให้ถูกต้อง")
    if n < 1:
        raise ValueError("ครั้งที่ต่ออายุต้องเป็น 1 ขึ้นไป")
    if not key:
        raise ValueError("ยังไม่ได้ใส่คีย์ — กด «ตั้งคีย์» ก่อน")
    word = word.strip()
    return L.custom_password(machine, user, n, word, key) if word else L.password_for(machine, user, n, key)


def message(machine: str, email: str, n: int, pw: str) -> str:
    """The text to send back to the user."""
    return (f"รหัสผ่าน WANICNSURVEY\n"
            f"ผู้ใช้ (อีเมล): {L.email_of(email)}\n"
            f"หมายเลขเครื่อง: {''.join(machine.split()).upper()}\n"
            f"ครั้งที่ต่ออายุ: {n}\n"
            f"รหัสผ่าน: {pw}\n"
            f"ใช้ได้ 1 ปี กับเครื่องนี้และอีเมลนี้เท่านั้น — เมื่อครบปีให้ขอรหัสผ่านใหม่")


def main() -> None:                                       # pragma: no cover - the window
    import tkinter as tk
    from tkinter import messagebox, simpledialog

    root = tk.Tk()
    root.title(TITLE)
    root.resizable(False, False)
    font = ("Tahoma", 12)
    state = {"key": load_key()}

    def row(r, label, width=34):
        tk.Label(root, text=label, font=font, anchor="w").grid(row=r, column=0, sticky="w", padx=10, pady=4)
        e = tk.Entry(root, font=font, width=width)
        e.grid(row=r, column=1, sticky="we", padx=10, pady=4)
        return e

    machine = row(0, "หมายเลขเครื่อง (WN-XXXX-XXXX)")
    email = row(1, "ผู้ใช้ (อีเมล)")
    times = row(2, "ครั้งที่ต่ออายุ", 6)
    times.insert(0, "1")
    word = row(3, "คำที่ตั้งเอง (เว้นว่างได้)")
    out = tk.Text(root, font=font, width=52, height=7)
    out.grid(row=5, column=0, columnspan=2, padx=10, pady=6)
    keyinfo = tk.Label(root, font=("Tahoma", 10), fg="#555")
    keyinfo.grid(row=6, column=0, columnspan=2, pady=(0, 4))

    def show_key_state():
        keyinfo.config(text=(f"คีย์: ตั้งไว้แล้ว · ลายนิ้วมือคีย์ {fingerprint(state['key'])}" if state["key"] else
                             "ครั้งแรก: กด «สร้างคีย์ใหม่» แล้ววางคีย์ในหน้า GitHub ที่เปิดขึ้น"),
                       fg=("#555" if state["key"] else "#B91C1C"))

    def generate():
        try:
            n = int(times.get().strip() or "1")
            pw = make(machine.get(), email.get(), n, word.get(), state["key"])
        except ValueError as e:
            messagebox.showwarning(TITLE, str(e))
            return
        out.delete("1.0", "end")
        out.insert("1.0", message(machine.get(), email.get(), n, pw))

    def copy():
        root.clipboard_clear()
        root.clipboard_append(out.get("1.0", "end").strip())
        messagebox.showinfo(TITLE, "คัดลอกข้อความแล้ว — วางส่งให้ผู้ใช้ได้เลย")

    def set_key():
        k = simpledialog.askstring(TITLE, "วางคีย์ READWANICN_LICENSE_KEY (คีย์เดียวกับที่ตั้งใน GitHub):",
                                   show="•", parent=root)
        if k and k.strip():
            state["key"] = k.strip()
            save_key(state["key"])
            show_key_state()

    def new_key():
        if state["key"] and not messagebox.askyesno(TITLE, "มีคีย์อยู่แล้ว — สร้างคีย์ใหม่แทน?\n\nต้องนำคีย์ใหม่ไปใส่ใน GitHub (Settings → Secrets → "
                                          "READWANICN_LICENSE_KEY) แล้วสร้างตัวติดตั้งใหม่ — "
                                          "ตัวติดตั้งที่สร้างด้วยคีย์เก่า จะใช้รหัสจากคีย์ใหม่ไม่ได้"):
            return
        k = secrets.token_hex(32)
        state["key"] = k
        save_key(k)
        show_key_state()
        root.clipboard_clear()
        root.clipboard_append(k)
        root.update()                                   # the clipboard keeps the key after the dialog
        messagebox.showinfo(TITLE, "สร้างคีย์ใหม่แล้ว และคัดลอกไว้แล้ว\n\n"
                                   "กด OK แล้วโปรแกรมจะเปิดหน้า GitHub ให้:\n"
                                   "1) คลิกในช่อง Value  2) กด Ctrl+V  3) กดปุ่มสีเขียว Update secret\n\n"
                                   f"คีย์เก็บไว้ในเครื่องนี้แล้วที่: {key_file()}")
        import webbrowser
        webbrowser.open(SECRET_PAGE)

    bar = tk.Frame(root)
    bar.grid(row=4, column=0, columnspan=2, pady=6)
    for text, cmd in (("สร้างรหัสผ่าน", generate), ("คัดลอกข้อความ", copy),
                      ("ตั้งคีย์", set_key), ("สร้างคีย์ใหม่", new_key)):
        tk.Button(bar, text=text, font=font, command=cmd, padx=10).pack(side="left", padx=4)
    show_key_state()
    root.mainloop()


if __name__ == "__main__":
    main()
