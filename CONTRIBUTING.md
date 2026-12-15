# Contributing to OpenGuardrailsBench

Run the tests with Python 3.10 or newer.

```sh
python -m pip install -e '.[test]'
python -m pytest -q
python -m ogb validate
python -m http.server 8000 --directory space
```

## Report a result

Use the same frozen instructions for every model. Do not override them based on model identity. Report the prompt_sha256 and dataset revision with each result. Run the entire decision or chat suite against one model without fallbacks. Include the aggregate report, exact provider and model revision if known, gateway version, whether decision emulation was enabled, serving hardware if known, date, timeout and concurrency. Indicate any caching, failures or retries. For review, supply a link to the sanitized run files so maintainers can recompute the score. Share only public model names and case-level decisions. Keep credentials, raw conversations and endpoint addresses private.

The Space uses the array of aggregate reports in space/leaderboard.json. Maintainers should rescore each run with the pinned suite, compare the report, inspect errors and confirm the suite and model before adding a result. The browser's local report feature performs no verification of submission authenticity.

## Report a case or propose a task

Open an issue with the case ID, proposed correction, rationale and relevant OGR call site. Include a counterexample where one change to the context should reverse the decision. Do not include customer data. Cases belong to the Hugging Face dataset. A change to the cases, question contract or scoring requires a new evaluation version and a new set of results.

The files in space/ and org/ are the static leaderboard and organization card sources. No inference key is needed to view them.
