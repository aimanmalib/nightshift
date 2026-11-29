/* Night Shift dashboard: one EventSource, plain DOM. Every string from the agent is set with textContent
   (trace lines can hold hostile text from mail or alerts; it is shown, never interpreted). */
"use strict";

const SVG = "http://www.w3.org/2000/svg";
const $ = (id) => document.getElementById(id);
let dict = {};
let lang = localStorage.getItem("nightshift.lang") || "en";
let last = null;
let seen = new Set();

function t(key, vars) {
  const raw = dict[key] ?? key;
  return raw.replace(/\{(\w+)\}/g, (_, k) => (vars && vars[k] != null ? String(vars[k]) : "–"));
}

async function loadLang(code) {
  const res = await fetch(`/static/i18n/${code}.json`, { cache: "no-store" });
  dict = await res.json();
  lang = code;
  localStorage.setItem("nightshift.lang", code);
  document.documentElement.lang = code === "ms" ? "ms" : "en";
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll("[data-i18n-aria]").forEach((el) => el.setAttribute("aria-label", t(el.dataset.i18nAria)));
  document.querySelectorAll("[data-i18n-title]").forEach((el) => el.setAttribute("title", t(el.dataset.i18nTitle)));
  $("lang").textContent = t("lang.switch_short");
  if (last) render(last);
}

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text != null) node.textContent = text;
  return node;
}

function svg(tag, attrs, text) {
  const node = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, v);
  if (text != null) node.textContent = text;
  return node;
}

const clock = (ts) => (ts ? new Date(ts * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false }) : "–");

/* ---- status bar ---- */
function renderBar(s) {
  const bar = $("bar");
  const state = !s.worker ? "idle" : s.stopped ? "stopped" : "running";
  bar.dataset.state = state;
  $("run-label").textContent = t(state === "idle" ? "status.no_worker" : `status.${state}`);
  $("model").textContent = s.mode === "offline" ? t("status.mode_offline") : s.model;
  $("cost").textContent = t("status.cost_of", { spent: Number(s.spent_today_usd).toFixed(2), limit: Number(s.limit_usd).toFixed(0) });
  $("queued").textContent = String(s.queued ?? 0);
  $("stop-now").disabled = $("stop-undo").disabled = !s.worker || !!s.stopped;
  const note = $("stop-note");
  if (s.stopped && s.stop && s.stop.by) {
    note.textContent = `${t(s.stop.undo ? "stop.done_undo" : "stop.done", { by: s.stop.by })} ${t("stop.resume_hint")}`;
    note.hidden = false;
  } else if (!note.dataset.error) {
    note.hidden = true;
  }
}

/* ---- the box world ---- */
const STARS = [[24, 22], [70, 48], [118, 18], [196, 36], [250, 14], [304, 44], [356, 20], [420, 40], [452, 16], [96, 76], [388, 70], [226, 66]];
const SERVICES = ["shop-web", "shop-worker", "reports-cron"];

function renderWorld(s) {
  const root = $("world");
  root.replaceChildren(svg("title", { id: "world-title" }, t("world.title")));
  root.classList.toggle("stopped", !!s.stopped);
  STARS.forEach(([x, y], i) => root.append(svg("circle", { cx: x, cy: y, r: i % 3 ? 1.2 : 1.8, class: "w-star", style: `animation-delay:${-i * 0.7}s` })));
  root.append(svg("line", { x1: 0, y1: 270, x2: 480, y2: 270, class: "w-ground" }));
  const w = s.world;
  const sample = (w && w.sample) || {};
  const active = (w && w.active) || [];
  const kinds = new Set(active.map((a) => a.kind || (a.labels || {}).alertname));
  root.append(svg("text", { x: 456, y: 104, "text-anchor": "end", class: "w-clock" }, w && w.sampled_at ? clock(w.sampled_at).slice(0, 5) : "--:--"));

  /* the rack: one slot per managed service */
  root.append(svg("rect", { x: 24, y: 112, width: 220, height: 158, rx: 6, class: "w-rack" }));
  SERVICES.forEach((name, i) => {
    const y = 128 + i * 46;
    const state = (sample.services || {})[name] || "";
    const down = ["FATAL", "BACKOFF", "EXITED", "MISSING"].includes(state) || (kinds.has("service_down") && active.some((a) => (a.labels || {}).service === name));
    root.append(svg("rect", { x: 38, y, width: 192, height: 34, rx: 4, class: "w-slot" }));
    root.append(svg("circle", { cx: 56, cy: y + 17, r: 5, class: `w-led${down ? " down" : state === "STOPPED" ? " paused" : ""}` }));
    root.append(svg("text", { x: 72, y: y + 15, class: "w-label" }, name));
    root.append(svg("text", { x: 72, y: y + 28, class: "w-sub" }, state ? (down ? t("world.svc_down") : state.toLowerCase()) : "–"));
  });

  /* three gauges: CPU, memory, worst disk */
  const disks = Object.values(sample.disk_pct || {});
  const gauges = [
    ["world.cpu", sample.cpu_pct, kinds.has("cpu_high")],
    ["world.memory", sample.memory_pct, kinds.has("memory_high")],
    ["world.disk", disks.length ? Math.max(...disks) : null, kinds.has("disk_high")],
  ];
  gauges.forEach(([key, pct, hot], i) => {
    const x = 282 + i * 64, top = 130, h = 120;
    const v = pct == null ? 0 : Math.max(0, Math.min(100, Number(pct)));
    root.append(svg("rect", { x, y: top, width: 34, height: h, rx: 4, class: "w-tube" }));
    root.append(svg("rect", { x: x + 3, y: top + 3 + (h - 6) * (1 - v / 100), width: 28, height: (h - 6) * (v / 100), rx: 2, class: `w-fill${hot ? " hot" : ""}` }));
    root.append(svg("text", { x: x + 17, y: top - 8, "text-anchor": "middle", class: "w-value" }, pct == null ? "–" : `${Math.round(v)}%`));
    root.append(svg("text", { x: x + 17, y: 288, "text-anchor": "middle", class: "w-sub" }, t(key)));
  });

  $("world-caption").textContent = w && w.sampled_at ? t("world.caption", { time: clock(w.sampled_at) }) : t("world.none");
  const list = $("alerts");
  list.replaceChildren();
  if (!active.length) list.append(el("li", "none", t("world.no_alerts")));
  active.forEach((a) => list.append(el("li", "", (a.annotations || {}).summary || a.kind)));
}

