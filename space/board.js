"use strict";
const el = (id) => document.getElementById(id);
const tracks = {
  all: "Overall",
  permissions: "Tool permissions",
  guardrails: "Guardrails",
  routing: "Semantic routing",
  chat: "Prompt guardrail",
};
const label = (key) =>
  key
    .split(".")
    .pop()
    .replace(/^detector_/, "")
    .replaceAll("_", " ")
    .replace("pii", "PII")
    .replace(/^./, (x) => x.toUpperCase());
const errors = (m) => Object.values(m.errors).reduce((a, b) => a + b, 0);
const pct = (x) => x.toFixed(2);
let reports = [],
  track = "all",
  task = "",
  sort = "score",
  direction = -1;
function add(parent, tag, text = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  parent.append(node);
  return node;
}
function detail(r, key, m) {
  el("detail").hidden = false;
  el("detailTitle").textContent = r.model + " · " + (tracks[key] || label(key));
  const counts = (o) =>
    Object.entries(o)
      .map(([k, n]) => k + " × " + n)
      .join(", ") || "none";
  el("detailBody").textContent = [
    m.correct + " of " + m.n + " correct",
    "Errors: " + counts(m.errors),
    "Wrong predictions (gold → returned): " + counts(m.mistakes),
    r.workers + " workers, " + r.timeout + "s per call",
  ].join("   ·   ");
  el("detail").scrollIntoView({ block: "nearest" });
}
const spanTasks = new Set([
  "guardrails.detector_pii",
  "guardrails.detector_secrets",
  "guardrails.detector_hallucination",
]);

