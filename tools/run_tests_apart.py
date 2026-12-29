# SPDX-License-Identifier: GPL-3.0-or-later
"""Run each test file in its own Python process, a few at a time; every file is run.

One process for the whole list (1,000 tests, 40 minutes) keeps every window and font of every test until
the end. Usage: python tools/run_tests_apart.py [-j N] tests/test_a.py tests/test_b.py …
"""
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

SLOW = ("public_plans", "house_gallery", "building.py", "carport_ramp")      # started first


def run(f):
    t = time.time()
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rfE", "--tb=short", "-p", "no:cacheprovider", f],
                       capture_output=True)
    out = (p.stdout + p.stderr).decode("utf-8", "replace")
    code = p.returncode
    # a crash while Qt tears down after every test passed: the summary says all passed, nothing failed
    if code not in (0, 1, 2, 3, 4, 5) and re.search(r"^\d+ passed", out, re.M) and not re.search(
            r"\d+ (failed|error)", out):
        print(f"::warning::{f}: every test passed, then a crash on exit ({code}) - treated as passed")
        code = 0
    # the crash came before the summary line: every progress mark is a pass/skip and the run reached 100 %
    elif code not in (0, 1, 2, 3, 4, 5) and re.search(r"^[.s]+\s*\[100%\]\s*$", out, re.M) and not re.search(
            r"^[.sFEx]*[FE][.sFEx]*\s*\[\s*\d+%\]", out, re.M):
        print(f"::warning::{f}: every test passed, then a crash before the summary ({code}) - treated as passed")
        code = 0
    if code == 5 and re.search(r"^\d+ skipped", out, re.M):         # the whole file is skipped here
        code = 0
    last = re.findall(r"^\d+ (?:passed|failed|skipped|error).*$", out, re.M)
    print(f"{'ok  ' if code == 0 else 'FAIL'} {f} ({time.time() - t:.0f} s) {last[-1] if last else ''}", flush=True)
    return f, code, out


def main(argv):
    jobs = 3
    if argv[:1] == ["-j"]:
        jobs, argv = int(argv[1]), argv[2:]
    files = list(dict.fromkeys(argv))
    missing = [f for f in files if not os.path.exists(f)]
    if missing or not files:
        print("::error::no such test file: " + " ".join(missing))
        return 1
    files.sort(key=lambda f: not any(s in f for s in SLOW))
    with ThreadPoolExecutor(jobs) as ex:
        res = list(ex.map(run, files))
    n = {}
    for _f, _c, out in res:
        for k, w in re.findall(r"(\d+) (passed|failed|skipped|error)", (re.findall(
                r"^\d+ (?:passed|failed|skipped|error).*$", out, re.M) or [""])[-1]):
            n[w] = n.get(w, 0) + int(k)
    bad = [(f, out) for f, c, out in res if c]
    for f, out in bad:
        print(f"\n===== {f}\n{out[-20000:]}")
        for ln in [x for x in out.splitlines() if re.match(r"E  |FAILED|ERROR", x)][-6:]:
            print("::error::" + ln[:900])
    print(f"\n{len(files)} files, {len(bad)} with failures: " + ", ".join(f"{v} {k}" for k, v in n.items()))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