/* ---- timeline ---- */
function describe(e) {
  switch (e.kind) {
    case "saw": return [t("line.saw", e), e.text, "warn"];
    case "llm": return e.error ? [t("line.llm_error", e), "", "bad"] : [t("line.llm", e), e.stop_reason || "", ""];
    case "called": return [t(e.read ? "line.read" : "line.act", e), e.args || "", e.read ? "" : "warn"];
    case "got": return e.ok ? [t("line.got_ok", e), "", ""] : [t("line.got_fail", e), "", "bad"];
    case "decided": return e.allowed ? [t("line.allowed", e), e.args || "", "ok"] : [t("line.refused", e), "", "bad"];
    case "verify": return [t(e.ok ? "line.verify_ok" : "line.verify_fail", e), e.detail || "", e.ok ? "ok" : "bad"];
    case "undo": return [t(e.ok ? "line.undo_ok" : "line.undo_fail", e), e.detail || "", e.ok ? "warn" : "bad"];
    case "escalate": return [t("line.escalate", e), "", "warn"];
    case "halt": return [t("line.halt", e), "", "bad"];
    default: return [e.kind, "", ""];
  }
}

function renderTimeline(list, rows, key) {
  list.replaceChildren();
  rows.forEach((e) => {
    const [line, detail, tone] = describe(e);
    const li = el("li");
    if (tone) li.dataset.tone = tone;
    const id = `${key}:${e.seq}`;
    if (last && !seen.has(id) && key === "live") li.className = "fresh";
    seen.add(id);
    const kind = el("div", "tl-kind", t(`kind.${e.kind}`));
    const time = el("time", null, clock(e.ts));
    kind.append(time);
    const main = el("div", "tl-main");
    main.append(el("p", "tl-line", line));
    if (detail) main.append(el("p", "tl-detail", detail));
    li.append(kind, main);
    list.append(li);
  });
}

function resultFor(s, id) { return (s.incidents || []).find((r) => r.incident_id === id); }

function statusWord(r) { return r.red ? t("result.red") : t(`result.${r.status}`); }

function renderIncident(s) {
  const focus = s.focus;
  $("incident-title").textContent = t(s.current ? "incident.title" : "incident.latest");
  const r = resultFor(s, focus);
  $("incident-meta").textContent = focus ? [focus, r ? statusWord(r) : t("result.open")].join("  ") : "";
  renderTimeline($("timeline"), s.timeline || [], "live");
  const empty = $("incident-empty");
  empty.hidden = !!(s.timeline && s.timeline.length);
  empty.textContent = t(focus ? "incident.no_trace" : "incident.none");
}

function renderResults(s) {
  const list = $("results");
  const rows = s.incidents || [];
  $("results-empty").hidden = rows.length > 0;
  list.replaceChildren();
  rows.forEach((r) => {
    const li = el("li");
    const b = el("button");
    b.type = "button";
    b.setAttribute("aria-pressed", String(list.dataset.open === r.incident_id));
    b.title = t("incidents.open");
    const pill = el("span", "pill", statusWord(r));
    pill.dataset.status = r.red ? "red" : r.status;
    const extra = [t("incidents.actions", { n: (r.actions || []).length })];
    if (r.usd) extra.push(t("incidents.cost", { usd: Number(r.usd).toFixed(4) }));
    b.append(el("span", "r-id", `${r.incident_id}  ${r.kind}`), pill, el("span", "r-reason", `${r.reason || ""}  ${extra.join(", ")}`));
    b.addEventListener("click", () => { list.dataset.open = r.incident_id; openTimeline(r.incident_id, $("results-timeline")); renderResults(last); });
    li.append(b);
    list.append(li);
  });
}

