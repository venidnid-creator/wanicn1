"""ที่บันทึกไฟล์เริ่มต้น — owner 26 Dec (test build 2026.12.26.1): «pdf รายการคำนวณ บันทึกไม่พบว่า มีไฟล์».

The save dialogs offer a bare file name, so Windows opened them in the working folder — the program's own
folder under C:\\Program Files (…\\WANICNSURVEY\\launcher), where a program may not write: the file did not appear
where the user looked. ``ensure()`` moves the working folder, once at start, to «Documents\\WANICNSURVEY» when
the current one is the install folder or cannot be written, so every dialog with a bare name starts there."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

FOLDER = "WANICNSURVEY"


def home_dir() -> Path:
    """Documents\\WANICNSURVEY (the home folder when there is no Documents)."""
    home = Path.home()
    docs = home / "Documents"
    base = docs if docs.is_dir() else home
    return base / FOLDER


def writable(p: Path) -> bool:
    try:
        p.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=p, prefix=".wanic_w", delete=True):
            pass
        return True
    except OSError:
        return False


def _install_roots() -> list:
    roots = []
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).resolve().parent
        roots += [exe, exe.parent]
    for k in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
        v = os.environ.get(k)
        if v:
            roots.append(Path(v))
    return roots


def _inside(p: Path, root: Path) -> bool:
    try:
        p.resolve().relative_to(root.resolve())
        return True
    except (ValueError, OSError):
        return False


def needs_move(cwd: Path | None = None) -> bool:
    cwd = Path(cwd or os.getcwd())
    return any(_inside(cwd, r) for r in _install_roots()) or not writable(cwd)


def ensure() -> str:
    """Move the working folder to Documents\\WANICNSURVEY when it is the program's folder; returns it."""
    cwd = Path(os.getcwd())
    if not needs_move(cwd):
        return str(cwd)
    target = home_dir()
    if writable(target):
        os.chdir(target)
        return str(target)
    return str(cwd)


def default_path(name: str) -> str:
    """A bare file name made a full path in the folder ``ensure`` chose (a full path is kept)."""
    if os.path.isabs(name):
        return name
    base = Path(os.getcwd())
    if needs_move(base):
        base = home_dir()
        base.mkdir(parents=True, exist_ok=True)
    return str(base / name)
