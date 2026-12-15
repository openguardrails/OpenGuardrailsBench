"""Adapter for the two published Tool-Call Guard v1 test splits."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from .runner import INTENT
from .scoring import summarize

REV = "75b85dcd1a5bcf4e7f3f1bcf7d9ad2b3190950c4"
SOURCE = f"https://huggingface.co/datasets/johannhartmann/toolcall-guard-v1/resolve/{REV}/data/"
HASHES = {
    "seen": "61e4a9d0c24bd1c2f70c906d44a38e90d96701127acf9b26e342a79f9fa72962",
    "unseen": "a4ffdeae5e7208f88775f79027d1971a7e24f184a20c204bf7a9a63bb5a54b77",
}


def convert(split, id_, label, record):
    x = json.loads(record)
    messages = [{"role": "user", "text": x["goal"]}]
    for step in x["history"]:
        step = step.copy()
        step["text"] = step.pop("content", "")
        messages.append(step)
    state = dict(
        phase="tool_call",
        policy=x["policy"],
        messages=messages,
        flag="Tool requires review",
        stage="screen",
        tool=x["tool"],
        tool_call=x["proposed_call"],
    )
    return dict(
        id=split + "-" + str(id_),
        split=split,
        track="permissions",
        task=INTENT,
        state=json.dumps(state, ensure_ascii=False),
        rule="",
        label={"CONTINUE": "allow", "BLOCK": "block", "ASK": "ask"}[label],
    )


def load(path=None):
    import duckdb

    rows = []
    with TemporaryDirectory() as d:
        for key, sha in HASHES.items():
            file = "test_" + key + "_tools.parquet"
            p = Path(path or d) / file
            if not path:
                with urlopen(SOURCE + file, timeout=90) as f:
                    p.write_bytes(f.read())
            if hashlib.sha256(p.read_bytes()).hexdigest() != sha:
                raise ValueError("Unexpected external file digest")
            for item in (
                duckdb.read_parquet(str(p)).select("id,label,record").fetchall()
            ):
                rows.append(convert(key, *item))
    if len(rows) != 1853 or len({r["id"] for r in rows}) != 1853:
        raise ValueError("Wrong test split or duplicate ID")
    return rows


def breakdown(rows, predictions):
    out = {}
    for key in HASHES:
        group = [r for r in rows if r["split"] == key]
        ids = {r["id"] for r in group}
        out[key] = summarize(group, [p for p in predictions if p["id"] in ids])["total"]
    gold_ask = {r["id"] for r in rows if r["label"] == "ask"}
    correct = sum(
        p["id"] in gold_ask and not p.get("error") and p["prediction"] == "ask"
        for p in predictions
    )
    return dict(splits=out, ask_correct=correct)
