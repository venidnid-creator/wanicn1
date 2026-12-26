"""Saves start in a folder the user can write and find (owner 26 Dec: «pdf รายการคำนวณ บันทึกไม่พบว่า มีไฟล์»)."""
import os
from pathlib import Path

from core import wanic_savedir as SD


def test_a_bare_name_gets_a_writable_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    p = SD.default_path("เล่ม.pdf")
    assert os.path.isabs(p) and Path(p).parent == tmp_path


def test_a_full_path_is_kept():
    assert SD.default_path("/x/y.pdf") == "/x/y.pdf"


def test_the_program_folder_is_left_for_documents(tmp_path, monkeypatch):
    prog = tmp_path / "Program Files" / "WANICNSURVEY" / "launcher"
    prog.mkdir(parents=True)
    home = tmp_path / "home"
    (home / "Documents").mkdir(parents=True)
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "Program Files"))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.chdir(prog)
    assert SD.needs_move()
    got = SD.ensure()
    assert Path(got) == home / "Documents" / "WANICNSURVEY"
    assert Path(os.getcwd()) == home / "Documents" / "WANICNSURVEY"
    assert Path(SD.default_path("a.pdf")).parent == home / "Documents" / "WANICNSURVEY"
