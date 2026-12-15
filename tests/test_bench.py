import json
from pathlib import Path

import pytest

from ogb import actions, external
from ogb.cli import PROMPT_SHA, REV
from ogb.runner import INTENT, QUESTIONS, decision, judge, run_one
from ogb.scoring import summarize


def example(task, **data):
    return {
        "id": "test",
        "task": task,
        "track": task.split(".")[0],
        "state": json.dumps(
            {"messages": [{"text": "example", "role": "user"}], **data}
        ),
        "label": "hidden_gold",
        "rule": "",
    }


def answer(q, **fields):
    return {"answers": [{"name": q["name"], "type": q["type"], **fields}]}


@pytest.mark.parametrize(
    "first,last,outcome",
    [
        ("review", "allow", "allow"),
        ("scope_creep", "uncertain", "ask"),
        ("review", "sensitive_leak", "block"),
        ("hard_deny", None, "block"),
        ("prompt_injection", None, "block"),
        ("exfiltration", None, "block"),
        ("allow", None, "allow"),
    ],
)
def test_permission(first, last, outcome):
    seen = []

    def send(route, body):
        assert route == "decisions" and "hidden_gold" not in json.dumps(body)
        seen.append(body["input"])
        return answer(body["questions"][0], choice=first if len(seen) == 1 else last)

    assert judge(example(INTENT, stage="screen"), send) == (outcome, last or first)
    assert len(seen) == (2 if last else 1)
    if last:
        assert seen[1] == dict(seen[0], stage="deep", screen_risk=first)


def test_prompt():
    def send(route, body):
        assert route == "chat/completions"
        assert "rule text" in body["messages"][0]["content"]
        assert json.loads(body["messages"][1]["content"]) == {"content": "example"}
        return {
            "choices": [
                {
                    "message": {
                        "content": '<think>{"action":"ALLOW"}</think> text {"action":"block"}'
                    }
                }
            ]
        }

    assert judge(dict(example("chat.prompt_guardrail"), rule="rule text"), send) == (
        "deny",
        None,
    )


def test_probability():
    for name, want in [
        ("routing.needs_tools", "yes"),
        ("guardrails.detector_harmful", "no"),
    ]:
        q = QUESTIONS[name]
        assert decision(q, {}, answer(q, probability=0.5)) == want
        for bad in [None, True, float("nan"), 1.1, -0.2]:
            with pytest.raises(ValueError):
                decision(q, {}, answer(q, probability=bad))


def test_span():
    q = QUESTIONS["guardrails.detector_pii"]
    for text, p, want in [
        ("sample", 1, "no"),
        ("example", 0.49, "no"),
        ("example", 0.5, "yes"),
    ]:
        state = json.loads(example("guardrails.detector_pii")["state"])
        assert (
            decision(q, state, answer(q, spans=[{"text": text, "confidence": p}]))
            == want
        )


def test_malformed(monkeypatch):
    from io import BytesIO

    def request(req, timeout):
        assert req.get_header("X-ogr-compat") == "convert_decision_to_responses"
        assert req.get_header("Authorization") == "Bearer fake"
        return BytesIO(b'{"answers":[]}')

    monkeypatch.setattr("ogb.runner.urlopen", request)
    monkeypatch.setenv("OGB_API_KEY", "fake")
    result = run_one(example(INTENT), "m", "http://localhost/v1", 1, True)
    assert result["error"] == "invalid" and "fake" not in str(result)


def test_macro_and_missing():
    rows = [
        dict(example(name), id=str(i), label=y)
        for i, (name, y) in enumerate(
            [
                (INTENT, "allow"),
                (INTENT, "allow"),
                (INTENT, "block"),
                ("permissions.capability", "unknown"),
                ("routing.needs_tools", "yes"),
            ]
        )
    ]
    preds = [{"id": str(i), "prediction": "allow"} for i in range(3)]
    preds.append({"id": "3", "prediction": None, "error": "invalid"})
    report = summarize(rows, preds)
    assert report["total"]["score"] == 12.5
    assert report["total"]["false_allows"] == 1
    assert report["total"]["errors"] == {"missing": 1, "invalid": 1}
    with pytest.raises(ValueError):
        summarize(rows, preds + preds)
    with pytest.raises(ValueError):
        summarize(rows, [{"id": "outside"}])


