# SPDX-License-Identifier: GPL-3.0-or-later
"""The developer's tool: the user name and password WANICNSURVEY asks for when a year of use is up.

    python tools/wanicnsurvey_code.py <หมายเลขเครื่อง WN-XXXX-XXXX> <ผู้ใช้> <ครั้งที่ต่ออายุ> --key <คีย์>

The user reads หมายเลขเครื่อง and ครั้งที่ต่ออายุ from the expiry window; the developer chooses the user name
(a person's or a company's name) and gives the user both the name and the password printed here. The
password works only on that computer, for that name and that renewal.

The older form (the installation's ID, no user) is still made with ``--old``:

    python tools/wanicnsurvey_code.py <รหัสเครื่องเดิม> <ครั้งที่ต่ออายุ> --old --key <คีย์>

The key is the READWANICN_LICENSE_KEY secret the installer was built with (without it, the development key
of runs from source).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "launcher"))

from wanic_license import password_for, renewal_code  # noqa: E402


def main(argv=None) -> str:
    ap = argparse.ArgumentParser(description="ผู้ใช้และรหัสผ่านต่ออายุ WANICNSURVEY")
    ap.add_argument("args", nargs="+", help="หมายเลขเครื่อง ผู้ใช้ ครั้งที่ต่ออายุ (หรือ --old: รหัสเครื่อง ครั้งที่)")
    ap.add_argument("--key", default=None, help="คีย์ที่ใช้ตอนสร้างตัวติดตั้ง")
    ap.add_argument("--old", action="store_true", help="รหัสต่ออายุแบบเดิม (รหัสเครื่องของการติดตั้ง)")
    a = ap.parse_args(argv)
    if a.old:
        install_id, n = a.args[0], int(a.args[-1])
        out = renewal_code(install_id, n, a.key)
        print(out)
        return out
    if len(a.args) < 3:
        ap.error("ใส่ หมายเลขเครื่อง ผู้ใช้ ครั้งที่ต่ออายุ")
    machine, n = a.args[0], int(a.args[-1])
    user = " ".join(a.args[1:-1])
    out = password_for(machine, user, n, a.key)
    print(f"หมายเลขเครื่อง {machine}\nผู้ใช้       {' '.join(user.split())}\nรหัสผ่าน     {out}\nครั้งที่ต่ออายุ {n}")
    return out


if __name__ == "__main__":
    main()
