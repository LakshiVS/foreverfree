"""Locked files (Stage B step 6): protocol, thresholds, checks, angle code and tests.

`verify()` runs in CI (tests/test_lock.py) and at orchestrator start-up: if any locked
file changed without a human re-locking it, everything stops. Hashes detect changes;
the orchestrator additionally runs agents without write access to these paths.

  python -m tools.lock verify
  python -m tools.lock update     # human only, after a reviewed change + PROTOCOL changelog entry
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "config" / "locked.sha256.json"
LOCKED = ["PROTOCOL.md", "config/thresholds.json", "tools/checks.py", "tools/contact_angle.py",
          "tools/lock.py", "tests/*.py", "tests/known_answers/*", "data/candidates.csv",
          # PROTOCOL 0.4.6 section 9.7: agent code (prompts, schemas, validation, scoring) and frozen evaluation sets
          "agents/*.py", "data/faults_v3/*", "data/engineer_eval/*", "data/engineer_eval_v2/*",
          "data/reporter_eval/*"]


def locked_files() -> list[Path]:
    out = []
    for pat in LOCKED:
        out += sorted(p for p in ROOT.glob(pat) if p.is_file())
    return out


def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def current() -> dict[str, str]:
    return {str(p.relative_to(ROOT)): digest(p) for p in locked_files()}


def verify() -> list[str]:
    """Return a list of problems; empty means every locked file matches the manifest."""
    want = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    have = current()
    problems = [f"changed: {k}" for k in have if k in want and have[k] != want[k]]
    problems += [f"not in manifest: {k}" for k in have if k not in want]
    problems += [f"missing: {k}" for k in want if k not in have]
    return problems


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("cmd", choices=["verify", "update"])
    a = p.parse_args(argv)
    if a.cmd == "update":
        MANIFEST.write_text(json.dumps(current(), indent=2) + "\n")
        print(f"locked {len(current())} files")
    else:
        bad = verify()
        print("\n".join(bad) if bad else "all locked files match")
        raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
