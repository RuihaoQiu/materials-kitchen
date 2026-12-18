"use strict";

const REFRESH_MS = 3000;
const STAGES = {
  planning: "Planning",
  preparing: "Preparing the input",
  waiting: "Waiting in the queue",
  running: "Job running",
  ended: "Job ended, not collected yet",
  analysing: "Reading the results",
  cancelled: "Job cancelled",
  judged: "Judged, report not written",
  finished: "Finished",
  dropped: "Dropped",
};
// How far along the steps each stage is: the index of the step being worked on.
const STEP_OF_STAGE = {
  planning: 0, preparing: 2, waiting: 4, running: 4, cancelled: 4, ended: 5, analysing: 5,
  judged: 7, finished: 7,
};
// The task list in groups, in this order; each stage belongs to one. Closed groups start folded.
const GROUPS = [
  ["Jobs on the cluster", ["waiting", "running", "ended"]],
  ["Reading the results", ["analysing"]],
  ["Planning and preparing", ["planning", "preparing"]],
  ["Judged and finished", ["judged", "finished"], "closed"],
  ["Stopped", ["cancelled", "dropped"], "closed"],
];
// What each recorded action means, in words; an action not named here shows as recorded.
const ACTIONS = {
  task: "Opened the task",
  attempt: "Started the attempt",
  source: "Saved data from a source",
  prepare: "Prepared input from a structure",
  record: "Recorded a file the chef wrote",
  add: "Added a saved file",
  "copy-inputs": "Copied the earlier attempt's input",
  "use-output": "Put a collected output in place",
  "use-remote": "Set an output to copy on the cluster",
  correct: "Corrected the change or its reason",
  estimate: "Saved the estimate",
  preview: "Checked the job before sending",
  submit: "Sent the job",
  "remote-read": "Read a file on the cluster",
  "tool-run": "Ran a helper tool",
  "potcar-info": "Read the POTCAR headers",
  cancel: "Cancelled the job",
  collect: "Collected the outputs",
  usage: "Recorded what the job used",
  result: "Saved the key numbers",
  outcome: "Recorded the verdict",
};
const ACTIONS_SHOWN = 12;

const main = document.getElementById("main");
const connection = document.getElementById("connection");
const opened = new Set();
const fileTexts = new Map();
let chosenAttempt = null;
let lastShown = "";

// Everything from a file reaches the page as text, never as HTML.
function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name === "onclick") node.addEventListener("click", value);
    else if (value !== null) node.setAttribute(name, value);
  }
  node.append(...children.flat().filter((child) => child !== null && child !== ""));
  return node;
}

const when = (time) => new Date(time).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });

const clock = (time) => new Date(time).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

function duration(seconds) {
  if (seconds < 60) return `${Math.round(seconds)} s`;
  const minutes = Math.round(seconds / 60);
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

function size(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  return bytes < 1048576 ? `${Math.round(bytes / 1024)} KB` : `${(bytes / 1048576).toFixed(1)} MB`;
}

// Bold, code and links of a note, in order; links show their text only.
function inline(text) {
  return text.split(/(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\))/).map((part) => {
    if (/^`.+`$/.test(part)) return el("code", {}, part.slice(1, -1));
    if (/^\*\*.+\*\*$/.test(part)) return el("strong", {}, part.slice(2, -2));
    const link = part.match(/^\[([^\]]+)\]\([^)]+\)$/);
    return link ? link[1] : part;
  });
}

function table(lines) {
  const rows = lines
    .filter((line) => !/^\|[\s:|-]+\|?$/.test(line))
    .map((line) => line.replace(/^\||\|$/g, "").split(/(?<!\\)\|/));
  const cells = (row, tag) => el("tr", {}, row.map((cell) => el(tag, {}, inline(cell.trim()))));
  const body = rows.map((row, index) => cells(row, index ? "td" : "th"));
  return el("div", { class: "table" }, el("table", {}, body));
}