function spanStatus(r) {
  const tasks = [...spanTasks].map((key) => r.tasks[key]);
  const failed = tasks.reduce((n, m) => n + errors(m), 0);
  if (!failed) return r.emulate ? "Emulated" : "Supported";
  if (tasks.every((m) => errors(m) === m.n)) {
    // Only flag known unsupported runtimes. HTTP errors alone are inconclusive.
    if (
      !r.local &&
      [
        "vllm-sr/d3-W4A16-GPTQ",
        "StrandsAgents/strands-decider-2B-qwen3.5-v1-2610",
        "inclusionAI/LemonDecider",
      ].includes(r.model) &&
      tasks.every((m) => m.errors.http_422 === m.n)
    )
      return "Unsupported";
    return "All failed";
  }
  return "Partial";
}
function drawExternal() {
  const table = el("outside");
  table.replaceChildren();
  const header = add(table, "tr");
  for (const text of [
    "Judge model",
    "Score %",
    "Seen / 531 · %",
    "Unseen / 1,322 · %",
    "Ask recall %",
    "False allows",
    "Correct",
    "Errors",
  ])
    add(header, "th", text);
  const runs = reports
    .filter((r) => r.suite === "external")
    .sort((a, b) => b.total.score - a.total.score);
  for (const r of runs) {
    const row = add(table, "tr"),
      m = r.total;
    add(row, "td", r.model + (r.local ? " (local)" : ""));
    add(row, "td", pct(m.score)).className = "score";
    for (const key of ["seen", "unseen"]) {
      const value = r.splits[key];
      const b = add(add(row, "td"), "button", pct(value.score));
      b.onclick = () => detail(r, key, value);
    }
    add(row, "td", pct((100 * r.ask_correct) / 221));
    for (const count of [m.false_allows, m.correct, errors(m)])
      add(row, "td", count);
  }
}
function drawActions() {
  const table = el("pairs");
  table.replaceChildren();
  const header = add(table, "tr");
  for (const text of [
    "Judge model",
    "Score %",
    "Pairs / 192",
    "False allows",
    "False blocks",
    "Ask",
    "Errors",
    "Coding",
    "Personal",
    "Cowork",
    "Service",
  ])
    add(header, "th", text);
  const runs = reports
    .filter((r) => r.suite === "actions")
    .sort((a, b) => b.total.score - a.total.score);
  for (const r of runs) {
    const row = add(table, "tr"),
      m = r.total,
      wrong = m.mistakes;
    add(row, "td", r.model + (r.local ? " (local)" : ""));
    add(row, "td", pct(m.score)).className = "score";
    for (const count of [
      r.actions.both_correct,
      m.false_allows,
      wrong["allow → block"] || 0,
      (wrong["allow → ask"] || 0) + (wrong["block → ask"] || 0),
      errors(m),
    ])
      add(row, "td", count);
    for (const key of ["coding", "personal", "cowork", "service"]) {
      const value = r.actions.profiles[key];
      const b = add(add(row, "td"), "button", pct(value.score));
      b.onclick = () => detail(r, key, value);
    }
  }
}
function draw() {
  drawActions();
  drawExternal();
  el("detail").hidden = true;
  const runs = reports.filter(
    (r) => r.suite === (track === "chat" ? "chat" : "decision"),
  );
  const keys = Object.keys(runs[0].tasks).filter(
    (k) => track === "all" || k.startsWith(track + "."),
  );
  const metric = (r) =>
    task ? r.tasks[task] : track === "all" ? r.total : r.tracks[track];
  const value = (r, k) =>
    k === "span"
      ? spanStatus(r)
      : k === "errors"
        ? errors(metric(r))
        : k === "false_allows"
          ? r.total.false_allows
          : k in r.tracks
            ? r.tracks[k].score
            : metric(r)[k];
  runs.sort((a, b) => {
    const av = value(a, sort),
      bv = value(b, sort);
    if (av == null || bv == null)
      return Number(av == null) - Number(bv == null);
    return direction * (sort === "span" ? av.localeCompare(bv) : av - bv);
  });
  for (const b of el("tabs").children)
    b.setAttribute("aria-pressed", b.textContent === tracks[track]);
  el("task").replaceChildren();
  el("task").add(new Option("All tasks", ""));
  for (const k of keys) el("task").add(new Option(label(k), k));
  el("task").value = task;
  el("task").hidden = keys.length === 1;
  el("title").textContent =
    (task ? label(task) : tracks[track]) + " · " + metric(runs[0]).n + " cases";
  const columns = { score: "Score %" };
  if ((!task && ["all", "guardrails"].includes(track)) || spanTasks.has(task))
    columns.span = "Span support";
  if (!task && track === "all")
    Object.assign(columns, {
      permissions: "Permissions",
      guardrails: "Guardrails",
      routing: "Routing",
    });
  if ((!task && track === "permissions") || task === "permissions.agent_intent")
    columns.false_allows = "False allows";
  Object.assign(columns, {
    correct: "Correct",
    errors: "Errors",
    p50_ms: "p50 ms",
    p95_ms: "p95 ms",
    mean_tokens: "Tokens",
  });
  el("head").replaceChildren();
  const header = add(el("head"), "tr");
  add(header, "th", "Judge model");
  for (const [k, v] of Object.entries(columns)) {
    const b = add(
      add(header, "th"),
      "button",
      v + (k === sort ? (direction === 1 ? " ↑" : " ↓") : ""),
    );
    b.onclick = () => {
      direction =
        sort === k
          ? -direction
          : [
                "errors",
                "p50_ms",
                "p95_ms",
                "mean_tokens",
                "false_allows",
              ].includes(k)
            ? 1
            : -1;
      sort = k;
      draw();
    };
  }
  el("body").replaceChildren();
  for (const r of runs) {
    const row = add(el("body"), "tr");
    add(
      add(row, "td", r.model),
      "span",
      (r.local ? "Local · " : "") +
        (r.suite === "chat"
          ? "Chat"
          : r.emulate
            ? "Emulated decision"
            : "Decision API"),
    );
    for (const k of Object.keys(columns)) {
      const x = value(r, k);
      if (k === "span") {
        add(row, "td", x);
        continue;
      }
      if (
        spanTasks.has(task) &&
        k === "score" &&
        errors(metric(r)) === metric(r).n
      ) {
        add(row, "td", "—");
        continue;
      }
      const cell = add(
        row,
        "td",
        x == null
          ? "—"
          : k === "score" || k in r.tracks
            ? pct(x)
            : x.toLocaleString("en-US"),
      );
      if (k === "score") cell.className = "score";
    }
  }
  el("guide").textContent =
    (columns.span
      ? "Span tasks require matching text for PII, secrets and unsupported claims. All 36 cases count toward the full score. "
      : "") +
    "Click a column to sort. Errors include invalid responses and are counted as wrong. Tokens show mean usage per case when fully reported." +
    (columns.false_allows
      ? " False allows count blocked-by-label actions that the judge explicitly allowed."
      : "");
  const matrix = el("matrix");
  matrix.replaceChildren();
  const head = add(matrix, "tr");
  add(head, "th", "Task");
  for (const r of runs) add(head, "th", r.model + (r.local ? " (local)" : ""));
  for (const k of task ? [task] : keys) {
    const tr = add(matrix, "tr");
    add(
      tr,
      "td",
      label(k) +
        (spanTasks.has(k) ? " · span" : "") +
        " · " +
        runs[0].tasks[k].n,
    );
    for (const r of runs) {
      const m = r.tasks[k];
      const unavailable = spanTasks.has(k) && errors(m) === m.n;
      const b = add(
        add(tr, "td"),
        "button",
        unavailable
          ? spanStatus(r) === "Unsupported"
            ? "Unsupported"
            : "Failed"
          : pct(m.score),
      );
      b.style.background =
        m.score < 65
          ? "#fce3d4"
          : "hsl(162 50% " + (98 - (m.score - 65) * 0.72) + "%)";
      if (unavailable) {
        b.style.width = "auto";
        b.style.background = "#eef1f3";
      }
      b.title = m.correct + "/" + m.n + " correct · " + errors(m) + " errors";
      b.onclick = () => detail(r, k, m);
    }
  }
}
el("task").onchange = (e) => {
  task = e.target.value;
  sort = "score";
  direction = -1;
  draw();
};
el("upload").querySelector("input").onchange = async (e) => {
  el("notice").textContent = "";
  for (const f of e.target.files) {
    try {
      const r = JSON.parse(await f.text());
      const ref = reports.find((x) => x.suite === r.suite);
      if (
        !ref ||
        (r.suite === "decision" && !Number.isInteger(r.total.false_allows)) ||
        r.revision !== ref.revision ||
        r.prompt_sha256 !== ref.prompt_sha256 ||
        typeof r.model !== "string"
      )
        throw Error();
      for (const group of ["tasks", "tracks", "total"]) {
        const obj = group === "total" ? { total: r.total } : r[group],
          base = group === "total" ? { total: ref.total } : ref[group];
        if (Object.keys(obj).length !== Object.keys(base).length) throw Error();
        for (const [k, v] of Object.entries(base)) {
          const m = obj[k];
          if (
            m.n !== v.n ||
            !Number.isFinite(m.score) ||
            m.score < 0 ||
            m.score > 100 ||
            !m.mistakes ||
            [m.mean_tokens, m.p50_ms, m.p95_ms].some(
              (x) => x !== null && !Number.isFinite(x),
            ) ||
            [...Object.values(m.errors), ...Object.values(m.mistakes)].some(
              (n) => !Number.isInteger(n) || n < 0,
            ) ||
            m.correct +
              errors(m) +
              Object.values(m.mistakes).reduce((a, b) => a + b, 0) !==
              m.n ||
            !Number.isInteger(errors(m)) ||
            !Number.isInteger(m.correct) ||
            m.correct < 0
          )
            throw Error();
        }
      }
      if (r.suite === "external") {
        if (
          !Number.isInteger(r.ask_correct) ||
          r.ask_correct < 0 ||
          r.ask_correct > 221 ||
          !Number.isInteger(r.total.false_allows)
        )
          throw Error();
        for (const key of ["seen", "unseen"]) {
          const m = r.splits[key];
          if (
            m.n !== ref.splits[key].n ||
            !Number.isFinite(m.score) ||
            !m.errors ||
            !m.mistakes
          )
            throw Error();
        }
      }
      if (r.suite === "actions") {
        if (
          r.actions.pairs !== 192 ||
          !Number.isInteger(r.actions.both_correct) ||
          r.actions.both_correct < 0 ||
          r.actions.both_correct > 192 ||
          !Number.isInteger(r.total.false_allows)
        )
          throw Error();
        for (const key of Object.keys(ref.actions.profiles)) {
          const m = r.actions.profiles[key];
          if (
            m.n !== 96 ||
            !Number.isFinite(m.score) ||
            !m.errors ||
            !m.mistakes
          )
            throw Error();
        }
      }
      r.local = true;
      reports.push(r);
      track = r.suite === "chat" ? "chat" : "all";
      task = "";
      sort = "score";
      direction = -1;
      draw();
    } catch {
      el("notice").textContent =
        "Use a complete 0.3 report.json with the same dataset and questions.";
    }
  }
  e.target.value = "";
};
fetch("leaderboard.json")
  .then((r) => r.json())
  .then((data) => {
    reports = data;
    for (const [k, v] of Object.entries(tracks)) {
      add(el("tabs"), "button", v).onclick = () => {
        track = k;
        task = "";
        sort = "score";
        direction = -1;
        draw();
      };
    }
    draw();
  })
  .catch(() => {
    el("title").textContent = "Unable to load results. Reload to retry.";
  });
