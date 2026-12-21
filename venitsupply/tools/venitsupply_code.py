# SPDX-License-Identifier: GPL-3.0-or-later
"""เครื่องมือผู้พัฒนา: รหัสผ่านต่ออายุพัสดุเวนิช (VENIT SUPPLY) สำหรับอีเมลผู้ใช้บนเครื่องหนึ่ง
(คัดแบบมาจาก venitsupply/tools/venitsupply_code.py — คนละชื่อโปรแกรม รหัสจึงใช้ข้ามกันไม่ได้).

    python venitsupply/tools/venitsupply_code.py <หมายเลขเครื่อง VS-XXXX-XXXX> <อีเมลผู้ใช้> <ครั้งที่> --key <คีย์>
    python venitsupply/tools/venitsupply_code.py <หมายเลขเครื่อง> <อีเมล> <ครั้งที่> --password <คำที่ตั้งเอง> --key <คีย์>

Owner, 8 Dec: the user sends his e-mail, หมายเลขเครื่อง and ครั้งที่ (shown on the home page and in the
expiry window); the developer gives the password — the one printed here, or with ``--password`` a word he
picks, printed with its check «word-XXXX» (the user types the whole of it). The password works only for
that e-mail on that computer and that number: ครั้งที่ of this year signs the user in, the next one (in the
last 30 days) opens another year.

The older form (the installation's ID, no user) is still made with ``--old``:

    python venitsupply/tools/venitsupply_code.py <รหัสเครื่องเดิม> <ครั้งที่ต่ออายุ> --old --key <คีย์>

The key is the READWANICN_LICENSE_KEY secret the installer was built with (without it, the development key
of runs from source).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from venitsupply.license import custom_password, password_for, renewal_code  # noqa: E402


def main(argv=None) -> str:
    ap = argparse.ArgumentParser(description="ผู้ใช้และรหัสผ่านต่ออายุ พัสดุเวนิช")
    ap.add_argument("args", nargs="+", help="หมายเลขเครื่อง ผู้ใช้ ครั้งที่ต่ออายุ (หรือ --old: รหัสเครื่อง ครั้งที่)")
    ap.add_argument("--key", default=None, help="คีย์ที่ใช้ตอนสร้างตัวติดตั้ง")
    ap.add_argument("--old", action="store_true", help="รหัสต่ออายุแบบเดิม (รหัสเครื่องของการติดตั้ง)")
    ap.add_argument("--password", default=None, help="รหัสผ่านที่ผู้พัฒนาตั้งเอง (จะต่อท้ายด้วยรหัสตรวจ 4 ตัว)")
    a = ap.parse_args(argv)
    if a.old:
        install_id, n = a.args[0], int(a.args[-1])
        out = renewal_code(install_id, n, a.key)
        print(out)
        return out
    if len(a.args) < 3:
        ap.error("ใส่ หมายเลขเครื่อง อีเมลผู้ใช้ ครั้งที่ต่ออายุ")
    machine, n = a.args[0], int(a.args[-1])
    user = " ".join(a.args[1:-1])
    if "@" in user:
        user = "".join(user.split()).lower()
    out = (custom_password(machine, user, n, a.password, a.key) if a.password
           else password_for(machine, user, n, a.key))
    print(f"หมายเลขเครื่อง {machine}\nผู้ใช้ (อีเมล) {' '.join(user.split())}\nรหัสผ่าน     {out}\nครั้งที่      {n}")
    return out


if __name__ == "__main__":
    main()
