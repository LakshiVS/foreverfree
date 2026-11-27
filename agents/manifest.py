"""Machine-readable manifest of one agent session (PROTOCOL 0.4.6, section 9.7).

Built from the call logs in logs/agents/<session>/ (written by agents/llm.py), so it records only
what actually happened: requested and answering model, fallback use, a SHA-256 of each role's
system prompt, the agent code hash, the protocol version, input hashes given by the caller, and per
call its time, prompt digest, token usage, rule violations and a hash of the output. It ends with
the command that replays the session from its logs.

  python -m agents.manifest <session> [<session> ...]     # results/manifests/<session>.json
  python -m agents.manifest --all
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "logs" / "agents"
OUT = ROOT / "results" / "manifests"


def _h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def protocol_version() -> str:
    return json.loads((ROOT / "config" / "thresholds.json").read_text()).get("protocol_version", "?")


def build(session: str, inputs: dict | None = None) -> Path:
    d = LOGS / session
    calls = [json.loads(f.read_text()) for f in sorted(d.glob("*.json"))]
    if not calls:
        raise SystemExit(f"no logged calls in {d}")
    from agents.llm import MODEL
    models = sorted({(c.get("meta") or {}).get("model", "?") for c in calls})
    prompts = {}
    for c in calls:
        prompts.setdefault(c["role"], _h(c["system"]))
    codes = sorted({c["agent_code"]["agent_code_sha"] for c in calls if c.get("agent_code")})
    m = {
        "session": session,
        "requested_model": MODEL,
        "answering_models": models,
        "fallback_used": any(not m.startswith(MODEL) and m != "fake" for m in models),
        "prompt_sha256_by_role": prompts,
        "prompt_version": sorted({c["agent_code"]["prompt_version"] for c in calls if c.get("agent_code")}),
        "agent_code_sha": codes,
        "protocol_version": protocol_version(),
        "inputs_sha256": inputs or {},
        "calls": [{"n": c["n"], "role": c["role"], "time": c["time"], "prompt_digest": c["digest"],
                   "request_id": (c.get("meta") or {}).get("request_id"),
                   "model": (c.get("meta") or {}).get("model"), "usage": (c.get("meta") or {}).get("usage"),
                   "rule_violations": c["rule_violations"],
                   "output_sha256": _h(json.dumps(c["output"], sort_keys=True))} for c in calls],
        "replay": f"FOREVERFREE_REPLAY={session} <the same command>   (answers come from {d.relative_to(ROOT)})",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / f"{session}.json"
    p.write_text(json.dumps(m, indent=2) + "\n")
    return p


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sessions", nargs="*")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args(argv)
    sessions = sorted(p.name for p in LOGS.iterdir() if p.is_dir()) if a.all else a.sessions
    for s in sessions:
        print(build(s))


if __name__ == "__main__":
    main()