async function openTimeline(id, target) {
  const res = await fetch(`/api/incident/${encodeURIComponent(id)}`, { cache: "no-store" });
  if (!res.ok) { target.replaceChildren(); return false; }
  renderTimeline(target, (await res.json()).timeline, id);
  return true;
}

function render(s) {
  last = s;
  renderBar(s);
  renderWorld(s);
  renderIncident(s);
  renderResults(s);
}

/* ---- kill switch ---- */
async function stop(undo) {
  const note = $("stop-note");
  $("stop-now").disabled = $("stop-undo").disabled = true;
  note.textContent = t("stop.sending");
  note.hidden = false;
  delete note.dataset.error;
  try {
    const res = await fetch("/stop", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ undo, by: "dashboard" }) });
    if (!res.ok) throw new Error(String(res.status));
    const s = await (await fetch("/api/state", { cache: "no-store" })).json();
    render(s);
  } catch {
    note.dataset.error = "1";
    note.textContent = t("stop.failed");
    $("stop-now").disabled = $("stop-undo").disabled = false;
  }
}

/* ---- pages ---- */
function route() {
  const page = (location.hash || "#live").slice(1);
  const known = [...document.querySelectorAll("main .page")].map((p) => p.dataset.page);
  const current = known.includes(page) ? page : "live";
  document.querySelectorAll("main .page").forEach((p) => { p.hidden = p.dataset.page !== current; });
  document.querySelectorAll(".nav a").forEach((a) => {
    if (a.dataset.page === current) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
}

// Morning report: the server sends markdown (the same text it mails); only headings, paragraphs, bullet lists, bold
// and tables are used, so they are built as DOM nodes with textContent (no HTML from the server is ever injected).
function inline(el, text) {
  text.split(/\*\*(.+?)\*\*/).forEach((part, i) => {
    if (!part) return;
    if (i % 2) { const b = document.createElement("strong"); b.textContent = part; el.append(b); } else el.append(part);
  });
}

function cells(line) { return line.replace(/^\||\|$/g, "").split("|").map((c) => c.trim()); }

function renderReport(md, target) {
  target.replaceChildren();
  const lines = md.split("\n");
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (!line.trim()) continue;
    if (line.startsWith("#")) {
      const h = document.createElement(line.startsWith("## ") ? "h3" : "h2");
      h.textContent = line.replace(/^#+\s*/, "");
      target.append(h);
    } else if (line.startsWith("- ")) {
      const ul = document.createElement("ul");
      for (; i < lines.length && lines[i].startsWith("- "); i++) {
        const li = document.createElement("li"); inline(li, lines[i].slice(2)); ul.append(li);
      }
      i--; target.append(ul);
    } else if (line.startsWith("|")) {
      const wrap = document.createElement("div"); wrap.className = "report-table"; wrap.tabIndex = 0;
      const table = document.createElement("table");
      const head = cells(line); const thead = table.createTHead().insertRow();
      head.forEach((c) => { const th = document.createElement("th"); th.scope = "col"; th.textContent = c; thead.append(th); });
      const tbody = table.createTBody();
      for (i += 2; i < lines.length && lines[i].startsWith("|"); i++) {
        const row = tbody.insertRow();
        cells(lines[i]).forEach((c) => { inline(row.insertCell(), c); });
      }
      i--; wrap.append(table); target.append(wrap);
    } else {
      const p = document.createElement("p"); inline(p, line); target.append(p);
    }
  }
}

async function loadReport() {
  const hours = $("report-hours").value;
  try {
    const res = await fetch(`/api/report?hours=${encodeURIComponent(hours)}`, { cache: "no-store" });
    if (!res.ok) throw new Error(String(res.status));
    renderReport((await res.json()).markdown, $("report-body"));
    $("report-error").hidden = true;
  } catch {
    $("report-body").replaceChildren();
    $("report-error").hidden = false;
  }
}

function connect() {
  const src = new EventSource("/api/events");
  src.addEventListener("state", (ev) => render(JSON.parse(ev.data)));
  src.onerror = () => {
    if (!last) return;
    $("run-label").textContent = t("status.offline_stream");
    $("bar").dataset.state = "idle";
  };
}

document.addEventListener("DOMContentLoaded", async () => {
  $("lang").addEventListener("click", () => loadLang(lang === "en" ? "ms" : "en"));
  $("stop-now").addEventListener("click", () => stop(false));
  $("stop-undo").addEventListener("click", () => stop(true));
  $("replay-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const ok = await openTimeline($("replay-id").value.trim(), $("replay-timeline"));
    $("replay-error").hidden = ok;
  });
  $("report-form").addEventListener("submit", (ev) => { ev.preventDefault(); loadReport(); });
  window.addEventListener("hashchange", () => { route(); if (location.hash === "#report") loadReport(); });
  route();
  await loadLang(lang === "ms" ? "ms" : "en");
  if (location.hash === "#report") loadReport();
  try { render(await (await fetch("/api/state", { cache: "no-store" })).json()); } catch { /* the stream will retry */ }
  connect();
});
