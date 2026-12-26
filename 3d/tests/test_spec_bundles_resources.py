"""Every data folder the program reads must ship in the Windows build (ingetrazo.spec ``datas``).

2026.12.26.1: resources/standards (Ss/S1 by district) was left out, so the BOQ and the drawing export
failed on the owner's computer with FileNotFoundError. A folder under resources/ that the code reads and the
spec does not list now fails here, before an installer is built."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _spec_sources():
    s = (ROOT / "ingetrazo.spec").read_text(encoding="utf-8")
    return set(re.findall(r"\(\s*'(resources/[^']+)'", s))


def _covered(folder, sources):
    for src in sources:
        base = src.split("*")[0].rstrip("/")
        if folder == base or folder.startswith(base + "/") or (("*" in src) and folder == base.rsplit("/", 1)[0]
                                                               if base.endswith(".") else False):
            return True
        if "*" in src and src.rsplit("/", 1)[0] == folder:
            return True
    return False


def test_every_resource_folder_the_code_reads_is_bundled():
    sources = _spec_sources()
    code = "\n".join(p.read_text(encoding="utf-8", errors="ignore")
                     for d in ("core", "plugins") for p in (ROOT / d).glob("*.py"))
    read = set(re.findall(r'"resources"((?: / "[^"]+")+)', code))
    folders = {"resources/" + re.findall(r'"([^"]+)"', r)[0] for r in read}
    folders.add("resources/standards")
    missing = [f for f in sorted(folders) if (ROOT / f).is_dir() and not _covered(f, sources)]
    assert not missing, missing


def test_the_seismic_table_ships_with_the_build():
    assert _covered("resources/standards", _spec_sources())
    assert (ROOT / "resources" / "standards" / "mpy1301_ss_s1.json").is_file()