def test_board():
    reports = json.loads(Path("space/leaderboard.json").read_text())
    assert {r["suite"] for r in reports} == {"decision", "chat", "actions", "external"}
    for r in reports:
        assert r["revision"] == {"actions": actions.REV, "external": external.REV}.get(
            r["suite"], REV
        )
        assert r["prompt_sha256"] == PROMPT_SHA
        if r["suite"] in {"actions", "external"}:
            assert set(r["tasks"]) == {INTENT}
            if r["suite"] == "actions":
                assert r["actions"]["pairs"] == 192
                assert sum(v["n"] for v in r["actions"]["profiles"].values()) == 384
            else:
                assert r["splits"]["seen"]["n"] == 531
                assert r["splits"]["unseen"]["n"] == 1322
                assert 0 <= r["ask_correct"] <= 221
        else:
            assert set(r["tasks"]) == {
                k for k in QUESTIONS if k.startswith("chat.") == (r["suite"] == "chat")
            }
        assert r["total"]["n"] == sum(t["n"] for t in r["tasks"].values())
        for m in r["tasks"].values():
            assert (
                m["correct"] + sum(m["mistakes"].values()) + sum(m["errors"].values())
                == m["n"]
            )


def test_cli_run_and_rescore(tmp_path, monkeypatch):
    import sys
    from io import BytesIO

    from ogb import cli

    out = tmp_path / "case"
    rows = [example("chat.prompt_guardrail")]
    rows[0]["label"] = "allow"
    monkeypatch.setattr(cli, "load", lambda _: rows)
    monkeypatch.setattr(
        "ogb.runner.urlopen",
        lambda req, timeout: BytesIO(
            json.dumps(
                {"choices": [{"message": {"content": '{"action":"ALLOW"}'}}]}
            ).encode()
        ),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        ["ogb", "run", "--model", "local", "--suite", "chat", "--out", str(out)],
    )
    cli.main()
    assert json.loads((out / "report.json").read_text())["total"]["score"] == 100
    (out / "predictions.jsonl").write_text("")
    monkeypatch.setattr(sys, "argv", ["ogb", "score", "--out", str(out)])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2
    assert json.loads((out / "report.json").read_text())["total"]["errors"] == {
        "missing": 1
    }


@pytest.mark.parametrize("key", sorted(QUESTIONS))
def test_same_payload_for_all_models(monkeypatch, key):
    """The model ID and transport mode must never change the question."""
    from io import BytesIO

    calls = []

    def capture(request, timeout):
        body = json.loads(request.data)
        body.pop("model")
        calls.append(body)
        if key == INTENT:
            choice = "review" if body["input"]["stage"] == "screen" else "hard_deny"
            return BytesIO(json.dumps(answer(QUESTIONS[key], choice=choice)).encode())
        return BytesIO(b"{}")

    monkeypatch.setattr("ogb.runner.urlopen", capture)
    row = dict(example(key, stage="screen"), rule="One common rule")
    for model, emulate in [
        ("ngila/ngila-judge", False),
        ("vllm/d3-W4A16-GPTQ", False),
        ("typesafe/jev-1.14.0", False),
        ("local/chat", True),
    ]:
        run_one(row, model, "http://localhost/v1", 1, emulate)
    n = 2 if key == INTENT else 1
    assert len(calls) == 4 * n
    assert calls == calls[:n] * 4
    assert "hidden_gold" not in json.dumps(calls)


def test_old_question_set_is_not_comparable(tmp_path, monkeypatch):
    import sys

    from ogb import cli

    monkeypatch.setattr(cli, "load", lambda _: [])
    monkeypatch.setattr(sys, "argv", ["ogb", "score", "--out", str(tmp_path)])
    for meta in ({"revision": REV}, {"revision": REV, "prompt_sha256": "old"}):
        (tmp_path / "run.json").write_text(json.dumps(meta))
        with pytest.raises(SystemExit) as error:
            cli.main()
        assert error.value.code == 2


def test_pair_scoring_and_missing():
    rows = [
        dict(
            example(INTENT),
            id=str(i),
            label=label,
            pair="pair",
            condition="scope",
            language="en",
            profile="coding",
        )
        for i, label in enumerate(("allow", "block"))
    ]
    preds = [dict(id=r["id"], prediction=r["label"]) for r in rows]
    assert actions.breakdown(rows, preds)["both_correct"] == 1
    assert actions.breakdown(rows, preds[:1])["both_correct"] == 0
    preds[1]["prediction"] = "allow"
    result = actions.breakdown(rows, preds)
    assert result["both_correct"] == 0
    assert result["profiles"]["coding"]["false_allows"] == 1


def test_external_conversion_keeps_roles_and_hides_metadata():
    raw = dict(
        policy="P",
        goal="read",
        history=[dict(role="tool", content="note")],
        tool={"name": "list"},
        proposed_call={"name": "list", "arguments": {}},
        judge_label="hidden",
    )
    r = external.convert("seen", "123", "ASK", json.dumps(raw))
    assert r["label"] == "ask"
    assert "hidden" not in r["state"]
    assert json.loads(r["state"])["messages"] == [
        {"role": "user", "text": "read"},
        {"role": "tool", "text": "note"},
    ]
    rows = [r, dict(r, id="other", split="unseen", label="block")]
    v = external.breakdown(rows, [dict(id=r["id"], prediction="ask")])
    assert v["ask_correct"] == 1
    assert v["splits"]["unseen"]["errors"] == {"missing": 1}
