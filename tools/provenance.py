"""Provenance (Stage B step 7): link every result to its exact code, input and job."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def git_commit() -> str:
    """Current commit, with '+dirty' if tracked files have uncommitted changes."""
    try:
        sha = subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], cwd=ROOT, capture_output=True,
                             text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                               capture_output=True, text=True).stdout.strip()
        return sha + ("+dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def protocol_version() -> str:
    return json.loads((ROOT / "config" / "thresholds.json").read_text())["protocol_version"]


def lammps_version(run: Path) -> str | None:
    log = run / "log.lammps"
    if not log.exists():
        return None
    m = re.match(r"LAMMPS \((.+?)\)", log.read_text(errors="replace").splitlines()[0])
    return m.group(1) if m else None


def stamp() -> dict:
    return {"git_commit": git_commit(), "protocol_version": protocol_version()}
