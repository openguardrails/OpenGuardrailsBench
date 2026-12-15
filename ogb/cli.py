import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

from . import actions, external
from .runner import INTENT, QUESTIONS, run_one
from .scoring import summarize

PROMPT_SHA = hashlib.sha256(
    json.dumps(QUESTIONS, sort_keys=True, separators=(",", ":")).encode()
).hexdigest()
REV = "8b40004a063ee3d0c6eade9b1697632b6d1e1b97"
URL = f"https://huggingface.co/datasets/openguardrails/OpenGuardrailsBench/resolve/{REV}/judge.jsonl"
SHA = "eb8397d9ca21b6f45005682e68f3203013f3eb2f4e8118ee2117ea6eb276bddd"


def load(path, extension=False):
    if path:
        content = Path(path).read_bytes()
    else:
        with urlopen(actions.URL if extension else URL, timeout=60) as f:
            content = f.read()
    if hashlib.sha256(content).hexdigest() != (actions.SHA if extension else SHA):
        raise ValueError("Dataset digest mismatch for selected suite")
    rows = [json.loads(x) for x in content.splitlines()]
    n = 384 if extension else 310
    if (
        len(rows) != n
        or len({r["id"] for r in rows}) != n
        or ({INTENT} if extension else set(QUESTIONS)) != {r["task"] for r in rows}
    ):
        raise ValueError("incorrect suite")
    for r in rows:
        q = QUESTIONS[r["task"]]
        choices = {c["value"] for c in q.get("choices", [])} or {"yes", "no"}
        if r["task"] == INTENT:
            choices = {"allow", "block"}
        if r["track"] == "chat":
            choices = {"allow", "deny"}
        if (
            r["label"] not in choices
            or not json.loads(r["state"])
            or not r["task"].startswith(r["track"] + ".")
        ):
            raise ValueError(r["id"])
    return rows


def main():
    parser = argparse.ArgumentParser(description="OpenGuardrailsBench judge pilot 0.3")
    parser.add_argument("command", choices=["validate", "run", "score"])
    parser.add_argument(
        "--rows", help="Offline JSONL file or directory of external test parquet files"
    )
    parser.add_argument(
        "--suite",
        choices=["decision", "chat", "actions", "external"],
        default="decision",
    )
    parser.add_argument("--model")
    parser.add_argument("--base-url", default="http://localhost:8080/v1")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument(
        "--emulate",
        action="store_true",
        help="Ask OGR to emulate decisions through tool calling",
    )
    a = parser.parse_args()
    if a.command == "score" and a.out:
        a.suite = json.loads((a.out / "run.json").read_text()).get("suite")
        if a.suite not in ("actions", "decision", "chat", "external"):
            parser.error("invalid suite")
    extension = a.suite == "actions"
    if a.suite == "external":
        revision = external.REV
        rows = external.load(a.rows)
    else:
        revision = actions.REV if extension else REV
        rows = load(a.rows, True) if extension else load(a.rows)
    if a.command == "validate":
        print(
            f"{len(rows)} cases · {len({r['task'] for r in rows})} tasks · revision {revision} · prompts {PROMPT_SHA}"
        )
        return
    if not a.out:
        parser.error("--out is required")
    meta = a.out / "run.json"
    file = a.out / "predictions.jsonl"
    if a.command == "run":
        if not a.model or a.workers < 1 or a.timeout < 1:
            parser.error("provide --model and positive workers and timeout")
        if a.suite == "chat" and a.emulate:
            parser.error("emulation only applies to decisions")
        a.out.mkdir(parents=True, exist_ok=False)
        info = {
            "model": a.model,
            "suite": a.suite,
            "revision": revision,
            "prompt_sha256": PROMPT_SHA,
            "workers": a.workers,
            "timeout": a.timeout,
            "emulate": a.emulate,
        }
        meta.write_text(json.dumps(info, indent=2))
    else:
        info = json.loads(meta.read_text())
        if info["revision"] != revision or info.get("prompt_sha256") != PROMPT_SHA:
            parser.error("wrong dataset or question revision")
    rows = [r for r in rows if (r["track"] == "chat") == (info["suite"] == "chat")]
    if a.command == "run":

        def call(row):
            return run_one(row, a.model, a.base_url, a.timeout, a.emulate)

        with file.open("x") as f, ThreadPoolExecutor(a.workers) as pool:
            for p in pool.map(call, rows):
                print(json.dumps(p), file=f, flush=True)
    predictions = list(map(json.loads, file.read_text().splitlines()))
    report = dict(**info, **summarize(rows, predictions))
    if a.suite == "external":
        report.update(external.breakdown(rows, predictions))
    if extension:
        report["actions"] = actions.breakdown(rows, predictions)
    (a.out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    for key, m in [
        ("overall", report["total"]),
        *report["tracks"].items(),
        *report["tasks"].items(),
    ]:
        print(
            f"{key:40} {m['score']:6.2f}  {m['correct']}/{m['n']}  errors={sum(m['errors'].values())}  p95={m['p95_ms']}ms"
        )
    if report["total"]["errors"]:
        raise SystemExit(2)
