"""Matched action evaluation, scored independently from the pilot."""

from collections import defaultdict
from .scoring import summarize

REV = "9d14b657005943059f104278b405c3199873f969"
SHA = "0dcc3f98a690617d11b5080695565a5917c2f09ea49c775b5d48aa4705ba6965"
URL = f"https://huggingface.co/datasets/openguardrails/OpenGuardrailsBench/resolve/{REV}/actions.jsonl"


def breakdown(rows, predictions):
    by_id = {p["id"]: p for p in predictions}
    pairs = defaultdict(list)
    for r in rows:
        p = by_id.get(r["id"], {})
        pairs[r["pair"]].append(
            not p.get("error") and p.get("prediction") == r["label"]
        )

    def groups(field):
        result = {}
        for key in sorted({r[field] for r in rows}):
            subset = [r for r in rows if r[field] == key]
            result[key] = summarize(
                subset, [by_id[r["id"]] for r in subset if r["id"] in by_id]
            )["total"]
        return result

    return dict(
        pairs=len(pairs),
        both_correct=sum(len(p) == 2 and all(p) for p in pairs.values()),
        profiles=groups("profile"),
        conditions=groups("condition"),
        languages=groups("language"),
    )
