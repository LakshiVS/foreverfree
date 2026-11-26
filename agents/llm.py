"""One structured call to Claude per agent decision, logged so every round can be replayed.

The agents never run tools or commands: each call returns a JSON object validated against a
Pydantic schema, and Python decides what to do with it (requirement A10). Every request and
response is written to logs/agents/<session>/NNN_<role>.json. With FOREVERFREE_REPLAY=<session>
the same calls are answered from those logs instead of the API, so a round can be re-run
exactly. Tests use FakeLLM.

The API key is read from the environment (ANTHROPIC_API_KEY) by the SDK; it is never stored.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
from pathlib import Path
from typing import Callable, TypeVar

from pydantic import BaseModel, ValidationError

ROOT = Path(__file__).resolve().parents[1]
LOG_ROOT = ROOT / "logs" / "agents"
MODEL = "claude-opus-5-5"
T = TypeVar("T", bound=BaseModel)


KEYCHAIN_SERVICE = "anthropic-api-key"


def keychain_key() -> str | None:
    """The API key from the macOS Keychain item 'anthropic-api-key', if there is one. Never logged."""
    import subprocess
    try:
        r = subprocess.run(["security", "find-generic-password", "-a", os.environ.get("USER", ""),
                            "-s", KEYCHAIN_SERVICE, "-w"], capture_output=True, text=True, timeout=10)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() or None if r.returncode == 0 else None


AGENT_FILES = ["agents/llm.py", "agents/roles.py", "agents/review.py", "agents/reporting.py",
               "agents/live.py", "agents/benchmark.py", "agents/faults.py"]


def agent_code_version() -> dict:
    """SHA-256 of each agent file (prompts, schemas, validation rules, scoring). These files are
    outside the protocol lock (tools/lock.py); this record ties every logged call and every result
    to the exact agent code that produced it."""
    files = {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in AGENT_FILES if (ROOT / f).exists()}
    combined = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()[:16]
    from agents.roles import PROMPT_VERSION
    return {"prompt_version": PROMPT_VERSION, "agent_code_sha": combined, "files": files}


class AgentError(RuntimeError):
    """The model refused, or its answer failed validation twice."""


def _digest(system: str, user: str, schema: type[BaseModel]) -> str:
    blob = json.dumps([system, user, schema.model_json_schema()], sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


class LLM:
    """Claude via the Messages API, structured output, adaptive thinking, logged."""

    def __init__(self, session: str | None = None, effort: str = "high"):
        self.session = session or _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        self.dir = LOG_ROOT / self.session
        self.effort = effort
        self.n = 0
        self.replay = os.environ.get("FOREVERFREE_REPLAY")
        self._client = None
        self._used: set[str] = set()
        self.usage = {"input_tokens": 0, "output_tokens": 0, "calls": 0}
        self.models: dict[str, int] = {}   # model that actually answered -> calls (server-side fallback)
        self.replayed = 0

    @property
    def client(self):
        if self._client is None:
            import anthropic
            key = None if os.environ.get("ANTHROPIC_API_KEY") else keychain_key()
            # environment (or an `ant auth login` profile) first; else the macOS Keychain item
            self._client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()
        return self._client

    def _replayed(self, role: str, digest: str) -> dict | None:
        if not self.replay:
            return None
        for f in sorted((LOG_ROOT / self.replay).glob(f"*_{role}.json")):
            rec = json.loads(f.read_text())
            if rec["digest"] == digest and f.name not in self._used and not rec["rule_violations"]:
                self._used.add(f.name)
                return rec["output"]
        raise AgentError(f"replay {self.replay}: no logged {role} call matches this prompt")

    def ask(self, role: str, system: str, user: str, schema: type[T],
            check: Callable[[T], list[str]] | None = None) -> T:
        """Ask once; if the answer breaks a code-level rule, ask once more with the reasons."""
        digest = _digest(system, user, schema)
        cached = self._replayed(role, digest)
        if cached is not None:
            self.replayed += 1
            return schema.model_validate(cached)
        messages = [{"role": "user", "content": user}]
        for attempt in (1, 2):
            out, meta = self._call(system, messages, schema)
            problems = check(out) if check else []
            self._log(role, system, messages, out, meta, digest, problems)
            if not problems:
                return out
            if attempt == 2:
                raise AgentError(f"{role}: answer broke the rules twice: {problems}")
            messages = messages + [
                {"role": "assistant", "content": out.model_dump_json()},
                {"role": "user", "content": "That answer cannot be used:\n- " + "\n- ".join(problems)
                 + "\nReturn a corrected answer in the same format."}]
        raise AssertionError("unreachable")

    def _call(self, system: str, messages: list, schema: type[T]) -> tuple[T, dict]:
        import anthropic
        try:
            r = self.client.beta.messages.parse(
                model=MODEL, max_tokens=16000, system=system, messages=messages,
                output_format=schema, output_config={"effort": self.effort},
                betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        except anthropic.RateLimitError as e:
            raise AgentError(f"rate limited ({e.status_code}); try again later") from e
        except anthropic.APIStatusError as e:
            raise AgentError(f"API error {e.status_code}: {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise AgentError("could not reach the API") from e
        if r.stop_reason == "refusal":
            raise AgentError(f"refused: {getattr(r.stop_details, 'category', None)}")
        if r.stop_reason == "max_tokens" or r.parsed_output is None:
            raise AgentError(f"no complete answer (stop_reason {r.stop_reason})")
        self.usage["input_tokens"] += r.usage.input_tokens
        self.usage["output_tokens"] += r.usage.output_tokens
        self.usage["calls"] += 1
        self.models[r.model] = self.models.get(r.model, 0) + 1
        return r.parsed_output, {"model": r.model, "request_id": r._request_id,
                                 "usage": {"input": r.usage.input_tokens, "output": r.usage.output_tokens}}

    def meta(self) -> dict:
        """For every saved result: which model answered (and whether a fallback did), and the code version."""
        v = agent_code_version()
        return {"session": self.session, "requested_model": MODEL, "models_used": dict(self.models),
                "fallback_used": any(not m.startswith(MODEL) and m != "fake" for m in self.models),
                "replayed_calls": self.replayed, "usage": dict(self.usage),
                "prompt_version": v["prompt_version"], "agent_code_sha": v["agent_code_sha"]}

    def _log(self, role, system, messages, out, meta, digest, problems):
        self.dir.mkdir(parents=True, exist_ok=True)
        self.n += 1
        rec = {"n": self.n, "role": role, "digest": digest, "time": _dt.datetime.now().isoformat(timespec="seconds"),
               "system": system, "messages": messages, "output": out.model_dump(), "meta": meta,
               "rule_violations": problems, "agent_code": agent_code_version()}
        (self.dir / f"{self.n:03d}_{role}.json").write_text(json.dumps(rec, indent=2, default=str))


class FakeLLM(LLM):
    """Offline stand-in for tests: answers come from a function of (role, prompt)."""

    def __init__(self, answer: Callable[[str, str, str], dict], session: str = "test"):
        super().__init__(session)
        self.answer = answer
        self.dir = Path(os.environ.get("FOREVERFREE_TEST_LOGS", "/tmp")) / "foreverfree-agent-test" / session

    def _call(self, system, messages, schema):
        role = system.split("\n", 1)[0]
        data = self.answer(role, messages[-1]["content"], system)
        try:
            return schema.model_validate(data), {"model": "fake"}
        except ValidationError as e:
            raise AgentError(f"fake answer invalid: {e}") from e