// The small part of Markdown the notes use: headings, lists, tables, code blocks, paragraphs.
function markdown(text) {
  const lines = text.replace(/<!--[\s\S]*?-->/g, "").split("\n");
  const shown = [];
  let index = 0;
  const take = (test) => {
    const start = index;
    while (index < lines.length && test(lines[index])) index += 1;
    return lines.slice(start, index);
  };
  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) index += 1;
    else if (line.startsWith("```")) {
      index += 1;
      shown.push(el("pre", {}, take((next) => !next.startsWith("```")).join("\n")));
      index += 1;
    } else if (line.startsWith("|")) shown.push(table(take((next) => next.startsWith("|"))));
    else if (/^#+ /.test(line)) {
      shown.push(el(line.startsWith("### ") ? "h4" : "h3", {}, inline(line.replace(/^#+ /, ""))));
      index += 1;
    } else if (/^\s*([-*]|\d+[.)]) /.test(line)) shown.push(list(take((next) => next.trim() && !/^[#|]/.test(next))));
    else shown.push(el("p", {}, inline(take((next) => next.trim() && !/^([#|]|```|\s*[-*] )/.test(next)).join(" ") || lines[index++])));
  }
  return el("div", { class: "note" }, shown);
}

function list(lines) {
  const items = [];
  for (const line of lines) {
    const item = line.match(/^\s*([-*]|\d+[.)]) (.*)$/);
    if (item) items.push(/\d/.test(item[1]) ? `${item[1]} ${item[2]}` : item[2]);
    else items[items.length - 1] += ` ${line.trim()}`;
  }
  return el("ul", {}, items.map((item) => el("li", {}, inline(item))));
}

// A section that stays open when the page refreshes.
function fold(key, title, content) {
  const node = el("details", {}, el("summary", {}, title));
  const fill = () => node.childElementCount === 1 && node.append(content());
  if (opened.has(key)) {
    node.open = true;
    fill();
  }
  node.addEventListener("toggle", () => {
    if (node.open) opened.add(key);
    else opened.delete(key);
    if (node.open) fill();
  });
  return node;
}

function note(view, name, title) {
  return view.notes[name] ? fold(`${view.task}/${name}`, title, () => markdown(view.notes[name])) : null;
}

function file(view, attempt, kind, entry) {
  const copies = entry.copies > 1 ? `, the same in ${entry.copies} folders` : "";
  const key = `${view.task}/${attempt.number}/${kind}/${entry.path}`;
  const details = entry.bytes === undefined ? "" : ` (${size(entry.bytes)}${copies})`;
  return fold(key, `${entry.path}${details}`, () => {
    const body = el("pre", {}, fileTexts.get(key) ?? "Loading…");
    const query = new URLSearchParams({ attempt: attempt.number, kind, path: entry.path });
    ask(`/api/tasks/${encodeURIComponent(view.task)}/file?${query}`)
      .then((shown) => shown.text + (shown.cut ? `\n… cut: the file has ${size(shown.bytes)}` : ""))
      .catch((error) => error.message)
      .then((text) => {
        fileTexts.set(key, text);
        body.textContent = text;
      });
    return body;
  });
}

function files(view, attempt, kind) {
  const all = attempt[kind];
  // One file of each name first, so a scan of many folders still reads at a glance.
  const first = all.filter((entry, index) => all.findIndex((one) => one.name === entry.name) === index);
  const rest = all.filter((entry) => !first.includes(entry));
  const show = (entries) => entries.map((entry) => file(view, attempt, kind, entry));
  const more = () => el("div", {}, show(rest));
  const title = `${rest.length} more ${rest.length === 1 ? "file" : "files"} with the same names`;
  return rest.length ? [...show(first), fold(`${view.task}/${attempt.number}/${kind}`, title, more)] : show(first);
}

const line = (...children) => el("p", {}, children);
const soft = (text) => el("p", { class: "soft" }, text);

// The queues the chef could choose from when it last previewed the job, its choice marked.
function queueTable(preview) {
  const head = ["Queue", "Free cores", "Idle nodes", "Waiting jobs", "Longest run"];
  const rows = preview.queues.map((row) => {
    const chosen = row.queue === preview.queue;
    const name = chosen ? el("strong", {}, `${row.queue} (chosen)`) : row.queue;
    const limit = row.run_limit_hours ? `${row.run_limit_hours} h` : "no limit";
    const cells = [name, row.free_cores, `${row.idle_nodes} of ${row.nodes}`, row.pending_jobs, limit];
    return el("tr", {}, cells.map((cell) => el("td", {}, cell)));
  });
  return grid(head, rows);
}

function resources(view, attempt) {
  const { job, preview, estimate } = attempt;
  const chosen = job ?? preview;
  const hours = chosen && estimate ? `, ${((chosen.cores * estimate.minutes) / 60).toFixed(2)} core-hours` : "";
  return [
    chosen ? line(job ? "Chosen: " : "Proposed: ",
        el("strong", {}, `${chosen.queue}, ${chosen.cores} cores, at most ${duration(chosen.wall_minutes * 60)}`),
        ` (up to ${chosen.core_hours} core-hours)`)
      : soft("Nothing chosen yet."),
    estimate ? line("Estimate: ", el("strong", {}, `about ${duration(estimate.minutes * 60)}${hours}`), `. Based on: ${estimate.basis}`)
      : chosen ? soft("No estimate on record.") : null,
    ...(preview?.warnings ?? []).filter((warning) => !estimate || !warning.startsWith("no estimate"))
      .map((warning) => line(el("span", { class: "bad" }, "Warning: "), warning)),
    preview ? fold(`${view.task}/${attempt.number}/queues`, `Queues to choose from, ${when(preview.time)}`, () => queueTable(preview)) : null,
  ];
}

function run({ job, usage, estimate, status, expected_end: end }) {
  if (!job) return [soft("No job sent.")];
  const pace = status?.done ? "at the job's pace so far" : "from the estimate";
  return [
    line(`Job ${job.job_id}, sent ${when(job.time)}.`),
    status?.done != null ? line(el("strong", {}, `${status.done} of ${estimate.steps} steps done`)) : null,
    end ? line("Should end about ", el("strong", {}, clock(end)), ` (${pace}; checked ${clock(status.checked_at)}).`) : null,
    usage ? line("Ran ", el("strong", {}, duration(usage.run_seconds)), ` and used ${usage.core_hours_used} core-hours`,
        estimate ? `; the estimate was ${duration(estimate.minutes * 60)}.` : ".") : null,
  ];
}

const grid = (head, rows) => el("div", { class: "table" }, el("table", {},
  el("tr", {}, head.map((name) => el("th", {}, name))), rows));

function keyNumbers({ values }) {
  const compared = values.some((one) => one.reference);
  const rows = values.map((one) => {
    const spread = one.uncertainty === undefined ? "" : ` ± ${one.uncertainty}`;
    const reference = one.reference ? `${one.reference.value} ${one.unit} (${one.reference.source})` : "";
    return el("tr", {}, el("td", {}, one.name), el("td", { class: "number" }, el("strong", {}, `${one.value}${spread} ${one.unit}`)),
      compared ? el("td", {}, reference) : null);
  });
  return grid(["Quantity", "Result", ...(compared ? ["Compared with"] : [])], rows);
}

function checkTable(checks) {
  const verdict = (passed) => passed === null ? el("span", { class: "soft" }, "… Pending")
    : el("strong", { class: passed ? "good" : "bad" }, passed ? "✓ Passed" : "✕ Failed");
  const rows = checks.map((one) => el("tr", {},
    el("td", {}, one.name), el("td", { class: "number" }, one.value === null ? "–" : `${one.value} ${one.unit ?? ""}`),
    el("td", {}, `${one.limit} ${one.unit ?? ""}`), el("td", {}, verdict(one.passed))));
  return grid(["Check", "Value", "Limit", ""], rows);
}

function results(view, attempt) {
  const { estimate, result, outputs } = attempt;
  const key = `${view.task}/${attempt.number}`;
  return [
    estimate && line("Expected: ", estimate.expect),
    result && keyNumbers(result),
    ...(result?.plots ?? []).map((plot, index) => chart(plot, `${key}/plot-${index}`)),
    ...(outputs.length ? files(view, attempt, "outputs") : [soft("No outputs collected yet.")]),
  ];
}

function analysis(view, attempt) {
  const { outcome, result } = attempt;
  const passed = outcome?.verdict === "passed";
  return [
    result && line(el("strong", {}, "Method: "), result.method),
    result?.checks.length ? checkTable(result.checks) : null,
    ...(result?.scripts ?? []).map((path) => file(view, attempt, "scripts", { path, copies: 1 })),
    outcome ? line(el("strong", { class: passed ? "good" : "bad" }, passed ? "Passed. " : "Failed. "), ...inline(outcome.note))
      : soft("Not judged yet."),
    note(view, "report.md", "Report"),
  ];
}

function timeLeft(end) {
  const seconds = (new Date(end) - Date.now()) / 1000;
  return seconds > 0 ? `About ${duration(seconds)}` : `${duration(-seconds)} over`;
}

function steps(view, attempt) {
  const parent = attempt.derived_from;
  return [
    ["Plan", [
      view.notes["plan.md"] ? note(view, "plan.md", "Goal, criteria and steps") : soft("Not written yet."),
    ]],
    ["Structure and data", attempt.sources.length
      ? attempt.sources.map((source) => sourceLine(source, attempt))
      : [soft("No saved source on record.")]],
    ["Input", [
      attempt.change && line(el("strong", {}, `Changed from attempt ${parent}: `), attempt.change),
      attempt.reason && line(el("strong", {}, "Why: "), attempt.reason),
      ...(attempt.inputs.length ? files(view, attempt, "inputs") : [soft("No files yet.")]),
      note(view, "decisions.md", "Reason for each setting"),
    ]],
    ["Resources", resources(view, attempt)],
    ["Run", run(attempt)],
    ["Results", results(view, attempt)],
    ["Analysis", analysis(view, attempt)],
  ];
}

// The source by name, then what was asked of it: its search terms, else the record's name.
function sourceLine(source, attempt) {
  const terms = Object.entries(source.terms ?? {}).map(([key, value]) => `${key} ${value}`).join(", ");
  const earlier = source.attempt === attempt.number ? "" : `, in attempt ${source.attempt}`;
  return line(el("strong", {}, source.name ?? source.source), `: ${terms || source.identifier}`,
    el("span", { class: "soft" }, ` (saved ${when(source.time)}${earlier})`));
}

// The latest actions, newest first, with a run of the same action told once with its count.
function history(entries) {
  const runs = [];
  for (const entry of entries.slice().reverse()) {
    const last = runs[runs.length - 1];
    if (last && last.action === entry.action) last.count += 1;
    else runs.push({ ...entry, count: 1 });
  }
  return el("ul", { class: "small" }, runs.slice(0, ACTIONS_SHOWN).map((run) => el("li", {},
    el("span", { class: "soft" }, `${when(run.time)} – `), ACTIONS[run.action] ?? run.action,
    run.count > 1 ? ` (${run.count} times)` : "")));
}

function step(title, content, index, attempt) {
  const reached = STEP_OF_STAGE[attempt.stage];
  const failed = title === "Analysis" && attempt.outcome?.verdict === "failed";
  const state = failed ? "bad" : index < reached ? "done" : index === reached ? "now" : "";
  const mark = { bad: "✕", done: "✓", now: "●" }[state] ?? String(index + 1);
  const label = { bad: "failed", done: "done", now: "now" }[state] ?? "to do";
  return el("section", { class: "step" },
    el("div", { class: `mark ${state}`, role: "img", "aria-label": label }, mark),
    el("div", {}, el("h2", {}, title), content.filter(Boolean)));
}

function problems(view) {
  if (!view.problems.length) return null;
  const shown = view.problems.map((problem) =>
    line(el("strong", { class: "bad" }, `Attempt ${problem.attempt} failed. `), ...inline(problem.text),
      el("span", { class: "soft" }, problem.followed_up ? " Followed by a new attempt." : " No new attempt follows it.")));
  return fold(`${view.task}/problems`, `Problems (${view.problems.length})`, () => el("div", { class: "note" }, shown));
}

const fact = (name, value) => el("div", { class: "fact" }, el("span", {}, name), el("strong", {}, value));

function showTask(view) {
  const attempts = view.attempts;
  const attempt = attempts.find((one) => one.number === chosenAttempt) ?? attempts[attempts.length - 1];
  const choose = (number) => () => {
    chosenAttempt = number === attempts[attempts.length - 1].number ? null : number;
    showTask(view);
  };
  const open = view.problems.filter((problem) => !problem.followed_up).length;
  const end = attempts[attempts.length - 1].expected_end;
  const problemsText = !view.problems.length ? "None"
    : open ? `${view.problems.length}, ${open} not followed up` : `${view.problems.length}, each followed up`;
  document.title = `${view.task} – Materials Kitchen`;
  main.replaceChildren(
    el("a", { href: "#", class: "small" }, "All tasks"),
    el("h1", {}, view.task),
    el("p", { class: "soft" }, view.goal),
    ...(view.dropped ? [line(el("strong", {}, `Dropped ${when(view.dropped.time)}. `), ...inline(view.dropped.reason))] : []),
    el("div", { class: "facts" },
      fact("Now", STAGES[view.stage]),
      end ? el("div", { class: "fact" }, el("span", {}, "Time left"), el("strong", { "data-end": end }, timeLeft(end)))
        : fact("Last action", when(view.updated_at)),
      fact("Core-hours used", String(view.core_hours_used)),
      fact("Problems", problemsText)),
    ...[problems(view)].filter(Boolean),
    el("div", { class: "attempts" }, attempts.map((one) =>
      el("button", { "aria-pressed": String(one === attempt), onclick: choose(one.number) }, `Attempt ${one.number}`))),
    ...steps(view, attempt).map(([title, content], index) => step(title, content, index, attempt)),
    fold(`${view.task}/${attempt.number}/history`, "Latest actions", () => history(attempt.history)));
}

const taskCard = (row) => el("a", { class: "task", href: `#${encodeURIComponent(row.task)}` },
  el("div", {}, el("h2", {}, row.task), el("span", { class: `stage ${row.stage}` }, STAGES[row.stage])),
  el("p", { class: "soft small" }, row.goal),
  el("p", { class: "soft small" }, `Last action ${when(row.updated_at)}`));

function showList(rows) {
  document.title = "Materials Kitchen";
  const groups = GROUPS.map(([name, stages, closed]) => ({
    name, closed, members: rows.filter((row) => stages.includes(row.stage)),
  })).filter(({ members }) => members.length);
  const group = ({ name, closed, members }) => {
    const title = `${name} (${members.length})`;
    return el("section", { class: "group" }, closed
      ? fold(`list/${name}`, el("span", { class: "group-title" }, title), () => el("div", {}, members.map(taskCard)))
      : [el("h2", { class: "group-title" }, title), ...members.map(taskCard)]);
  };
  main.replaceChildren(
    el("h1", {}, "Tasks"),
    ...(rows.length ? groups.map(group)
      : [soft("No tasks yet. Ask the head chef for a calculation, and it appears here.")]));
}

async function ask(path) {
  const response = await fetch(path);
  const answer = await response.json();
  if (!response.ok) throw new Error(answer.error);
  return answer;
}

async function refresh() {
  const task = decodeURIComponent(location.hash.slice(1));
  try {
    const answer = await ask(task ? `/api/tasks/${encodeURIComponent(task)}` : "/api/tasks");
    if (task !== decodeURIComponent(location.hash.slice(1))) return;
    const shown = JSON.stringify(answer);
    if (shown !== lastShown) (task ? showTask : showList)(answer);
    lastShown = shown;
    for (const node of document.querySelectorAll("[data-end]")) node.textContent = timeLeft(node.dataset.end);
    connection.textContent = "Live";
  } catch (error) {
    connection.textContent = error instanceof TypeError ? "Not connected. Is mk watch running?" : error.message;
  }
}

window.addEventListener("hashchange", () => {
  chosenAttempt = null;
  lastShown = "";
  main.replaceChildren();
  refresh();
});
refresh();
setInterval(refresh, REFRESH_MS);
