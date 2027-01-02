// Hesper's pages: the popover (#home), a meeting (#meeting/ID), Settings (#settings/PANE) and the
// first launch (#welcome). The app (C#) holds the recorder, the engine and the files; this asks
// it things with call(cmd, args) and redraws on its "state" / "live" events.
"use strict";

// ---------- bridge ----------
const host = window.chrome?.webview;
let nextId = 1;
const waiting = new Map();
function call(cmd, args = {}) {
  if (!host) return Promise.resolve(null);  // opened in a plain browser (design preview)
  const id = nextId++;
  return new Promise((resolve, reject) => {
    waiting.set(id, { resolve, reject });
    host.postMessage({ id, cmd, args });
  });
}
const handlers = {};
host?.addEventListener("message", e => {
  const m = e.data;
  if (m.id && waiting.has(m.id)) {
    const w = waiting.get(m.id); waiting.delete(m.id);
    m.error ? w.reject(new Error(m.error)) : w.resolve(m.result);
  } else if (m.event) handlers[m.event]?.(m.data);
});

// ---------- translations (the Mac app's: English text → translation) ----------
let words = {};
const LANGS = { en: "English", fr: "Français", es: "Español", pt: "Português", ja: "日本語", "zh-Hans": "简体中文" };
// Windows-only texts (English key → translation), in i18n-windows.json, and Linux's in
// i18n-linux.json (the Linux app, linux/Hesper, shows these pages too); the Mac files have the rest
let winWords = {};
const linux = () => state?.platform === "linux";
const desktop = () => state?.desktop ?? {};  // Linux: {tray, wayland, onTop, hotkeys, calls}
function tr(key, ...args) {
  let s = words[key] ?? winWords[key] ?? key;
  // Numbered slots ("%2$@ … %1$@": a language that says them in another order), else in order;
  // functions, not strings, so a "$" in a meeting's name stays as it is
  if (/%\d\$@/.test(s)) return s.replace(/%(\d)\$@/g, (_, n) => String(args[n - 1] ?? ""));
  for (const a of args) s = s.replace("%@", () => String(a));
  return s;
}
let lang = "en";
async function loadLanguage(settings) {
  const want = settings?.AppLanguage || navigator.language;
  lang = want.startsWith("zh") ? "zh-Hans" : Object.keys(LANGS).find(l => want.toLowerCase().startsWith(l)) ?? "en";
  words = lang === "en" ? {} : (await call("i18n", { lang })) ?? {};
  winWords = lang === "en" ? {} : linux() ? (await call("osWords", { lang })) ?? {}
           : (await fetch("i18n-windows.json").then(r => r.json()).catch(() => ({})))[lang] ?? {};
  document.documentElement.lang = lang;
}

// ---------- helpers ----------
const $ = sel => document.querySelector(sel);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const locale = () => (lang === "zh-Hans" ? "zh-CN" : lang);
function fmtDuration(sec) {
  sec = Math.max(0, Math.round(sec || 0));
  const h = Math.floor(sec / 3600), m = Math.floor(sec / 60) % 60, s = sec % 60;
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
}
const fmtDate = iso => new Date(iso).toLocaleString(locale(), { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const fmtTime = sec => { sec = Math.floor(sec); return `${String(Math.floor(sec / 60)).padStart(2, "0")}:${String(sec % 60).padStart(2, "0")}`; };
const isToday = iso => new Date(iso).toDateString() === new Date().toDateString();
const meetingTitle = m => m.title || tr(m.notepad ? "Notes" : "Meeting");

// Icons: the brand glyph (star over a horizon line, 18-unit box) and a few line icons
const STAR = "M9 2Q9 7 14 7Q9 7 9 12Q9 7 4 7Q9 7 9 2Z";
const glyph = (color = "currentColor", outlined = false) =>
  `<svg viewBox="0 0 18 18"><path d="${STAR}" ${outlined ? `fill="none" stroke="${color}" stroke-width="1.1"` : `fill="${color}"`}/><rect x="2" y="14.2" width="14" height="1.6" rx=".8" fill="${color}"/></svg>`;
const appIcon = size => `<svg width="${size}" height="${size}" viewBox="0 0 100 100" aria-label="Hesper">
  <defs><clipPath id="sq${size}"><rect width="100" height="100" rx="22"/></clipPath></defs>
  <rect width="100" height="100" rx="22" fill="#1B1F2E"/>
  <g clip-path="url(#sq${size})"><circle cx="50" cy="132" r="64" fill="#2E3550" stroke="rgba(242,181,68,.9)" stroke-width="2.2"/></g>
  <path d="M50 22Q50 38 64 38Q50 38 50 54Q50 38 36 38Q50 38 50 22Z" fill="#F2B544"/>
  <rect x="1.5" y="1.5" width="97" height="97" rx="20.5" fill="none" stroke="rgba(255,255,255,.2)" stroke-width="3"/></svg>`;  // a light rim: the dark theme's background is the icon's own colour
const ICONS = {
  gear: '<path d="M6.9 1.5h2.2l.4 1.9 1.3.6 1.7-1 1.5 1.5-1 1.7.6 1.3 1.9.4v2.2l-1.9.4-.6 1.3 1 1.7-1.5 1.5-1.7-1-1.3.6-.4 1.9H6.9l-.4-1.9-1.3-.6-1.7 1-1.5-1.5 1-1.7-.6-1.3-1.9-.4V6.9l1.9-.4.6-1.3-1-1.7 1.5-1.5 1.7 1 1.3-.6z"/><circle cx="8" cy="8" r="2.2"/>',
  more: '<circle cx="3.5" cy="8" r=".9" fill="currentColor"/><circle cx="8" cy="8" r=".9" fill="currentColor"/><circle cx="12.5" cy="8" r=".9" fill="currentColor"/>',
  search: '<circle cx="7" cy="7" r="4.5"/><path d="M10.5 10.5 14 14"/>',
  list: '<path d="M5.5 4h8M5.5 8h8M5.5 12h8"/><circle cx="2.5" cy="4" r=".6" fill="currentColor"/><circle cx="2.5" cy="8" r=".6" fill="currentColor"/><circle cx="2.5" cy="12" r=".6" fill="currentColor"/>',
  check: '<path d="M2 4.5l1.5 1.5L6 3.5M2 10.5l1.5 1.5L6 9.5M8.5 5h5.5M8.5 11h5.5"/>',
  doc: '<path d="M4 1.5h5.5L12.5 4.5v10h-8.5z" fill="currentColor" stroke="none"/><path d="M6 8h4.5M6 10.5h4.5" stroke="var(--bg)"/>',
  wave: '<path d="M2 8h1.5M5 5v6M8 3v10M11 5.5v5M14 8h-1"/>',
  warn: '<path d="M8 2 15 14H1z" fill="currentColor" stroke="none"/><path d="M8 6.5v3.5M8 12v.2" stroke="var(--bg)"/>',
  chevron: '<path d="M6 3.5 10.5 8 6 12.5"/>',
  plus: '<circle cx="8" cy="8" r="6"/><path d="M8 5.2v5.6M5.2 8h5.6"/>',
  close: '<path d="M4.5 4.5l7 7M11.5 4.5l-7 7"/>',
  mic: '<rect x="5.5" y="1.5" width="5" height="8" rx="2.5"/><path d="M3 7.5a5 5 0 0 0 10 0M8 12.5v2"/>',
  speaker: '<path d="M2 6h2.5L8 3v10L4.5 10H2z"/><path d="M10.5 5.5a3.5 3.5 0 0 1 0 5M12.5 3.5a6.5 6.5 0 0 1 0 9"/>',
  person: '<circle cx="8" cy="5.5" r="2.8"/><path d="M2.5 14.5c.8-3 3-4.5 5.5-4.5s4.7 1.5 5.5 4.5"/>',
  bell: '<path d="M4 11V7a4 4 0 0 1 8 0v4l1.5 1.5h-11zM6.5 14a1.6 1.6 0 0 0 3 0"/>',
  lock: '<rect x="3" y="7" width="10" height="7.5" rx="1.5"/><path d="M5 7V5a3 3 0 0 1 6 0v2"/>',
  cpu: '<rect x="4" y="4" width="8" height="8" rx="1"/><path d="M6 1.5v2.5M10 1.5v2.5M6 12v2.5M10 12v2.5M1.5 6h2.5M1.5 10h2.5M12 6h2.5M12 10h2.5"/>',
  voices: '<circle cx="6" cy="5.5" r="2.5"/><path d="M1.5 14c.6-2.5 2.4-4 4.5-4s3.9 1.5 4.5 4M11.5 4.5a3 3 0 0 1 0 4.5M13.5 2.5a6 6 0 0 1 0 8.5"/>',
  info: '<circle cx="8" cy="8" r="6.5"/><path d="M8 7.5v4M8 5v.2"/>',
  window: '<rect x="1.5" y="3" width="13" height="10.5" rx="1.5"/><path d="M1.5 6h13"/><path d="M11 8.5v3M9.5 10h3"/>',
  pin: '<path d="M6 1.8h4l-.6 4.2 2.6 2.4H4l2.6-2.4zM8 8.4v5.8"/>',
  pause: '<path d="M5.5 3.5v9M10.5 3.5v9"/>',
  play: '<path d="M5 3.2v9.6L12.5 8z" fill="currentColor"/>',
  stop: '<rect x="4" y="4" width="8" height="8" rx="1" fill="currentColor"/>',
  star: '<path d="M8 1.8l1.9 3.9 4.2.6-3 3 .7 4.2L8 11.5l-3.8 2 .7-4.2-3-3 4.2-.6z" fill="currentColor" stroke="none"/>',
  pencil: '<path d="M10.5 2.5l3 3-8 8H2.5v-3z"/>',
  quote: '<path d="M3 4h10v6.5H8L5 13v-2.5H3z"/>',
};
const icon = (name, cls = "icon") => `<svg class="${cls}" viewBox="0 0 16 16">${ICONS[name]}</svg>`;

let state = null;
async function refresh() { state = await call("state"); markPlatform(); }
// <html class="linux">: app.css draws some controls itself there
function markPlatform() { document.documentElement.classList.toggle("linux", linux()); }

// Menus (⋯): items = [{label, action, danger, disabled} | "-"]
function openMenu(anchor, items, x = null, y = null) {
  closeMenu();
  const m = document.createElement("div");
  m.className = "menu";
  m.innerHTML = items.map((it, i) => it === "-" ? "<hr>" :
    `<button data-i="${i}" class="${it.danger ? "danger" : ""}" ${it.disabled ? "disabled" : ""}>${esc(it.label)}</button>`).join("");
  document.body.appendChild(m);
  const r = anchor.getBoundingClientRect();
  m.style.top = Math.max(6, Math.min(y ?? r.bottom + 4, innerHeight - m.offsetHeight - 6)) + "px";
  m.style.left = Math.max(6, Math.min(x ?? r.right - m.offsetWidth, innerWidth - m.offsetWidth - 6)) + "px";
  m.onclick = e => { const b = e.target.closest("button"); if (b) { closeMenu(); items[b.dataset.i].action(); } };
  setTimeout(() => addEventListener("click", closeMenu, { once: true }), 0);
}
function closeMenu() { document.querySelectorAll(".menu").forEach(m => m.remove()); }

/// "Overdue · 23 Oct", "Due today", "Due tomorrow", "Due Friday", "Due 30 Oct", or the due text when no date (DueBadge on the Mac).
function dueBadge(a, done) {
  if (!a.due_date) return a.due && a.due !== "—" ? `<span class="caption">${esc(a.due)}</span>` : "";
  const day = new Date(a.due_date + "T00:00");
  const days = Math.round((day - new Date(new Date().toDateString())) / 864e5);
  const date = day.toLocaleDateString(locale(), { day: "numeric", month: "short" });
  const [text, cls] = days < 0 ? [tr("Overdue · %@", date), "late"] : days === 0 ? [tr("Due today"), "soon"] : days === 1 ? [tr("Due tomorrow"), "soon"]
    : days < 7 ? [tr("Due %@", day.toLocaleDateString(locale(), { weekday: "long" })), "week"] : [tr("Due %@", date), ""];
  return `<span class="due ${done ? "" : cls}">${esc(text)}</span>`;
}
const mine = a => {
  const me = (state?.settings?.MyName || "").trim().toLowerCase();
  return me && a.owner.toLowerCase().split(/[\s,&+]+/).some(w => w && me.split(/\s+/)[0] === w);
};
function openTodos(m) { return (m.actions || []).map((a, i) => ({ a, i, m })).filter(t => !m.done.includes(t.i)); }

// ============================================================ asking inside the page
// A small dialog in the page (a system one would take the focus from the popover and close it).
function ask(title, body, ok, danger = false, cancel = tr("Cancel")) {
  return new Promise(resolve => {
    const d = document.createElement("div");
    d.className = "overlay";
    d.innerHTML = `<div class="dialog"><b>${esc(title)}</b>${body ? `<div class="caption">${esc(body)}</div>` : ""}
      <div class="row"><span class="grow"></span><button class="btn" data-a="0">${esc(cancel)}</button>
      <button class="btn ${danger ? "danger" : "primary"}" data-a="1">${esc(ok)}</button></div></div>`;
    document.body.appendChild(d);
    d.onclick = e => { const a = e.target.closest("[data-a]")?.dataset.a; if (a != null || e.target === d) { d.remove(); resolve(a === "1"); } };
  });
}

// ============================================================ the popover
let tab = "today", search = "", hits = null, homeView = "home", template = null, todoMine = true, todoShowDone = false;

const detachedWindow = () => route().arg === "detached";

function renderHome() {
  document.title = "Hesper";
  const upd = state?.update?.available;
  const onTop = state?.settings?.DetachedOnTop;
  $("#app").innerHTML = `
  <div class="popover">
    <div class="pop-header">
      ${homeView !== "home" ? `<button class="icon-btn" id="back" title="${L("Back")}">‹</button>` : appIcon(30)}
      <div class="grow">
        ${homeView === "todos" ? `<div class="headline">${L("To-dos")}</div>` : homeView === "week" ? `<div class="headline">${L("This week")}</div>` : homeView.startsWith("brief/") ? `<div class="headline">${L("Still open")}</div>` : `
        <div class="headline">${esc(new Date().toLocaleDateString(locale(), { weekday: "long" }).replace(/^./, c => c.toUpperCase()))}</div>
        <div class="caption">${esc(new Date().toLocaleDateString(locale(), { day: "numeric", month: "long" }))}</div>`}
      </div>
      ${upd ? `<button class="badge" id="update" title="${L("A new version of Hesper is available")}">${L("Update")}</button>` : ""}
      ${homeView !== "home" || (linux() && !desktop().onTop) ? "" : detachedWindow()
        ? `<button class="icon-btn ${onTop ? "on" : ""}" id="pin" title="${L(onTop ? "Stop keeping this window on top" : "Keep this window on top")}">${icon("pin")}</button>`
        : `<button class="icon-btn" id="detach" title="${L("Open in a window (close it to go back to the notification area)")}">${icon("window")}</button>`}
      <button class="icon-btn" id="gear" title="${L("Settings")}">${icon("gear")}</button>
      <button class="icon-btn" id="more" title="${L("More")}">${icon("more")}</button>
    </div>
    <hr>
    <div class="pop-scroll" id="content"></div>
    ${homeView === "home" ? `<div class="pop-footer">
      <div class="search">${icon("search")}<input id="q" placeholder="${L("Search or ask")}" value="${esc(search)}" spellcheck="false"></div>
      <div class="tabs" id="tabs"></div>
    </div>` : ""}
  </div>`;
  $("#back") && ($("#back").onclick = () => { homeView = "home"; renderHome(); });
  $("#update") && ($("#update").onclick = () => call("openSettings", { pane: "about" }));
  $("#gear").onclick = () => call("openSettings", { pane: "" });
  $("#detach") && ($("#detach").onclick = () => call("detach"));
  $("#pin") && ($("#pin").onclick = async () => { await call("keepOnTop", { on: !onTop }); await refresh(); renderHome(); });
  $("#more").onclick = e => { e.stopPropagation(); openMenu($("#more"), [
    { label: tr("Take notes without recording…"), action: () => call("newNotepad") },
    "-",
    { label: tr("Transcribe an audio file…"), action: () => call("importFile", { transcript: false, title: tr("Choose a meeting recording to transcribe") }), disabled: !state.ready },
    { label: tr("Import a transcript…"), action: () => call("importFile", { transcript: true, title: tr("Import a transcript…") }), disabled: !state.ready },
    { label: tr("Open notes folder"), action: () => call("openFolder") },
    { label: tr("This week"), action: () => { homeView = "week"; renderHome(); } },
    "-",
    { label: tr("Quit Hesper"), action: () => call("quit") },
  ]); };
  const q = $("#q");
  if (q) {
    q.oninput = async () => {
      search = q.value;
      hits = search.trim() ? await call("search", { q: search }) : null;
      drawContent(); drawTabs();
    };
    q.onkeydown = e => {
      if (e.key === "Enter" && search.trim()) call("ask", { q: search.trim() });
      if (e.key === "Escape") { if (search) { q.value = ""; q.oninput(); } else if (!detachedWindow()) call("hide"); }
    };
    drawTabs();
  }
  drawContent();
}

function drawTabs() {
  if (!$("#tabs")) return;
  const t = (id, svg, label, count = 0) =>
    `<button class="tab ${tab === id && !search ? "selected" : ""}" data-tab="${id}">${svg}<span>${esc(tr(label))}${count ? " · " + count : ""}</span></button>`;
  const myOpen = (state?.meetings ?? []).flatMap(openTodos).filter(x => mine(x.a)).length;
  $("#tabs").innerHTML = t("today", glyph(), "Today") + t("meetings", icon("list"), "Meetings") + t("todos", icon("check"), "To-dos", myOpen);
  $("#tabs").onclick = e => {
    const b = e.target.closest(".tab"); if (!b) return;
    tab = b.dataset.tab; search = ""; hits = null; $("#q").value = "";
    drawContent(); drawTabs();
  };
}

function drawContent() {
  const el = $("#content");
  if (!el || !state) return;
  const parts = [];
  if (homeView === "todos") parts.push(allTodos());
  else if (homeView === "week") parts.push(weekView());
  else if (homeView.startsWith("brief/")) parts.push(briefView(homeView.slice(6)));
  else {
    if (!state.ready) parts.push(setupCard());
    else parts.push(hero());
    if (state.memory) parts.push(memoryCard(state.memory));
    if (state.betterModel && !state.recording) parts.push(modelTipCard(state.betterModel));
    if (state.laterPending && !state.recording) parts.push(laterCard());
    if (state.job && !["ask", "model", "check"].includes(state.job.kind)) parts.push(jobCard(state.job));
    if (state.answer) parts.push(answerCard(state.answer));
    parts.push("<hr>");
    if (search.trim()) parts.push(meetingList(state.meetings.filter(m => hits?.includes(m.id)), tr("No meeting mentions that. Press ↩ to ask.")));
    else if (tab === "meetings") parts.push(meetingList(state.meetings, tr("Your meetings will appear here.")));
    else if (tab === "todos") parts.push(todoList());
    else parts.push(today());
  }
  // Your notes being typed while recording: the box drawn again keeps the text, the cursor and the focus
  const typing = document.activeElement?.id === "live-notes" ? [document.activeElement.selectionStart, document.activeElement.selectionEnd] : null;
  el.innerHTML = parts.join("");
  el.onclick = onContentClick;
  el.oncontextmenu = onContentMenu;
  el.oninput = e => { if (e.target.id === "live-notes") typed(e.target.value); };
  if (typing && $("#live-notes")) { $("#live-notes").focus(); $("#live-notes").setSelectionRange(...typing); }
  drawLive();
}

// ---- 0.7.2: notes typed while recording, the better-model tip, the week
let liveNotes = "", liveFor = null, liveTimer = null;
/// The notes typed for this recording (the app's copy when the page opens on it).
function liveText(r) {
  if (liveFor !== r.id) { liveFor = r.id; liveNotes = r.notes ?? ""; }
  return liveNotes;
}
/// Saved a second after the last key (meeting.json "my_notes").
function typed(text) {
  liveNotes = text;
  clearTimeout(liveTimer);
  liveTimer = setTimeout(flushNotes, 1000);
}
function flushNotes() {
  if (!liveTimer) return;
  clearTimeout(liveTimer); liveTimer = null;
  call("liveNotes", { text: liveNotes });
}

function modelTipCard(b) {
  return `<div class="card"><div class="row"><span style="color:var(--accent)">${icon("star")}</span><b>${esc(tr("Better notes with %@", b.name))}</b></div>
    <div class="caption">${esc(pc(tr("It's now recommended for this Mac instead of %@: more accurate to-dos, dates and summaries.", b.current)))}</div>
    <div class="row"><button class="btn small primary" data-act="switchModel">${esc(b.installed ? tr("Switch") : tr("Download and switch (%@ GB)", b.size.toFixed(1)))}</button>
      <button class="btn small" data-act="notNow">${L("Not now")}</button></div></div>`;
}

/// This week (Monday to Sunday): the numbers, overdue and open to-dos of mine, decisions, the meetings (WeekView on the Mac).
function weekView() {
  const now = new Date(), today0 = new Date(now.toDateString());
  const monday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - (now.getDay() + 6) % 7);
  const next = new Date(monday); next.setDate(monday.getDate() + 7);
  const week = state.meetings.filter(m => m.hasNotes && new Date(m.date) >= monday && new Date(m.date) < next);
  const ids = new Set(week.map(m => m.id));
  const overdueOf = a => a.due_date && new Date(a.due_date + "T00:00") < today0;
  const mineAll = state.meetings.flatMap(m => (m.actions || []).map((a, i) => ({ a, i, m, done: m.done.includes(i) }))).filter(x => mine(x.a));
  const open = mineAll.filter(x => ids.has(x.m.id) && !x.done && !overdueOf(x.a)).sort((x, y) => (x.a.due_date ?? "9999") < (y.a.due_date ?? "9999") ? -1 : 1);
  const overdue = mineAll.filter(x => !x.done && overdueOf(x.a));
  const done = mineAll.filter(x => ids.has(x.m.id) && x.done).length;
  const minutes = Math.floor(week.reduce((t, m) => t + (m.duration || 0), 0) / 60);
  const long = d => d.toLocaleDateString(locale(), { day: "numeric", month: "long", year: "numeric" });
  const stat = (v, l) => `<div class="stat"><div class="value mono">${esc(v)}</div><div class="caption">${esc(l)}</div></div>`;
  const decided = week.filter(m => m.decisions?.length);
  return `<div class="caption">${esc(long(monday))} – ${esc(long(new Date(next - 1)))}</div>
    <div class="stats">${stat(week.length, tr(week.length === 1 ? "meeting" : "meetings"))}${stat(minutes >= 60 ? `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, "0")}` : `${minutes} min`, tr("in meetings"))}${stat(open.length, tr("to-dos for you"))}${stat(done, tr("done"))}</div>
    ${overdue.length ? `<div><div class="section-title">${L("Overdue")}</div>${todoRows(overdue)}</div>` : ""}
    <div><div class="section-title">${L("Your open to-dos")}</div>${open.length ? todoRows(open) : `<div class="empty">${L("Nothing open for you from this week's meetings.")}</div>`}</div>
    ${decided.length ? `<div><div class="section-title">${L("Decisions")}</div>${decided.map(m => `<div class="caption" style="font-weight:600;margin:6px 0 2px">${esc(meetingTitle(m))}</div>
      <ul class="bullets">${m.decisions.map(d => `<li><span>${esc(d)}</span></li>`).join("")}</ul>`).join("")}</div>` : ""}
    ${week.length ? `<div><div class="section-title">${L("Meetings")}</div>${meetingList(week, "")}</div>` : ""}`;
}

function setupCard() {
  const s = state.setup;
  if (s) return `<div class="card"><div class="row"><div class="spinner"></div><div class="headline">${L("Hesper is setting up…")}</div></div>
    <div class="caption">${esc(tr(s.text))}</div>${progressBar(s.progress)}</div>`;
  return `<div class="card"><div class="headline">${L("Hesper isn't ready yet.")}</div>
    ${state.setupError ? `<div class="error-text">${esc(state.setupError)}</div>` : ""}
    <button class="btn primary" data-act="welcome">${L("Finish setting up")}</button></div>`;
}
const progressBar = p => p == null ? `<div class="progress indeterminate"><div></div></div>`
                                   : `<div class="progress"><div style="width:${Math.round(Math.min(1, p) * 100)}%"></div></div>`;
const templateName = id => tr(TEMPLATES.find(([v]) => v === id)?.[1] ?? "General");

function hero() {
  const r = state.recording;
  if (state.stopping || (r && stoppingId === r.id)) return stoppingCard();
  if (r) return `<div class="card">
      <div class="row"><div class="rec-dot ${r.paused ? "paused" : ""}"></div><div class="headline grow">${L(r.paused ? "Paused" : "Recording now")}</div><div class="title2 mono" id="clock">${fmtDuration(r.elapsed)}</div></div>
      ${r.event ? `<div class="caption ellipsis">${esc(tr("%@ · until %@", r.event.title, fmtClock(r.event.end)))}</div>` : ""}
      ${r.asking ? `<div class="ask-over"><b>${esc(tr(r.asking.key, ...r.asking.args))}</b>
        <button class="btn small" data-act="keep">${L("Keep recording")}</button></div>` : ""}
      <div class="meter">${icon("mic")}<span class="label">${L("Your mic")}</span><div class="bar"><div id="lv-mic"></div></div></div>
      <div class="meter">${icon("speaker")}<span class="label">${L("Meeting")}</span><div class="bar"><div id="lv-sys"></div></div></div>
      ${r.notices.map(n => `<div class="notice">${icon("warn")}<span>${esc(notice(n))}</span></div>`).join("")}
      <div class="row rec-tools">
        <button class="btn grow" data-act="pause" title="${L(r.paused ? "Go on recording" : "Stop recording for a while; the pause is left out of the notes")}">${icon(r.paused ? "play" : "pause")}${L(r.paused ? "Resume" : "Pause")}</button>
        <button class="btn grow" data-act="mark" ${r.paused ? "disabled" : ""} title="${esc(state.settings.MarkHotkey ? tr("Mark this moment as important (%@)", state.settings.MarkHotkey) : tr("Mark this moment as important"))}">${icon("star")}${esc(r.marks ? tr("Mark · %@", r.marks) : tr("Mark"))}</button>
      </div>
      <textarea class="field live-notes" id="live-notes" rows="3" placeholder="${L("Your notes (optional)…")}">${esc(liveText(r))}</textarea>
      <div class="caption2" style="margin-top:-6px">${L("Used for the summary. A line starting with [ ] becomes your to-do.")}</div>
      <button class="btn primary large" data-act="stop">■ ${L("Stop & create notes")}</button>
      <button class="plain" style="color:var(--danger);align-self:center" data-act="discard">${L("Discard this recording")}</button>
    </div>`;
  const t = template ?? state.settings.Template;
  const ev = state.calendar?.next, brief = state.calendar?.nextBrief;
  const now = ev && new Date(ev.start) <= new Date(Date.now() + 10 * 60000);
  const open = brief?.open?.length ?? 0;
  return `<div class="hero">
      <button class="record-btn" data-act="record" title="${L("Start recording")}" ${state.ready && !state.starting ? "" : "disabled"}>${state.starting ? `<div class="spinner"></div>` : glyph("#F2B544")}</button>
      <div class="grow" style="min-width:0"><div class="headline ellipsis">${ev && now ? esc(tr("Record %@", ev.title)) : L("Record")}</div>
        <div class="caption row" style="gap:4px">${ev && now ? `<span>${esc(tr("Now · %@ ·", fmtClock(ev.start)))}</span>` : ""}<button class="plain" style="color:var(--secondary)" data-act="template" title="${L("Meeting type: shapes the notes")}">${esc(templateName(t))} ▾</button>
          ${state.settings.Hotkey ? `<span>· ${esc(state.settings.Hotkey)}</span>` : ""}</div>
        ${brief ? `<button class="plain" data-brief="${esc(ev.id ?? ev.title)}">${esc(open === 0 ? tr("Notes from last time ›") : open === 1 ? tr("1 open to-do from last time ›") : tr("%@ open to-dos from last time ›", open))}</button>`
          : state.settings.AutoRecord ? `<div class="caption">${L("Records calls automatically")}</div>` : ""}
      </div>
      <button class="notepad-btn" data-act="notepad" title="${L("Take notes without recording (a client visit, a call on another phone…): Hesper puts them in order afterwards")}">${icon("pencil")}<span>${L("Notes")}</span></button>
    </div>`;
}

/// A model that ran out of memory on this PC, with what to do, until dismissed or another is chosen (MemoryCard on the Mac).
function memoryCard(w) {
  return `<div class="card"><div class="row" style="color:var(--warn)">${icon("warn")}<b>${L("Not enough memory")}</b></div>
    <div class="caption" style="color:var(--text)">${P(w.speech ? "Transcription ran out of memory on this Mac: a meeting couldn't be processed."
      : w.failed ? tr("%@ needs more memory than this Mac had free, so it couldn't finish.", w.name)
      : tr("%@ ran out of memory on a long meeting: its notes were written in parts, more slowly.", w.name))}</div>
    <div class="caption">${L("Choose a smaller model, or close other apps before long meetings.")}</div>
    <div class="row"><button class="btn small" data-act="models">${L("Choose a model…")}</button><span class="grow"></span>
      <button class="plain" style="color:var(--secondary)" data-act="dismissMemory">${L("Dismiss")}</button></div></div>`;
}

/// Between the click on Stop (or Discard) and the recording's files being closed: shown at once.
let stoppingId = null, discarding = false;
const stoppingCard = () => `<div class="card"><div class="row"><div class="spinner"></div>
  <div class="headline grow">${L(discarding ? "Discarding the recording…" : "Stopping the recording…")}</div></div></div>`;
function stopFromPage(discard) {
  flushNotes();  // the last words typed, before the recording closes
  stoppingId = state.recording?.id ?? null;
  discarding = discard;
  drawContent();
  call("stop", { discard });
}

/// The recorder's notices (English, from the app) in the app's language, with the Mac's texts where they exist.
function notice(n) {
  const m = n.match(/^(.*) isn't running — recording all PC audio instead\.$/);
  return m ? pc(tr("%@ isn't running — recording all Mac audio instead.", m[1])) : tr(n);
}

function laterCard() {
  const n = state.laterPending;
  return `<div class="card"><div class="row"><span class="grow">${esc(n === 1 ? tr("1 meeting waiting for its notes") : tr("%@ meetings waiting for their notes", n))}</span>
    <button class="btn small" data-act="writeNow" ${state.job ? "disabled" : ""}>${L("Write now")}</button></div></div>`;
}

function drawLive(live) {
  const r = live ?? state?.recording;
  if (!r || !$("#clock")) return;
  $("#clock").textContent = fmtDuration(r.elapsed);
  const w = lv => lv == null ? 0 : Math.min(100, Math.sqrt(lv) * 140);
  $("#lv-mic").style.width = w(r.mic) + "%";
  $("#lv-sys").style.width = w(r.system) + "%";
}

function jobCard(job) {
  const m = state.meetings.find(x => x.id === job.id);
  const name = m ? meetingTitle(m) : tr("meeting");
  const title = job.kind === "import" ? tr("Processing %@", job.file) : job.kind === "process" ? tr("Processing “%@”", name)
    : job.kind === "followup" ? tr("E-mail for “%@”", name) : job.kind === "organize" ? tr("Organising “%@”", m ? meetingTitle(m) : tr("notes"))
    : tr("Updating “%@”", name);
  const left = job.remaining == null ? "" : job.remaining < 60 ? tr("less than a minute left") : tr("about %@ min left", Math.round(job.remaining / 60));
  return `<div class="card"><div class="row"><div class="grow ellipsis" style="font-weight:500">${esc(title)}</div>
    ${job.waiting ? `<span class="caption2">${esc(tr("+%@ waiting", job.waiting))}</span>` : ""}</div>
    ${job.step ? `<div class="caption">${esc(tr(job.step))}${left ? " · " + esc(left) : ""}</div>` : ""}${progressBar(job.progress)}</div>`;
}

function answerCard(a) {
  const sources = a.result?.sources ?? [];
  return `<div class="card selectable"><div class="row"><div class="grow headline ellipsis">${esc(a.question)}</div>
      <button class="icon-btn" data-act="clearAnswer" title="${L("Close")}">✕</button></div>
    ${a.busy ? `<div class="row"><div class="spinner"></div><span class="caption">${L("Searching your meetings")}…</span></div>`
      : a.error ? `<div class="error-text">${esc(a.error)}</div>`
      : `<div class="answer">${esc(a.result?.answer ?? "")}</div>
         ${sources.length ? `<div class="section-title">${L("Sources")}</div>` + sources.map(s =>
           `<a data-open="${esc(s.id ?? s.folder?.split(/[\\/]/).pop() ?? "")}" class="caption">[${s.n}] ${esc(s.title)} — ${esc(s.date)}</a>`).join("<br>") : ""}
         <div class="caption2">${P("Answers come from your notes and transcripts, by the AI on this Mac. Check the sources for anything important.")}</div>`}
  </div>`;
}

function meetingRow(m) {
  const busy = state.busy.includes(m.id) || state.recording?.id === m.id;
  const status = busy ? `<div class="spinner"></div>`
    : m.error ? `<span style="color:var(--warn)">${icon("warn")}</span>`
    : m.notepad ? `<span class="${m.hasNotes ? "" : "secondary"}" style="${m.hasNotes ? "color:var(--accent)" : ""}">${icon("pencil")}</span>`
    : m.hasNotes ? `<span style="color:var(--accent)">${icon("doc")}</span>`
    : `<span class="secondary">${icon("wave")}</span>`;
  const open = openTodos(m).length;
  const sub = [fmtDate(m.date), m.duration ? fmtDuration(m.duration) : ""].filter(Boolean).join(" · ");
  return `<button class="meeting-row" data-open="${esc(m.id)}">
    <span class="status">${status}</span>
    <span class="grow"><div class="ellipsis" style="font-weight:500">${esc(meetingTitle(m))}</div><div class="caption">${esc(sub)}</div></span>
    ${open ? `<span class="badge">${esc(tr(open === 1 ? "%@ to-do" : "%@ to-dos", open))}</span>` : ""}
    <span class="secondary">${icon("chevron")}</span></button>`;
}
function meetingList(list, empty) {
  list = list.filter(m => m.id !== state.recording?.id);
  return list.length ? `<div class="list">${list.map(meetingRow).join("")}</div>` : `<div class="empty">${esc(empty)}</div>`;
}

function todoRows(items, withDone = false) {
  return `<div class="list">${items.map(({ a, i, m, done }) => `
    <button class="todo-row" data-done="${esc(m.id)}:${i}:${done ? 0 : 1}" title="${L(done ? "Mark as not done" : "Mark as done")}">
      <span class="box ${done ? "ticked" : ""}">${done ? "✓" : ""}</span>
      <span class="grow"><div style="${done ? "text-decoration:line-through;color:var(--secondary)" : ""}">${esc(a.task)}</div>
        <div class="row" style="gap:6px">${dueBadge(a, done)}<span class="caption2 ellipsis">${esc(todoMine ? "" : a.owner + " · ")}${esc(meetingTitle(m))}</span></div></span>
    </button>`).join("")}</div>`;
}
const dueKey = x => x.a.due_date ?? "9999";
function myTodos() {
  return state.meetings.flatMap(openTodos).filter(x => mine(x.a)).sort((x, y) => dueKey(x) < dueKey(y) ? -1 : dueKey(x) > dueKey(y) ? 1 : 0);
}
function todoList() {
  if (!state.settings.MyName) return `<div class="empty">${L("Set your name in Settings to see your to-dos.")}</div>`;
  const items = myTodos();
  return (items.length ? todoRows(items.slice(0, 8)) : `<div class="empty">${L("Nothing open. Nice.")}</div>`)
    + `<button class="plain" data-act="allTodos">${L("See all to-dos")}</button>`;
}
/// All to-dos: mine or everyone's, open or also done, by meeting (TodosView on the Mac)
function allTodos() {
  const items = state.meetings.flatMap(m => (m.actions || []).map((a, i) => ({ a, i, m, done: m.done.includes(i) })))
    .filter(x => (todoShowDone || !x.done) && (!todoMine || mine(x.a)));
  const groups = [...new Set(items.map(x => x.m.id))];
  return `<div class="row"><div class="segmented"><button class="${todoMine ? "on" : ""}" data-act="mine">${L("Mine")}</button>
      <button class="${todoMine ? "" : "on"}" data-act="everyone">${L("Everyone's")}</button></div><span class="grow"></span>
      <label class="check caption"><input type="checkbox" data-act="showDone" ${todoShowDone ? "checked" : ""}>${L("Done")}</label></div>
    ${todoMine && !state.settings.MyName ? `<div class="empty">${L("Set your name in Settings so Hesper knows which to-dos are yours.")}</div>` : ""}
    ${items.length === 0 ? `<div class="empty">${L("No open to-dos.")}</div>` : groups.map(id => {
      const m = state.meetings.find(x => x.id === id);
      return `<div><button class="section-title plain" data-open="${esc(id)}">${esc(meetingTitle(m))} · ${esc(fmtDate(m.date))}</button>${todoRows(items.filter(x => x.m.id === id))}</div>`;
    }).join("")}`;
}
const fmtClock = iso => new Date(iso).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" });

/// Today's calendar meetings, matched with what was recorded, plus unplanned recordings (a timeline).
function timeline() {
  const recorded = state.meetings.filter(m => isToday(m.date) && m.id !== state.recording?.id);
  const used = new Set();
  const items = (state.calendar?.today ?? []).map(e => {
    const match = recorded.find(m => !used.has(m.id) && m.calendar && (m.calendar.id === e.id || m.calendar.title === e.title));
    if (match) used.add(match.id);
    return { time: new Date(e.start), end: new Date(e.end), title: match ? meetingTitle(match) : e.title, event: e, meeting: match };
  });
  items.push(...recorded.filter(m => !used.has(m.id)).map(m => ({ time: new Date(m.date), title: meetingTitle(m), meeting: m })));
  items.sort((a, b) => a.time - b.time);
  const now = new Date();
  return `<div class="timeline">${items.map((it, k) => {
    const phase = it.meeting ? "done" : it.end && it.time <= new Date(now.getTime() + 300000) && it.end > now ? "now" : it.time > now ? "later" : "done";
    const color = phase === "now" ? "var(--recording)" : phase === "later" ? "var(--accent)" : "var(--secondary)";
    const open = it.meeting ? openTodos(it.meeting).length : 0;
    const key = it.event ? (it.event.id ?? it.event.title) : null;
    return `<div class="tl-item"><div class="tl-rail"><span class="tl-dot" style="background:${color};opacity:${phase === "later" ? .45 : 1}"></span>${k < items.length - 1 ? `<span class="tl-line"></span>` : ""}</div>
      <button class="tl-body" ${it.meeting ? `data-open="${esc(it.meeting.id)}"` : key && state.calendar.briefs?.[key]?.brief ? `data-brief="${esc(key)}"` : ""}>
        <div class="row"><span class="caption mono">${fmtClock(it.time)}</span><span class="grow ellipsis" style="font-weight:500">${esc(it.title)}</span>
        ${open ? `<span class="badge">${esc(tr(open === 1 ? "%@ to-do" : "%@ to-dos", open))}</span>` : ""}</div></button></div>`;
  }).join("")}</div>`;
}

/// Before a meeting: what's still open from the last one like it (BriefView on the Mac).
function briefView(key) {
  const b = state.calendar?.briefs?.[key];
  if (!b) return `<div class="empty">${L("No open to-dos from last time")}</div>`;
  const e = b.event, open = b.brief?.open ?? [];
  const last = state.meetings.find(m => m.id === b.brief?.last);
  const people = e.attendees?.length ? " · " + tr("%@ people", e.attendees.length + 1) : "";
  const highlights = b.brief?.highlights ?? [];
  return `<div><div class="headline">${esc(e.title)}</div><div class="caption">${esc(fmtClock(e.start))}–${esc(fmtClock(e.end))}${esc(people)}</div></div>
    ${state.recording ? "" : `<button class="btn primary large" data-act="record">● ${L("Start recording")}</button>`}
    <div><div class="section-title">${L("Still open")}</div>${open.length ? todoRows(open.map(o => ({ a: o.action, i: o.index, m: state.meetings.find(m => m.id === o.id) ?? { id: o.id, title: o.title } })))
      : `<div class="empty">${L("No open to-dos from last time")}</div>`}</div>
    ${last ? `<div><div class="section-title">${esc(tr("Last time · %@", new Date(last.date).toLocaleDateString(locale(), { day: "numeric", month: "short" })))}</div>
      ${highlights.length ? `<ul class="bullets">${highlights.map(h => `<li><span>${esc(h)}</span></li>`).join("")}</ul>` : ""}
      <button class="plain" data-open="${esc(last.id)}">${L("Open those notes")}</button></div>` : ""}`;
}

function today() {
  if (state.calendar?.on && state.calendar.available) {
    const week = new Date(); week.setDate(week.getDate() + 7);
    const due = state.settings.MyName ? myTodos().filter(x => x.a.due_date && new Date(x.a.due_date + "T00:00") <= week) : [];
    return timeline() + (due.length ? `<div><div class="section-title">${L("Your open to-dos")}</div>${todoRows(due)}</div>` : "");
  }
  const todays = state.meetings.filter(m => isToday(m.date));
  const week = new Date(); week.setDate(week.getDate() + 7);
  const due = state.settings.MyName ? myTodos().filter(x => x.a.due_date && new Date(x.a.due_date + "T00:00") <= week) : [];
  if (!state.meetings.length) return `<div class="empty">${L("Press record when your next meeting starts. Your notes and to-dos will show up here.")}</div>`;
  return `<div><div class="section-title">${L("Today's meetings")}</div>${todays.length ? meetingList(todays, "") : meetingList(state.meetings.slice(0, 3), "")}</div>
    ${due.length ? `<div><div class="section-title">${L("Your open to-dos")}</div>${todoRows(due)}</div>` : ""}`;
}

async function onContentClick(e) {
  const act = e.target.closest("[data-act]")?.dataset.act;
  const open = e.target.closest("[data-open]")?.dataset.open;
  const done = e.target.closest("[data-done]")?.dataset.done;
  const brief = e.target.closest("[data-brief]")?.dataset.brief;
  if (brief) { homeView = "brief/" + brief; renderHome(); return; }
  if (act === "record") { call("record", { template: template ?? "" }); template = null; }
  else if (act === "notepad") call("newNotepad");
  else if (act === "stop") stopFromPage(false);
  else if (act === "discard") { if (await ask(tr("Discard this recording?"), "", tr("Discard"), true)) stopFromPage(true); }
  else if (act === "clearAnswer") call("clearAnswer");
  else if (act === "welcome") call("openWelcome");
  else if (act === "writeNow") call("writeLaterNow");
  else if (act === "keep") call("keepRecording");
  else if (act === "pause") call("pause");
  else if (act === "mark") call("mark");
  else if (act === "switchModel") { const b = state.betterModel; call("useModel", { repo: b.repo, speech: false }); call("dismissModelTip", { repo: b.repo }); }
  else if (act === "notNow") call("dismissModelTip", { repo: state.betterModel.repo });
  else if (act === "models") call("openSettings", { pane: "models" });
  else if (act === "dismissMemory") call("dismissMemory");
  else if (act === "allTodos") { homeView = "todos"; renderHome(); }
  else if (act === "mine" || act === "everyone") { todoMine = act === "mine"; drawContent(); }
  else if (act === "showDone") { todoShowDone = e.target.checked; drawContent(); }
  else if (act === "template") {
    e.stopPropagation();
    openMenu(e.target.closest("[data-act]"), TEMPLATES.map(([v, l]) => ({ label: ((template ?? state.settings.Template) === v ? "✓ " : "") + tr(l), action: () => { template = v; drawContent(); } })));
  }
  else if (open) call("openMeeting", { id: open });
  else if (done) { const [id, i, d] = done.split(":"); await call("setDone", { id, index: +i, done: d === "1" }); }
}

function shareLabels() {
  return Object.fromEntries(["Summary", "Decisions", "Action items", "Open questions", "Meeting"].map(k => [k, tr(k)]));
}

async function onContentMenu(e) {
  const row = e.target.closest("[data-open]");
  if (!row) return;
  e.preventDefault();
  const id = row.dataset.open, m = state.meetings.find(x => x.id === id);
  if (!m) return;
  const busy = state.busy.includes(id) || state.recording?.id === id;
  openMenu(row, [
    { label: tr("Open"), action: () => call("openMeeting", { id }) },
    { label: tr("Email the notes…"), action: () => call("email", { id, subject: tr("Notes: %@", meetingTitle(m)), labels: shareLabels() }), disabled: !m.hasNotes },
    { label: tr(linux() ? "Show in the file manager" : "Show in Explorer"), action: () => call("showInExplorer", { id }) },
    "-",
    { label: tr("Delete…"), danger: true, disabled: busy, action: async () => {
      if (await ask(tr("Delete “%@”?", meetingTitle(m)), tr("The notes, transcript and audio go to the Trash."), tr("Move to Trash"), true)) call("delete", { id });
    } },
  ], e.clientX, e.clientY);
}

// ============================================================ a meeting
let meeting = null, view = "notes", speakers = null, editing = null, drawnAt = "", meetingSeen = "", whereOpen = new Set(), playingSeen = null;
let possibleOpen = false;  // the "Possible to-dos" fold

async function loadMeeting(id) {
  const first = meeting?.id !== id;
  meeting = await call("meeting", { id });
  document.title = meeting ? meetingTitle(meeting) : "Hesper";
  // A notepad opens on its text until it is organised, then on its notes
  if (first && meeting?.notepad) view = meeting.hasNotes || state?.busy?.includes(id) ? "notes" : "notepad";
  if (view === "notepad" && pad.id === id && $("#pad-text")) { drawPadStatus(); return; }  // being typed in: left as it is
  if (!editing) renderMeeting();
}

function renderMeeting() {
  const m = meeting;
  if (!m) { $("#app").innerHTML = `<div class="pane">${L("This meeting is no longer there.")}</div>`; return; }
  const n = m.notes;
  const busy = state?.busy?.includes(m.id);
  const sub = [fmtDate(m.date), m.duration ? fmtDuration(m.duration) : "", (n?.participants ?? []).join(", ")].filter(Boolean).join(" · ");
  // Drawn again as a job goes on: the reader stays where they were
  const where = `${m.id}/${view}/${!!editing}`, scrolled = where === drawnAt ? $(".scroll")?.scrollTop ?? 0 : 0;
  drawnAt = where;
  $("#app").innerHTML = `
  <div class="window">
    <div class="meeting-head">
      <div class="row"><div class="title2 grow ellipsis selectable">${esc(meetingTitle(m))}</div>
        ${editing ? "" : `<div class="segmented">
          ${m.notepad ? `<button class="${view === "notepad" ? "on" : ""}" data-view="notepad">${L("Notepad")}</button>` : ""}
          <button class="${view === "notes" ? "on" : ""}" data-view="notes" ${m.notepad && !n && !busy && !m.error ? "disabled" : ""}>${L("Notes")}</button>
          ${m.notepad && !m.transcript.length ? "" : `<button class="${view === "transcript" ? "on" : ""}" data-view="transcript" ${m.transcript.length ? "" : "disabled"}>${L("Transcript")}</button>`}
        </div>
        ${view === "notepad" ? "" : `<button class="btn small" id="edit" ${n && !busy ? "" : "disabled"}>${L("Edit")}</button>`}
        <button class="icon-btn" id="more">${icon("more")}</button>`}</div>
      <div class="caption">${esc(sub)}</div>
    </div>
    <div class="scroll grow"><div class="meeting-body selectable" id="body"></div></div>
  </div>`;
  document.querySelectorAll("[data-view]").forEach(b => b.onclick = () => {
    stopClip();
    if (view === "notepad" && b.dataset.view !== "notepad") leavePad();
    view = b.dataset.view; speakers = null; renderMeeting();
  });
  $("#edit") && ($("#edit").onclick = () => {
    editing = JSON.parse(JSON.stringify(n));
    editing.actions = (editing.actions ?? []).map((a, i) => ({ ...a, was: i }));  // so the ticks follow their to-dos
    renderMeeting();
  });
  $("#more") && ($("#more").onclick = e => { e.stopPropagation(); openMenu($("#more"), [
    { label: tr("Open notes"), action: () => call("openFile", { id: m.id, name: "notes.md" }), disabled: !n },
    { label: tr("Open transcript"), action: () => call("openFile", { id: m.id, name: "transcript.md" }), disabled: !m.hasTranscript },
    { label: tr(linux() ? "Show in the file manager" : "Show in Explorer"), action: () => call("showInExplorer", { id: m.id }) },
    "-",
    { label: tr("Name the speakers…"), action: () => { view = "speakers"; renderMeeting(); }, disabled: !n || busy || !m.hasTranscript },
    { label: tr("Email the notes…"), action: () => call("email", { id: m.id, subject: tr("Notes: %@", meetingTitle(m)), labels: shareLabels() }), disabled: !n },
    { label: tr("Write a follow-up e-mail…"), action: () => call("followup", { id: m.id }), disabled: !n || busy || state.job?.kind === "followup" },
    { label: tr("Export folder (Markdown)"), action: () => call("export", { id: m.id, title: tr("Export") }), disabled: !n },
    { label: tr("Copy the notes"), action: () => call("copyNotes", { id: m.id, labels: shareLabels() }), disabled: !n },
    "-",
    ...(m.notepad ? [
      { label: tr("Open in the notepad"), action: () => { view = "notepad"; renderMeeting(); } },
      { label: tr(n ? "Organise again" : "Organise my notes"), action: () => organizeNotepad(m.id), disabled: busy || !state.ready || !(m.typed ?? "").trim() },
    ] : [
    { label: tr("Regenerate notes"), action: () => call("regenerate", { id: m.id }), disabled: !m.hasTranscript || busy },
    { label: tr("Regenerate as…"), disabled: !m.hasTranscript || busy, action: () => setTimeout(() => openMenu($("#more"),
        TEMPLATES.map(([v, l]) => ({ label: ((m.template ?? "general") === v ? "✓ " : "") + tr(l), action: () => call("regenerate", { id: m.id, template: v }) }))), 0) },
    { label: tr("Regenerate in a copy with…"), disabled: !m.hasTranscript || busy, action: async () => {
        const list = await call("notesModels") ?? [];
        openMenu($("#more"), list.map(x => ({ label: (x.current ? "✓ " : "") + x.name, action: () => call("regenerateInCopy", { id: m.id, repo: x.repo }) })));
      } },
    { label: tr("Transcribe again"), action: () => call("process", { id: m.id }), disabled: !m.hasAudio || busy },
    ]),
    "-",
    { label: tr("Move to Trash…"), danger: true, disabled: busy, action: async () => {
      if (await ask(tr("Delete “%@”?", meetingTitle(m)), tr("The notes, transcript and audio go to the Trash."), tr("Move to Trash"), true)) {
        await call("delete", { id: m.id }); call("close");
      } } },
  ]); });
  const body = $("#body");
  if (editing) drawEditor(body);
  else if (view === "transcript") body.innerHTML = m.transcript.map(l =>
    `<div class="line"><span class="t caption mono">${fmtTime(l.start)}</span><span><span class="who">${esc(l.speaker)}</span>${esc(l.text)}</span></div>`).join("");
  else if (view === "speakers") drawSpeakers(body);
  else if (view === "notepad") drawPad(body, m);
  else body.innerHTML = notesHtml(m, busy);
  if (scrolled) $(".scroll").scrollTop = scrolled;
  if (editing || view === "notepad") return;
  body.onclick = async e => {
    const act = e.target.closest("[data-act]")?.dataset.act;
    if (act === "process") call("process", { id: m.id });
    if (act === "organize") organizeNotepad(m.id);
    if (act === "pad") { view = "notepad"; renderMeeting(); }
    if (act === "speakers") { view = "speakers"; renderMeeting(); }
    if (act === "namesRight") call("confirmNames", { id: m.id });
    if (act === "writeNow") call("writeLaterNow");
    const where = e.target.closest("[data-where]")?.dataset.where;
    if (where != null) {
      e.preventDefault();
      const key = /^\d+$/.test(where) ? +where : where;  // "p2": a possible to-do's
      whereOpen.has(key) ? whereOpen.delete(key) : whereOpen.add(key);
      renderMeeting();
    }
    if (act === "possible") { possibleOpen = !possibleOpen; renderMeeting(); }
    const accept = e.target.closest("[data-accept]")?.dataset.accept, dismiss = e.target.closest("[data-dismiss]")?.dataset.dismiss;
    if (accept != null || dismiss != null) call("possibleTodo", { id: m.id, index: +(accept ?? dismiss), accept: accept != null });
    const listen = e.target.closest("[data-listen]");
    if (listen) { e.preventDefault(); call("playMoment", { id: m.id, key: listen.dataset.listen, from: +listen.dataset.from, length: +listen.dataset.length }); }
  };
  body.onchange = async e => {
    const box = e.target.closest("[data-todo]");
    if (!box) return;
    await call("setDone", { id: m.id, index: +box.dataset.todo, done: box.checked });
    box.closest(".todo").classList.toggle("done", box.checked);
  };
  body.oncontextmenu = e => {
    const todo = e.target.closest(".todo");
    if (!todo || busy) return;
    e.preventDefault();
    const i = +todo.querySelector("[data-todo]").dataset.todo;
    openMenu(todo, [{ label: tr("Delete this to-do"), danger: true, action: () => call("deleteTodo", { id: m.id, index: i }) }], e.clientX, e.clientY);
  };
}

function notesHtml(m, busy) {
  const n = m.notes;
  const out = [];
  if (busy) out.push(`<div class="card"><div class="row"><div class="spinner"></div><span>${esc(state.job?.id === m.id && state.job.step ? tr(state.job.step) : tr("Waiting for the meeting being processed…"))}</span></div>
    ${state.job?.id === m.id ? progressBar(state.job.progress) : ""}</div>`);
  else if (m.error) out.push(`<div class="card"><div class="row" style="color:var(--warn)">${icon("warn")}<b>${L("Processing failed")}</b></div>
    <div class="caption">${esc(m.error)}</div>${m.hasAudio ? `<button class="btn" data-act="process">${L("Try again")}</button>`
      : m.notepad ? `<button class="btn" data-act="organize">${L("Try again")}</button>` : ""}</div>`);
  else if (m.later && !busy) out.push(`<div class="card"><div class="row"><span class="grow">${esc(n ? pc(tr("Better notes are written when you're not using the Mac.")) : pc(tr("The notes are written when you're not using the Mac.")))}</span>
    <button class="btn small" data-act="writeNow">${L("Write now")}</button></div></div>`);
  else if (!n && m.notepad) out.push(`<div class="card"><div>${L("Typed in the notepad, not organised yet")}</div>
    <div class="row"><button class="btn primary" data-act="organize" ${state.ready && (m.typed ?? "").trim() ? "" : "disabled"}>${L("Organise my notes")}</button>
      <button class="btn" data-act="pad">${L("Go on typing")}</button></div></div>`);
  else if (!n) out.push(`<div class="card"><div>${L("This recording hasn't been processed yet.")}</div>
    ${m.hasAudio ? `<button class="btn primary" data-act="process">${L("Create notes now")}</button>` : ""}</div>`);
  if (!n) return out.join("") + (m.notepad && (m.typed ?? "").trim() ? typedHtml(m.typed, true) : "");
  if (m.roomOnly) out.push(`<div class="card"><div class="row">${icon("speaker")}<b>${L("The meeting audio wasn't recorded")}</b></div>
    <div class="caption">${esc(tr("Only your microphone was captured, so other people's voices were picked up through your speakers — speaker names may be less reliable."))}</div></div>`);
  if (m.guessed?.length) out.push(`<div class="card"><div class="caption">${L("Worked out from who was addressed by name. Check that the right voice got the right name.")}</div>
    <div class="row"><button class="btn small" data-act="namesRight">${L("They're right")}</button><button class="btn small" data-act="speakers">${L("Check the voices…")}</button></div></div>`);
  else if ((n.participants ?? []).some(p => /^Speaker \d+$/.test(p))) out.push(`<div class="card"><div>${L("Who is who? Name the speakers and the notes are rewritten with their names.")}</div>
    <button class="btn" data-act="speakers">${L("Name the speakers…")}</button></div>`);
  const bullets = (title, items) => items?.length ? `<section><div class="section-title">${esc(tr(title))}</div><ul class="bullets">${items.map(i => `<li><span>${esc(i)}</span></li>`).join("")}</ul></section>` : "";
  out.push(bullets("Summary", n.summary));
  out.push(bullets("Decisions", n.decisions));
  if (n.actions?.length) out.push(`<section><div class="section-title">${L("To-do")}</div>${n.actions.map((a, i) => {
    const done = m.done.includes(i);
    return `<label class="todo ${done ? "done" : ""}"><input type="checkbox" data-todo="${i}" ${done ? "checked" : ""}>
      <span class="grow"><div class="task">${esc(a.task)}${a.typed ? ` <span class="secondary" title="${L("From your notes typed during the meeting")}">${icon("pencil", "icon small")}</span>` : ""}</div>
        <div class="row" style="gap:6px"><span class="caption">${esc(a.owner)}</span>${dueBadge(a, done)}
          ${a.at && m.transcript.length ? `<button class="plain where" data-where="${i}" title="${L("Where was this said?")}">${icon("quote", "icon small")}</button>` : ""}</div>
        ${a.at && whereOpen.has(i) ? whereSaid(m, a.at) : ""}</span></label>`;
  }).join("")}</section>`);
  // The to-dos the check doubted, folded away: "+" adds a right one to the list, "×" drops a wrong one
  if (n.possible?.length) out.push(`<section class="possible"><button class="plain possible-fold ${possibleOpen ? "open" : ""}" data-act="possible"
      title="${L("To-dos Hesper isn't sure about. Add the right ones to the list.")}">${icon("chevron", "icon small")}${esc(tr("Possible to-dos (%@)", n.possible.length))}</button>
    ${possibleOpen ? n.possible.map((a, i) => `<div class="todo possible-todo">
      <button class="plain accept" data-accept="${i}" title="${L("Add to the to-dos")}">${icon("plus")}</button>
      <span class="grow"><div class="task">${esc(a.task)}</div>
        <div class="row" style="gap:6px"><span class="caption">${esc(a.owner)}</span>${a.due ? `<span class="caption">${esc(a.due)}</span>` : ""}
          ${a.at && m.transcript.length ? `<button class="plain where" data-where="p${i}" title="${L("Where was this said?")}">${icon("quote", "icon small")}</button>` : ""}</div>
        ${a.at && whereOpen.has("p" + i) ? whereSaid(m, a.at) : ""}</span>
      <button class="plain dismiss" data-dismiss="${i}" title="${L("Not a to-do")}">${icon("close", "icon small")}</button></div>`).join("") : ""}</section>`);
  for (const s of n.sections ?? []) out.push(bullets(s.title, s.items));
  out.push(bullets("Open questions", n.questions));
  out.push(highlightsHtml(m));
  const mine = m.notepad ? m.typed ?? n.my_notes : n.my_notes;
  if (mine?.trim()) out.push(typedHtml(mine, m.notepad));
  out.push(talkTimeHtml(m));
  return out.join("");
}

/// The notes typed: during the recording ("My notes"), or in the notepad ("What you typed", kept as typed).
function typedHtml(text, notepad) {
  return `<section><div class="section-title">${notepad ? L("What you typed") : L("My notes")}</div><div class="my-notes">${esc(text)}</div></section>`;
}

// ---- the notepad: notes typed without recording, put in order by "Organise my notes" (Notepad.swift on the Mac).
// Saved as they are typed (meeting.json "my_notes"); the window is the meeting's, on its "Notepad" view.
const pad = { id: null, title: "", text: "", timer: null, saving: false, changed: false };
function drawPad(body, m) {
  if (pad.id !== m.id) Object.assign(pad, { id: m.id, title: m.padTitle ?? "", text: m.typed ?? "", changed: false });
  const hint = ["Type as you go — short lines, abbreviations and arrows are fine.", "Start a line with [ ] for one of your to-dos.",
                "Nothing is recorded: Hesper only puts what you type in order."].map(k => tr(k)).join("\n");
  body.innerHTML = `<div class="pad">
    <input class="field pad-title" id="pad-title" placeholder="${L("Title (optional)")}" value="${esc(pad.title)}" spellcheck="false">
    ${m.calendar?.title ? `<div class="caption ellipsis">${esc(m.calendar.title)}</div>` : ""}
    <textarea class="field pad-text" id="pad-text" placeholder="${esc(hint)}">${esc(pad.text)}</textarea>
    <div class="row"><span class="caption grow" id="pad-status"></span>
      <button class="btn primary" id="pad-organize">${L(m.hasNotes ? "Organise again" : "Organise my notes")}</button></div>
    <div class="caption2">${esc(tr("Topics gathered, decisions, open questions and to-dos (⌘↩). What you typed is kept as typed.").replace("⌘↩", "Ctrl+Enter"))}</div>
  </div>`;
  const title = $("#pad-title"), text = $("#pad-text");
  title.oninput = text.oninput = () => {
    pad.title = title.value; pad.text = text.value; pad.saving = pad.changed = true;
    clearTimeout(pad.timer);
    pad.timer = setTimeout(() => savePad(false), 500);
    drawPadStatus();
  };
  title.onkeydown = text.onkeydown = e => { if (e.key === "Enter" && e.ctrlKey) { e.preventDefault(); organizeNotepad(pad.id); } };
  $("#pad-organize").onclick = () => organizeNotepad(pad.id);
  drawPadStatus();
  (pad.text ? text : pad.title ? text : title).focus();
}
function drawPadStatus() {
  const s = $("#pad-status"), b = $("#pad-organize");
  if (s) s.textContent = pad.saving ? tr("Saving…") : pad.text.trim() ? tr("Saved") : "";
  if (b) b.disabled = !pad.text.trim() || !state?.ready || !!state?.busy?.includes(pad.id);
}
/// Final: leaving the notepad for the notes, which then get the same text and name.
async function savePad(final) {
  if (!pad.id) return;
  clearTimeout(pad.timer); pad.timer = null;
  const id = pad.id;
  await call("saveNotepad", { id, title: pad.title, text: pad.text, final });
  if (final) pad.changed = false;
  if (pad.id === id && !pad.timer) { pad.saving = false; drawPadStatus(); }
}
function leavePad() { if (pad.timer || pad.changed) savePad(true); }
async function organizeNotepad(id) {
  if (pad.id === id) {
    if (!pad.text.trim()) return;
    await savePad(false);
    pad.changed = false;  // the organised notes are made from this text
  }
  if (!state?.ready || state.busy?.includes(id)) return;
  await call("organize", { id });
  view = "notes";
  loadMeeting(id);
}
// The last words typed, when the window closes or loses the focus
addEventListener("pagehide", () => { if (pad.id && (pad.timer || pad.changed)) savePad(true); });
addEventListener("blur", () => { if (pad.timer) savePad(false); });

/// "00:12:30" / "12:30" → seconds.
function secondsOf(stamp) {
  const p = String(stamp ?? "").split(":").map(Number);
  return p.length < 2 || p.some(isNaN) ? null : p.reduce((x, y) => x * 60 + y, 0);
}
/// ▶ Listen / ■ Stop: both tracks from a little before the moment (the app plays them).
const listenButton = (key, from, length) => `<button class="plain listen" data-listen="${esc(key)}" data-from="${from}" data-length="${length}">${
  icon(state.playing === key ? "stop" : "play", "icon small")}${L(state.playing === key ? "Stop" : "Listen")}</button>`;

/// Under a to-do: the line it was noted from and the 2 before it, and ▶ to hear that moment (WhereSaid on the Mac).
function whereSaid(m, at) {
  const sec = secondsOf(at);
  if (sec == null) return "";
  let i = -1;
  m.transcript.forEach((l, k) => { if (l.start <= sec + 0.5) i = k; });
  const lines = i < 0 ? m.transcript.slice(0, 1) : m.transcript.slice(Math.max(0, i - 2), i + 1);
  return `<div class="moment">${lines.map((l, k) => `<div class="${k === lines.length - 1 ? "" : "secondary"}"><b>${esc(l.speaker)}:</b> ${esc(l.text)}</div>`).join("")}
    <div class="row caption2"><span class="mono">${esc(at)}</span>${m.hasAudio ? listenButton(`${m.id}@${at}`, lines[0]?.start ?? sec, 25) : ""}</div></div>`;
}

/// The moments marked while recording, with what was said in the minute before each.
function highlightsHtml(m) {
  const hs = m.notes?.highlights ?? [];
  if (!hs.length) return "";
  return `<section><div class="section-title">${L("Marked moments")}</div>${hs.map(h => {
    const sec = h.seconds ?? secondsOf(h.at), first = secondsOf(h.lines?.[0]?.at);
    const from = first ?? Math.max(0, (sec ?? 0) - 30);
    return `<div class="moment"><div class="row"><span style="color:var(--accent)">${icon("star", "icon small")}</span><b class="mono grow">${esc(h.at)}</b>
        ${m.hasAudio && sec != null ? listenButton(`${m.id}★${h.at}`, from, Math.max(15, sec - from + 8)) : ""}</div>
      ${h.lines?.length ? h.lines.map(l => `<div><b>${esc(l.speaker)}:</b> ${esc(l.text)}</div>`).join("") : `<div class="caption">${L("Nothing was said just before.")}</div>`}</div>`;
  }).join("")}</section>`;
}

/// Who spoke how long: a bar each, % of the speech (2 people or more).
function talkTimeHtml(m) {
  const t = {};
  for (const l of m.transcript) if (l.end > l.start) t[l.speaker] = (t[l.speaker] ?? 0) + l.end - l.start;
  const list = Object.entries(t).sort((a, b) => b[1] - a[1]);
  const total = list.reduce((x, [, v]) => x + v, 0);
  if (list.length < 2 || !total) return "";
  return `<section><div class="section-title">${L("Talk time")}</div>${list.map(([who, sec]) =>
    `<div class="talk"><span class="ellipsis">${esc(who)}</span><div class="bar"><div style="width:${Math.max(1, sec / list[0][1] * 100)}%"></div></div>
      <span class="caption mono">${Math.round(sec / total * 100)} %</span></div>`).join("")}</section>`;
}

/// Editing the notes (as the Mac's: name, summary, decisions, to-dos); notes.md is then rebuilt.
function drawEditor(body) {
  const e = editing;
  const lines = arr => esc((arr ?? []).join("\n"));
  body.innerHTML = `
    <div><div class="section-title">${L("Meeting name")}</div><input class="field" id="ed-title" value="${esc(e.title ?? "")}"></div>
    <div><div class="section-title">${L("Summary")}</div><textarea class="field" id="ed-summary" rows="6">${lines(e.summary)}</textarea></div>
    <div><div class="section-title">${L("Decisions")}</div><textarea class="field" id="ed-decisions" rows="4">${lines(e.decisions)}</textarea></div>
    <div><div class="section-title">${L("My notes")}</div><textarea class="field" id="ed-mine" rows="4">${esc(e.my_notes ?? "")}</textarea>
      <div class="caption">${L("Your own notes on this meeting. “Regenerate notes” (⋯) uses them for the summary.")}</div></div>
    <div><div class="section-title">${L("To-dos")}</div>
      ${(e.actions ?? []).map((a, i) => `<div class="row edit-todo" data-i="${i}">
        <input class="field" style="width:130px" data-f="owner" placeholder="${L("Owner")}" value="${esc(a.owner)}">
        <input class="field grow" data-f="task" placeholder="${L("Task")}" value="${esc(a.task)}">
        <input class="field" style="width:150px" data-f="due" placeholder="${L("Due (e.g. Friday, 30 Oct)")}" value="${esc(a.due ?? "")}">
        <button class="icon-btn" data-remove="${i}" title="${L("Delete this to-do")}">−</button></div>`).join("")}
      <button class="plain" id="ed-add">+ ${L("Add a to-do")}</button>
      <div class="caption">${L("Due dates are understood in plain words (“Friday”, “next week”, “30 Oct”).")}</div></div>
    <div class="row"><span class="grow"></span><button class="btn" id="ed-cancel">${L("Cancel")}</button><button class="btn primary" id="ed-save">${L("Save")}</button></div>`;
  const collect = () => {
    e.title = $("#ed-title").value.trim();
    e.summary = $("#ed-summary").value.split("\n").map(s => s.trim()).filter(Boolean);
    e.decisions = $("#ed-decisions").value.split("\n").map(s => s.trim()).filter(Boolean);
    e.my_notes = $("#ed-mine").value.trim();
    body.querySelectorAll(".edit-todo").forEach(r => {
      const a = e.actions[+r.dataset.i];
      const due = r.querySelector('[data-f="due"]').value.trim();
      if (due !== (a.due ?? "")) delete a.due_date;  // worked out again from the words
      a.owner = r.querySelector('[data-f="owner"]').value.trim();
      a.task = r.querySelector('[data-f="task"]').value.trim();
      a.due = due;
    });
  };
  $("#ed-add").onclick = () => { collect(); e.actions = [...(e.actions ?? []), { owner: state.settings.MyName, task: "", due: "" }]; drawEditor(body); };
  body.querySelectorAll("[data-remove]").forEach(b => b.onclick = () => { collect(); e.actions.splice(+b.dataset.remove, 1); drawEditor(body); });
  $("#ed-cancel").onclick = () => { editing = null; renderMeeting(); };
  $("#ed-save").onclick = async () => {
    collect();
    e.actions = (e.actions ?? []).filter(a => a.task);
    // The ticks follow their to-dos (removed or added ones shift the others)
    const done = e.actions.map((a, k) => a.was != null && meeting.done.includes(a.was) ? k : -1).filter(k => k >= 0);
    const actions = e.actions.map(({ was, ...a }) => a);
    await call("saveNotes", { id: meeting.id, notes: { title: e.title, summary: e.summary, decisions: e.decisions, actions, my_notes: e.my_notes }, done });
    editing = null;
    loadMeeting(meeting.id);
  };
}

// Naming the speakers: listen to each one's voice samples (▶), as on the Mac. One sample plays at a time.
let player = null;
function stopClip() {
  if (player) { player.audio.pause(); player.button?.classList.remove("playing"); player = null; }
}
function playClip(button) {
  const same = player?.button === button;
  stopClip();
  if (same) return;
  const audio = new Audio(button.dataset.clip);
  player = { audio, button };
  button.classList.add("playing");
  audio.onended = audio.onerror = () => { if (player?.audio === audio) stopClip(); };
  audio.play().catch(stopClip);
}
const clipUrl = (id, file) => `clip/${encodeURIComponent(id)}/${encodeURIComponent(file.split("/").pop())}`;

/// One speaker's samples: ▶ buttons when there are voice clips, else the first things they said.
function speakerSamples(m, s) {
  const clips = speakers.clips?.[s] ?? [];
  if (clips.length) return clips.map(c => `<button class="clip" data-clip="${esc(clipUrl(m.id, c.file))}" title="${L("Listen")}">
      <span class="play"></span><span class="caption">“${esc(c.text)}”</span></button>`).join("");
  const lines = speakers.samples?.[s] ?? [];
  return lines.map(t => `<div class="caption">“${esc(t)}”</div>`).join("") || `<div class="caption">${L("Only said a few words.")}</div>`;
}

async function drawSpeakers(body) {
  const m = meeting;
  speakers ??= await call("samples", { id: m.id }) ?? { samples: {}, clips: null };
  const names = m.notes?.participants?.length ? m.notes.participants : Object.keys(speakers.samples ?? {});
  const guessed = new Set(m.guessed ?? []);
  // Meetings processed before voice samples existed: make them now (a few seconds)
  const make = !speakers.clips && m.hasAudio && m.hasTranscript && state.ready && !speakers.making;
  body.innerHTML = `<div class="caption">${speakers.clips || make || speakers.making
      ? L("Listen to each speaker (▶︎), then type their name. Hesper remembers their voice for next time, and the notes are rewritten with the names. Same person split in two? Give both the same name.")
      : L("Type each speaker's name. Hesper remembers their voice for next time, and the notes are rewritten with the names. Same person split in two? Give both the same name.")}</div>
    <div class="row caption" id="preparing" ${make || speakers.making ? "" : "hidden"}><div class="spinner"></div>${L("Preparing voice samples…")}</div>
    ${names.map(s => `<div class="card"><div class="row"><b class="grow">${esc(s)}</b>
        <input class="field" style="width:220px" data-spk="${esc(s)}" placeholder="${L("Name")}" value="${/^Speaker \d+$/.test(s) ? "" : esc(s)}">
        ${state.settings.MyName && s !== state.settings.MyName ? `<button class="btn small" data-me="${esc(s)}" title="${L("This speaker is you")}">${L("Me")}</button>` : ""}</div>
        <div class="samples" data-samples="${esc(s)}">${speakerSamples(m, s)}</div></div>`).join("")}
    <button class="btn small" id="transcript" style="align-self:flex-start" ${m.hasTranscript ? "" : "disabled"}>${L("Open the full transcript")}</button>
    <div class="row"><button class="btn" id="cancel">${L("Cancel")}</button><span class="grow"></span>
      <button class="btn primary" id="save">${L("Save & regenerate notes")}</button></div>`;
  body.addEventListener("click", e => { const b = e.target.closest("[data-clip]"); if (b) playClip(b); });
  body.querySelectorAll("[data-me]").forEach(b => b.onclick = () => {
    body.querySelector(`[data-spk="${CSS.escape(b.dataset.me)}"]`).value = state.settings.MyName || "Me";
  });
  $("#transcript").onclick = () => call("openFile", { id: m.id, name: "transcript.md" });
  $("#cancel").onclick = () => { stopClip(); view = "notes"; renderMeeting(); };
  $("#save").onclick = async () => {
    stopClip();
    const mapping = {};
    // A name kept as it is: changed, or a guessed one now confirmed
    body.querySelectorAll("[data-spk]").forEach(i => { const v = i.value.trim(); if (v && (v !== i.dataset.spk || guessed.has(i.dataset.spk))) mapping[i.dataset.spk] = v; });
    if (Object.keys(mapping).length) await call("rename", { id: m.id, mapping });
    view = "notes"; speakers = null; renderMeeting();
  };
  if (make) {
    speakers.making = true;
    const clips = await call("makeClips", { id: m.id });
    speakers.making = false;
    if (meeting?.id !== m.id || view !== "speakers") return;
    speakers.clips = clips;
    $("#preparing")?.setAttribute("hidden", "");
    // Only the samples change: what's being typed stays
    body.querySelectorAll("[data-samples]").forEach(el => el.innerHTML = speakerSamples(m, el.dataset.samples));
  }
}

// ============================================================ Settings
// The panes of mac/App/SettingsWindow.swift and SettingsSections.swift, with the Mac's texts
// (so its translations apply); "Mac" is said "PC" here (pc()).
const PANES = [
  ["general", "person", "General"], ["recording", "mic", "Recording"], ["notes", "doc", "Notes"],
  ["models", "cpu", "AI models"], ["notifications", "bell", "Notifications"], ["privacy", "lock", "Privacy and storage"],
  ["voices", "voices", "Voices"], ["about", "info", "About"],
];
const SPOKEN = { en: "English", fr: "French", es: "Spanish", de: "German", it: "Italian", pt: "Portuguese", nl: "Dutch", pl: "Polish",
                 sv: "Swedish", da: "Danish", fi: "Finnish", ja: "Japanese", zh: "Chinese", ko: "Korean", ru: "Russian", ar: "Arabic" };
// A language's name in the app's language ("Français", "anglais"…)
function languageName(code, capital = true) {
  try { const n = new Intl.DisplayNames([locale()], { type: "language" }).of(code); return n && capital ? n[0].toLocaleUpperCase(locale()) + n.slice(1) : n ?? code; }
  catch { return SPOKEN[code] ?? code; }
}
const pc = s => s.replace(/\bMac\b/g, "PC");  // the Mac's texts, said for a PC
const TEMPLATES = [["general", "General"], ["one_on_one", "1:1"], ["standup", "Stand-up"], ["client", "Client call"], ["interview", "Interview"], ["workshop", "Workshop / brainstorm"]];
const STYLES = { brief: ["Brief", "As short as possible — a few bullet points to skim in 15 seconds."],
                 standard: ["Standard", "The main topics and outcomes, one line each."],
                 detailed: ["Detailed", "Long notes with context, who said what, numbers — for people who missed the meeting."] };
const FILTERS = { off: ["Off", "Every to-do the AI finds is listed."],
                  standard: ["Standard", "Each to-do is checked once more: the doubtful ones are set apart under “Possible to-dos”, where one click adds a right one (a few seconds per to-do)."],
                  strict: ["Strict", "Only the to-dos the check is sure of: the doubtful ones are left out."] };
const RETENTION = [[0, "Right after the notes are made"], [1, "After 1 day"], [3, "After 3 days"], [7, "After 7 days"], [14, "After 14 days"], [30, "After 30 days"], [-1, "Never"]];
const REPO = "https://github.com/Gbally/Hesper";
let pane = "general", devices = null, voices = null, models = null, engineBytes = null, hotkeyRecording = false, customSpeech = false, customLink = { false: "", true: "" };

function renderSettings() {
  document.title = tr("Hesper Settings");
  $("#app").innerHTML = `<div class="settings">
    <nav class="sidebar">${PANES.map(([id, ic, label]) =>
      `<button class="side-item ${pane === id ? "on" : ""}" data-pane="${id}">${icon(ic)}${esc(tr(label))}</button>`).join("")}</nav>
    <div class="scroll grow"><div class="pane" id="pane"></div></div></div>`;
  document.querySelectorAll("[data-pane]").forEach(b => b.onclick = () => { pane = b.dataset.pane; history.replaceState(null, "", "#settings/" + pane); renderSettings(); });
  drawPane();
}

// Rows: a label (and a caption under it) on the left, a control on the right; or a full-width line
const item = (label, control, note = "") =>
  `<div class="item"><div class="label">${label}${note ? `<div class="caption2">${note}</div>` : ""}</div><div class="control">${control}</div></div>`;
const line = html => `<div class="item"><div class="label">${html}</div></div>`;
const caption = text => `<div class="item caption">${esc(text)}</div>`;
const select = (key, options, value) =>
  `<select class="field" data-key="${key}">${options.map(([v, l]) => `<option value="${esc(v)}" ${String(v) === String(value) ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>`;
const segmented = (key, options, value) =>
  `<div class="segmented">${options.map(([v, l]) => `<button class="${v === value ? "on" : ""}" data-seg="${key}" data-value="${esc(v)}">${esc(l)}</button>`).join("")}</div>`;
const text = (key, value, placeholder = "") => `<input class="field" data-key="${key}" value="${esc(value)}" placeholder="${esc(placeholder)}" spellcheck="false">`;
const toggle = (key, on, disabled = false) => `<label class="toggle"><input type="checkbox" data-key="${key}" ${on ? "checked" : ""} ${disabled ? "disabled" : ""}><span></span></label>`;
const group = (title, items, footer = "") => `<div>${title ? `<div class="group-title">${esc(title)}</div>` : ""}<div class="group">${items.join("")}</div>${footer ? `<div class="caption" style="margin:6px 2px 0">${esc(footer)}</div>` : ""}</div>`;
const tag = (t, color) => `<span class="tag" style="--c:${color}">${esc(tr(t))}</span>`;
const L = k => esc(tr(k));
const P = k => esc(pc(tr(k)));

async function save(changes) {
  Object.assign(state.settings, changes);
  await call("saveSettings", { settings: state.settings });
}

async function drawPane() {
  const s = state.settings, el = $("#pane");
  const busy = !!(state.recording || state.job);
  if (pane === "general") el.innerHTML =
    group(tr("Language"), [item(L("App language"), select("AppLanguage", [["", tr(linux() ? "Same as the system" : "Same as Windows")], ...Object.entries(LANGS)], s.AppLanguage))],
          tr("Other languages show in English. Meeting notes follow the meeting's language (Settings → Notes).")) +
    group(tr("You"), [item(L("Your name"), text("MyName", s.MyName))], tr("Used for your voice in transcripts and to find the to-dos that are yours.")) +
    group(tr("Shortcut and startup"), [
      ...(linux() && !desktop().hotkeys
        ? [caption(tr("On Wayland, apps can't have a keyboard shortcut of their own. Add one in your system's keyboard settings with the command xdg-open hesper://toggle (start / stop) or xdg-open hesper://mark (mark a moment)."))]
        : [item(L("Start / stop recording"), hotkeyField("Hotkey", s.Hotkey)),
           item(L("Mark an important moment"), hotkeyField("MarkHotkey", s.MarkHotkey), L("Works only while recording: the notes then cover what was said in the minute before."))]),
      item(P("Open Hesper at login"), toggle("@login", state.launchAtLogin)),
    ]) +
    group(tr("Email"), [
      item(L("Write emails with"), select("EmailApp", [["default", tr("Default mail app")], ...(state.outlook ? [["outlook", "Microsoft Outlook"]] : []),
                                                     ["gmail", "Gmail"], ["outlookWeb", tr("Outlook on the web")]], s.EmailApp)),
      ...(s.EmailApp === "gmail" ? [item(L("Gmail address (optional, if you use several)"), text("GmailAccount", s.GmailAccount))] : []),
      ...(s.EmailApp === "gmail" || s.EmailApp === "outlookWeb" ? [caption(tr("The draft opens in your browser, so the notes are sent to that website to create it."))] : []),
    ]) +
    group(tr("Shortcuts and automation"), [
      item(L("Allow hesper:// links to control recording"), toggle("AllowLinks", s.AllowLinks)),
      caption(linux() ? tr("Use them from a keyboard shortcut of your desktop, a Stream Deck or a terminal (xdg-open hesper://record). A recording started by a link is always announced.")
                      : tr("Use them from a desktop shortcut, a Stream Deck, AutoHotkey or a terminal (start hesper://record). A recording started by a link is always announced.")),
      `<div class="item mono caption selectable links ${s.AllowLinks ? "" : "off"}">${["record", "stop", "pause", "resume", "mark", "note?text=…", "todos", "week"].map(a => `hesper://${a}`).join("<br>")}</div>`,
    ]);
  else if (pane === "recording") {
    devices ??= await call("devices") ?? { mics: [], speakers: [] };
    const langs = s.Languages.split(",").filter(Boolean);
    el.innerHTML =
      group(tr("Audio"), [
        ...(linux() ? [] : [item(L("Record"), select("AppOnly", [["", pc(tr("All Mac audio"))], ["teams", tr("Microsoft Teams only")]], s.AppOnly),
             state.appLoopback ? "" : esc(tr("Recording one app only needs Windows 11.")))]),
        item(L("Microphone"), select("Microphone", [["", tr(linux() ? "System default" : "Windows default")], ...devices.mics.map(d => [d, d])], s.Microphone)),
        item(L("PC sound from"), select("Speakers", [["", tr(linux() ? "System default" : "Windows default")], ...devices.speakers.map(d => [d, d])], s.Speakers),
             L("Hesper records your microphone and what your PC plays (the other people in a call).")),
        item(L("Record calls automatically"), toggle("AutoRecord", s.AutoRecord, linux() && !desktop().calls),
             linux() && !desktop().calls ? L("Needs pactl (the pulseaudio-utils package) to notice calls.")
                                         : L("Starts when Teams, Zoom or a browser call uses the microphone, and stops when the call ends.")),
      ]) +
      group(tr("Calendar"), [
        item(L("Use my calendar for meeting names & attendees"), toggle("UseCalendar", s.UseCalendar && state.calendar?.available, !state.calendar?.available),
             L("Names meetings and their attendees, and reminds you of open to-dos before the next one.")),
        ...(linux() ? (s.CalendarLink ? [] : [caption(tr("Paste your calendar's link below: Hesper then names meetings and their attendees."))])
          : [caption(state.calendar?.outlook ? tr("Read from Outlook on this PC (the classic app: the new Outlook can't be read by other apps).")
              : state.calendar?.installed ? tr("Outlook is installed but has no account set up on this PC.")
              : tr("Needs the classic Outlook app on this PC (the new Outlook can't be read by other apps)."))]),
        ...(state.calendar?.error ? [`<div class="item error-text">${esc(state.calendar.error)}</div>`] : []),
        `<div class="item"><input class="field grow" id="calendar-link" placeholder="https://calendar.google.com/…/basic.ics" value="${esc(s.CalendarLink)}" spellcheck="false">
          <button class="btn small" data-do="calendarLink">${L("Use")}</button>${s.CalendarLink ? `<button class="btn small" data-do="calendarLinkRemove">${L("Remove")}</button>` : ""}</div>`,
        ...(state.calendarLink?.count != null ? [`<div class="item caption" style="color:var(--ok)">${esc(state.calendarLink.count === 1 ? tr("Read: 1 event from yesterday to the day after tomorrow.")
                                                  : tr("Read: %@ events from yesterday to the day after tomorrow.", state.calendarLink.count))}</div>`]
            : state.calendarLink?.error ? [`<div class="item caption" style="color:var(--warn)">${esc(tr("Couldn't read it: %@", state.calendarLink.error))}</div>`] : []),
        caption(linux() ? tr("Your calendar's link: Google Calendar (Settings → your calendar → “Secret address in iCal format”), Outlook (Settings → Calendar → Shared calendars → Publish), Nextcloud, iCloud… Only this link is read, every 15 minutes.")
                        : tr("For a calendar Hesper can't read from Outlook: Google Calendar (Settings → your calendar → “Secret address in iCal format”), the new Outlook (Settings → Calendar → Shared calendars → Publish), iCloud… Only this link is read, every 15 minutes.")),
      ]) +
      group(tr("Languages"), [
        `<div class="item"><div class="label">${L("Languages spoken in your meetings")}</div></div>`,
        `<div class="langs">${Object.keys(SPOKEN).map(c => `<label class="check"><input type="checkbox" data-lang="${c}" ${langs.includes(c) ? "checked" : ""}>${esc(languageName(c))}</label>`).join("")}</div>`,
        caption(langs.length === 0 ? tr("None ticked: the language is detected automatically (one per meeting).")
              : langs.length === 1 ? tr("Everything is transcribed as %@.", languageName(langs[0], lang === "en")) : tr("The meeting may switch between these languages.")),
        item(L("Names and jargon"), text("Vocabulary", s.Vocabulary, "Acme, Kubernetes, Zora")),
      ], tr("Comma-separated. Helps spell product names, acronyms and colleagues' names."));
  }
  else if (pane === "notes") {
    if (s.NotesTiming !== "now") models ??= await call("catalog", { lang });
    const installedNotes = models ? Object.keys(models.installed).filter(r => r.includes(":")) : [];
    el.innerHTML =
      group(tr("Notes"), [
        item(L("Usual meeting type"), select("Template", TEMPLATES.map(([v, l]) => [v, tr(l)]), s.Template)),
        item(L("Detail"), segmented("SummaryStyle", Object.entries(STYLES).map(([v, [l]]) => [v, tr(l)]), s.SummaryStyle), L(STYLES[s.SummaryStyle]?.[1] ?? "")),
        item(L("Check the to-dos"), segmented("TodoFilter", Object.entries(FILTERS).map(([v, [l]]) => [v, tr(l)]), s.TodoFilter), L(FILTERS[s.TodoFilter]?.[1] ?? "")),
        item(L("Language"), select("NotesLanguage", [["auto", tr("Same as the meeting")], ...Object.entries(SPOKEN).map(([c, l]) => [l, languageName(c)])], s.NotesLanguage)),
      ], tr("Applies to new meetings. To redo one: open it → ⋯ → Regenerate notes.")) +
      group(tr("When to write the notes"), [
        `<div class="item radios">${[["now", "Right after the meeting"], ["later", "When I'm not using the Mac"], ["both", "Quick notes right away, better ones when I'm not using the Mac"]]
          .map(([v, l]) => `<label class="check"><input type="radio" name="timing" data-key="NotesTiming" value="${v}" ${s.NotesTiming === v ? "checked" : ""}>${P(l)}</label>`).join("")}</div>`,
        ...(s.NotesTiming === "now" ? [] : [
          item(esc(tr(s.NotesTiming === "both" ? "Model for the better notes" : "Model")),
               select("LaterModel", [["", models?.catalog.notes.find(m => m.repo === state.notesModel)?.name ?? state.notesModel],
                                     ...installedNotes.filter(r => r !== state.notesModel).map(r => [r, models.catalog.notes.find(m => m.repo === r)?.name ?? r])], s.LaterModel),
               P("It runs while you're away, so a bigger model is fine: speed doesn't matter then. More models: AI models.")),
          item(L("At set times"), toggle("LaterInWindows", s.LaterInWindows)),
          ...(s.LaterInWindows ? s.LaterWindows.map((w, i) => item(
            `${L("From")} <input type="time" class="field time" data-window="${i}" data-end="0" value="${hhmm(w[0])}"> ${L("to")} <input type="time" class="field time" data-window="${i}" data-end="1" value="${hhmm(w[1])}">`,
            `<button class="icon-btn" data-remove-window="${i}" title="${L("Remove this time")}">−</button>`)).concat(
            [line(`<button class="plain" id="add-window">${L("Add a time")}</button>`)]) : []),
          item(P("When the Mac hasn't been used for a while"), toggle("LaterWhenIdle", s.LaterWhenIdle)),
          ...(s.LaterWhenIdle ? [item(esc(tr("%@ minutes without keyboard or mouse", s.LaterIdleMinutes)),
                                      `<input type="number" class="field" style="width:80px" min="2" max="60" data-key="LaterIdleMinutes" value="${s.LaterIdleMinutes}">`)] : []),
          item(L("When the screen is locked"), toggle("LaterWhenLocked", s.LaterWhenLocked)),
          caption(pc(tr("Only when the Mac is on power. Transcripts are always made right away. If you come back while notes are being written, that meeting is finished and the next ones wait. To write them now: the button in Hesper's window."))),
        ]),
      ]) +
      group(tr("Export"), [
        item(L("Copy notes to a folder"), `<span class="caption ellipsis" style="max-width:150px" title="${esc(s.ExportFolder)}">${esc(s.ExportFolder || tr("None"))}</span>
          <button class="btn small" data-do="exportFolder">${L("Choose…")}</button>${s.ExportFolder ? `<button class="btn small" data-do="exportRemove">${L("Remove")}</button>` : ""}`),
        item(L("Copy every new meeting's notes there automatically"), toggle("AutoExport", s.AutoExport, !s.ExportFolder)),
      ], tr("Markdown files with the date, participants and a #meeting tag — e.g. for an Obsidian vault."));
  }
  else if (pane === "models") {
    models = await call("catalog", { lang }) ?? { catalog: { notes: [], speech: [] }, installed: {} };
    const c = models.catalog, inst = models.installed, mj = state.modelJob;
    const row = (m, speech) => {
      const inUse = (speech ? state.speechModel : state.notesModel) === m.repo;
      const rec = (speech ? c.recommendedSpeech : c.recommendedNotes) === m.repo;
      const has = inst[m.repo] != null;
      return `<div class="item"><div class="label"><div class="row" style="gap:6px">${esc(m.name)}${rec ? tag("Recommended", "var(--accent)") : ""}${inUse ? tag("In use", "var(--ok)") : ""}</div>
        <div class="caption2">${m.size.toFixed(1)} GB · ${esc(m.description)}${m.tested ? "" : " · " + L("not tested with Hesper")}${m.fits ? "" : " · " + esc(pc(tr("Too big for this Mac")))}</div></div>
        <div class="control" style="flex-direction:column;align-items:flex-end;gap:2px;width:auto">${inUse ? "" :
          `<button class="btn small" data-use="${esc(m.repo)}" data-speech="${speech}" ${mj?.status || state.setup ? "disabled" : ""}>${L(has || !state.ready ? "Use" : "Download and use")}</button>
           ${has ? `<button class="plain" style="color:var(--secondary)" data-delete-model="${esc(m.repo)}">${L("Delete")}</button>` : ""}`}</div></div>`;
    };
    const custom = speech => {
      const repo = speech ? state.speechModel : state.notesModel, list = speech ? c.speech : c.notes;
      if (!repo || list.some(m => m.repo === repo)) return [];
      const rec = list.find(m => m.repo === (speech ? c.recommendedSpeech : c.recommendedNotes));
      return [`<div class="item"><div class="label"><div class="row" style="gap:6px">${esc(repo.split("/").pop())}${tag("Custom", "var(--warn)")}${tag("In use", "var(--ok)")}</div>
        <div class="caption2">${esc(repo)} · ${L("not tested with Hesper")}</div></div>
        <div class="control" style="width:auto">${rec ? `<button class="btn small" data-use="${esc(rec.repo)}" data-speech="${speech}">${esc(tr("Back to %@", rec.name))}</button>` : ""}</div></div>`];
    };
    const listed = new Set([...c.notes, ...c.speech].map(m => m.repo).concat([state.notesModel, state.speechModel, "base"]));
    const unused = Object.entries(inst).filter(([r]) => !listed.has(r));
    const check = mj?.check, checking = mj?.status === "Checking…";
    el.innerHTML =
      group("", [item(P("This Mac"), `<span class="caption">${esc(c.hardware)}</span>`)],
            pc(tr("Models run on this Mac only. Recommendations come from a list of models tested with Hesper (updated %@).", c.updated || "—"))) +
      (mj?.status && !checking ? group(tr("Downloading"), [`<div class="item" style="flex-direction:column;align-items:stretch;gap:6px"><div class="caption">${esc(tr(mj.status))}</div>${progressBar(mj.progress)}</div>`]) : "") +
      (mj?.error && !mj.check ? `<div class="error-text selectable">${esc(mj.error)}</div>` : "") +
      (state.ready ? "" : `<div class="caption">${L("Not set up yet: the models you choose here are downloaded during the one-time setup.")}</div>`) +
      group(tr("Notes model"), [...c.notes.map(m => row(m, false)), ...custom(false)]) +
      group(tr("Speech model"), [...c.speech.map(m => row(m, true)), ...custom(true)]) +
      group(tr("Custom model"), [
        item(L("Replace the"), segmented("@custom", [["notes", tr("Notes model")], ["speech", tr("Speech model")]], customSpeech ? "speech" : "notes")),
        `<div class="item"><input class="field grow" id="custom-link" placeholder="${esc(customSpeech ? "huggingface.co/Systran/faster-whisper-…" : "huggingface.co/unsloth/…-GGUF:Q4_K_M")}" value="${esc(customLink[customSpeech])}">
          <button class="btn small" id="custom-check" ${checking ? "disabled" : ""}>${L(checking ? "Checking…" : "Check")}</button></div>`,
        ...(check && mj.speech === customSpeech ? [check.compatible
          ? `<div class="item" style="flex-direction:column;align-items:stretch;gap:6px"><div style="color:var(--ok)" class="caption">✓ ${esc(tr("Compatible: %@", tr(check.key, ...(check.args ?? []))))}</div>
              <div class="row"><span class="grow caption">${esc(mj.repo)}</span><button class="btn small" id="custom-use">${L("Download and use anyway")}</button></div></div>`
          : `<div class="item error-text">${esc(tr("Hesper can't run it: %@", tr(check.key, ...(check.args ?? []))))}</div>`] : []),
      ], tr("For experiments: any model from Hugging Face. Hesper checks it can run it; you can go back to the recommended model at any time.")) +
      (unused.length ? group(tr("Downloaded, not in use"), unused.map(([r, gb]) =>
        item(esc(r.split("/").pop()), `<button class="btn small" data-delete-model="${esc(r)}">${esc(tr("Delete (%@ GB)", gb.toFixed(1)))}</button>`))) : "") +
      group(tr("Engine"), [
        item(L("Location"), `<button class="btn small" data-do="showHome">${L("Show folder")}</button>`),
        item(L("Log"), `<button class="btn small" data-do="log">${L("Open")}</button>`),
        item(L("Reinstall"), `<button class="btn small" data-do="reinstall" ${state.setup || state.job ? "disabled" : ""}>${L("Reinstall engine…")}</button>`),
      ]);
  }
  else if (pane === "notifications") el.innerHTML =
    (state.notificationProblem ? `<div class="card"><div class="row" style="color:var(--warn)">${icon("warn")}<span>${L(state.notificationProblem)}</span></div>
      <button class="btn small" style="align-self:flex-start" data-do="notificationSettings">${L("Turn them on…")}</button></div>` : "") +
    group(tr("Notify me"), [
    item(L("When notes are ready"), toggle("NotifyWhenReady", s.NotifyWhenReady)),
    item(L("When a call starts (“Record this call?”)"), toggle("CallReminders", s.CallReminders)),
    item(L("Stop by itself when the meeting is over (long quiet, call ended)"), toggle("StopWhenOver", s.StopWhenOver)),
    item(L("When the calendar meeting is over (“Stop recording?”)"), toggle("EndReminders", s.EndReminders)),
    item(L("5 min before a meeting: what's still open from last time"), toggle("Briefs", s.Briefs && state.calendar?.available && s.UseCalendar, !(state.calendar?.available && s.UseCalendar))),
    item(L("The day before my to-dos are due"), toggle("DueReminders", s.DueReminders)),
    item(L("Friday afternoon: my week's meetings and to-dos"), toggle("WeeklyRecap", s.WeeklyRecap)),
    item(L("Try"), `<button class="btn small" data-do="testNotification">${L("Send a test notification")}</button>`),
  ], linux() ? tr("Your desktop shows them; to change how, see your system's notification settings.")
             : tr("Windows shows them in the notification area; to change how, see Windows Settings → System → Notifications."));
  else if (pane === "privacy") {
    engineBytes ??= await call("engineSize");
    const accounts = state.oneDrive ?? [];
    const sync = s.Storage === "custom" ? await call("syncService") : null;
    const desc = s.Storage === "local" ? pc(tr("Stays on this Mac — never uploaded anywhere."))
      : s.Storage === "onedrive" ? tr("Synced to %@: backed up, and available on your other devices and on the web. Your company's OneDrive rules apply.",
                                      accounts.find(a => a.path === s.OneDrivePath)?.name ?? "OneDrive")
      : sync ? tr("This folder is synced to %@.", sync) : tr("This folder isn't synced to the cloud.");
    el.innerHTML =
      group(tr("Where notes are saved"), [
        `<div class="item radios">
          <label class="check"><input type="radio" name="storage" data-storage="local" ${s.Storage === "local" ? "checked" : ""} ${busy ? "disabled" : ""}>${P("This Mac only")}</label>
          ${linux() ? "" : `<label class="check"><input type="radio" name="storage" data-storage="onedrive" ${s.Storage === "onedrive" ? "checked" : ""} ${busy ? "disabled" : ""}>${esc(accounts.length ? "OneDrive" : pc(tr("OneDrive (not set up on this Mac)")))}</label>`}
          <label class="check"><input type="radio" name="storage" data-storage="custom" ${s.Storage === "custom" ? "checked" : ""} ${busy ? "disabled" : ""}>${L("Another folder…")}</label></div>`,
        ...(s.Storage === "onedrive" && accounts.length > 1 ? [item(L("Account"), `<select class="field" id="onedrive-account">${accounts.map(a =>
            `<option value="${esc(a.path)}" ${a.path === s.OneDrivePath ? "selected" : ""}>${esc(a.name)}</option>`).join("")}</select>`)] : []),
        caption(desc),
        ...(s.Storage !== "local" && s.AudioRetentionDays !== 0 ? [caption(tr("Audio files (~230 MB per hour) are synced too — turn off “Keep audio files” to sync only the notes."))] : []),
        `<div class="item"><span class="caption ellipsis grow" title="${esc(s.NotesFolder)}">${esc(s.NotesFolder)}</span>
          <button class="btn small" data-do="openFolder">${L("Open")}</button>
          ${s.Storage === "custom" ? `<button class="btn small" data-storage-change="custom" ${busy ? "disabled" : ""}>${L("Change…")}</button>` : ""}</div>`,
        ...(busy ? [caption(tr("Can be changed when nothing is recording or processing."))] : []),
        `<div id="move-ask"></div>`,
      ]) +
      group(tr("Audio recordings"), [item(L("Delete audio recordings"), select("AudioRetentionDays", RETENTION.map(([d, l]) => [d, tr(l)]), s.AudioRetentionDays))],
            tr("Notes and transcripts are kept. The audio — including the short voice samples used to name speakers — is deleted.")) +
      group(tr("Remove Hesper"), state.store ? [  // the Microsoft Store's: Windows removes it, with its folder
        caption(engineBytes ? tr("The engine, the AI models and your settings use %@. Uninstalling Hesper from Windows (Settings → Apps → Installed apps) deletes them too; your notes are kept.", fmtBytes(engineBytes))
                            : tr("Measuring the engine and AI models…")),
      ] : [
        caption(engineBytes ? linux() ? tr("The engine, the AI models and your settings use %@ (in %@). This removes everything, then Hesper itself.", fmtBytes(engineBytes), (state.home ?? "").replace(/^\/home\/[^/]+/, "~"))
                            : tr("The engine, the AI models and your settings use %@ (in %LOCALAPPDATA%\\Hesper). This removes everything, then Hesper itself.", fmtBytes(engineBytes))
                            : tr("Measuring the engine and AI models…")),
        item(L("Also move my meeting notes to the Trash"), `<label class="toggle"><input type="checkbox" id="remove-notes"><span></span></label>`),
        item(L("Uninstall"), `<button class="btn small danger" id="uninstall" ${busy || state.setup ? "disabled" : ""}>${L("Remove Hesper…")}</button>`),
        `<div id="uninstall-ask"></div>`,
      ]);
  }
  else if (pane === "voices") {
    voices = await call("voices") ?? [];
    el.innerHTML = group(tr("Known voices"), [
      caption(pc(tr("Name the speakers of a meeting (⋯ → Name the speakers) and Hesper recognises them next time. Voiceprints stay on this Mac."))),
      ...(voices.length ? voices.map(v => item(esc(v), `<button class="btn small" data-forget="${esc(v)}">${L("Forget")}</button>`))
                        : [caption(tr("No voices learned yet."))]),
    ]);
  }
  else if (pane === "about") {
    const u = state.update ?? {}, info = u.available;
    el.innerHTML = `<div class="row" style="gap:16px;padding:4px 2px">${appIcon(64)}<div><div class="wordmark" style="font-size:28px">Hesper</div>
        <div class="secondary">${L("Private meeting notes, fully offline")} · ${esc(state.version.replace(/\.0$/, ""))}${linux() ? " · " + L("Linux beta") : ""}</div></div></div>` +
      group("", [
        ...(state.store ? [caption(tr("The Microsoft Store keeps Hesper up to date."))]
          : info ? [item(L("Update available"), `<button class="btn small primary" data-do="installUpdate" ${state.recording || state.job || u.state === "downloading" ? "disabled" : ""}>${esc(tr("Install %@ and restart", info.version))}</button>`),
                    ...(info.notes ? [caption(info.notes)] : []),
                    ...(state.recording || state.job ? [caption(tr("Available once nothing is recording or processing."))] : [])]
                 : [item(L("Updates"), `<button class="btn small" data-do="checkUpdate">${L(u.state === "checking" ? "Checking…" : "Check now")}</button>`),
                    ...(u.checked ? [caption(tr("Up to date · checked %@", u.checked))] : [])]),
        ...(u.state === "downloading" ? [`<div class="item" style="flex-direction:column;align-items:stretch;gap:6px"><span class="caption">${L("Downloading the update…")}</span>${progressBar(u.progress)}</div>`] : []),
        ...(u.state === "failed" ? [`<div class="item error-text">${esc(u.error)}</div>`] : []),
        line(`<a data-url="${REPO}/releases">${L("Release notes")}</a>`),
        ...(state.store ? [] : [item(L("Receive test versions"), toggle("TestVersions", s.TestVersions), L("Versions with fixes still being tried, before they're released to everyone. Same signature checks as releases."))]),
      ]) +
      group(tr("Open source"), [
        `<div class="item"><div style="width:22px;height:22px;color:var(--accent)">${glyph("currentColor")}</div><div class="label"><b>${L("Hesper is free and open source")}</b>
          <div class="caption2">${L("Like it? A star on GitHub helps other people find it.")}</div></div>
          <button class="btn small primary" data-url="${REPO}">${L("Star on GitHub")}</button></div>`,
        item(L("Source code"), `<a data-url="${REPO}">github.com/Gbally/Hesper</a>`),
        item(L("Bugs and ideas"), `<a data-url="${REPO}/issues/new">${L("Report a problem…")}</a>`),
        item(L("License"), `<a data-url="${REPO}/blob/main/LICENSE">MIT</a> · <a data-url="${REPO}/blob/main/PRIVACY.md">${L("Privacy")}</a> · <a data-do="licenses">${L("Third-party licenses")}</a>`),
      ]) +
      group(tr("Credits"), [caption(tr("Speech: TheWhisper by TheStage AI (CC BY 4.0), based on OpenAI Whisper (MIT), via faster-whisper. Notes: Qwen (Apache 2.0), via llama.cpp. Speaker separation: pyannote segmentation (MIT) and NVIDIA TitaNet (CC BY 4.0), via sherpa-onnx."))]) +
      `<div class="caption" style="text-align:center">${L("by Gbally")} · <a data-do="log">${L("Open the log")}</a></div>`;
  }
  bindPane(el);
}

const hhmm = m => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
const fmtBytes = b => b > 1e9 ? `${(b / 1e9).toFixed(1)} GB` : `${Math.round(b / 1e6)} MB`;

function bindPane(el) {
  const s = state.settings;
  el.onchange = async e => {
    const t = e.target;
    if (t.dataset.lang) {
      const set = new Set(s.Languages.split(",").filter(Boolean));
      t.checked ? set.add(t.dataset.lang) : set.delete(t.dataset.lang);
      await save({ Languages: [...set].join(",") });
      return drawPane();
    }
    if (t.dataset.window) {
      const [h, m] = t.value.split(":").map(Number);
      const windows = s.LaterWindows.map(w => [...w]);
      windows[+t.dataset.window][+t.dataset.end] = h * 60 + m;
      return save({ LaterWindows: windows });
    }
    if (t.dataset.storage) return changeStorage(t.dataset.storage);
    if (t.id === "onedrive-account") return changeStorage("onedrive", t.value);
    const key = t.dataset.key;
    if (!key) return;
    if (key === "@login") return call("setLaunchAtLogin", { on: t.checked });
    const value = t.type === "checkbox" ? t.checked : t.type === "number" || key === "AudioRetentionDays" ? +t.value : t.value;
    await save({ [key]: value });
    if (key === "AppLanguage") { await loadLanguage(state.settings); renderSettings(); }
    else if (["EmailApp", "NotesTiming", "LaterInWindows", "LaterWhenIdle", "AutoExport", "TestVersions", "AudioRetentionDays"].includes(key)) drawPane();
    if (key === "TestVersions") call("checkUpdate");
  };
  el.onclick = async e => {
    const t = e.target;
    const seg = t.closest("[data-seg]");
    if (seg) {
      if (seg.dataset.seg === "@custom") { customSpeech = seg.dataset.value === "speech"; return drawPane(); }
      await save({ [seg.dataset.seg]: seg.dataset.value });
      return drawPane();
    }
    const url = t.closest("[data-url]")?.dataset.url;
    if (url) return call("openUrl", { url });
    const d = t.closest("[data-do]")?.dataset.do;
    if (d === "openFolder") call("openFolder");
    if (d === "log") call("openLog");
    if (d === "licenses") call("licenses");
    if (d === "showHome") call("showHome");
    if (d === "checkUpdate") call("checkUpdate");
    if (d === "notificationSettings") call("openNotificationSettings");
    if (d === "calendarLink" || d === "calendarLinkRemove") {
      const link = d === "calendarLink" ? $("#calendar-link").value.trim() : "";
      await call("useCalendarLink", { link });
      await refresh(); drawPane();
    }
    if (d === "testNotification") { await call("testNotification"); setTimeout(() => refresh().then(drawPane), 2000); }  // Windows lists Hesper once it has shown one
    if (d === "installUpdate") call("installUpdate");
    if (d === "reinstall" && confirm(tr("Reinstall the engine? Downloaded models are kept."))) call("startSetup");
    if (d === "exportFolder") { const f = await call("chooseFolder", { title: tr("Copy notes to a folder") }); if (f) { await save({ ExportFolder: f }); drawPane(); } }
    if (d === "exportRemove") { await save({ ExportFolder: "", AutoExport: false }); drawPane(); }
    if (t.closest("[data-storage-change]")) changeStorage("custom");
    const f = t.closest("[data-forget]")?.dataset.forget;
    if (f && confirm(tr("Forget %@'s voice?", f))) { await call("forgetVoice", { name: f }); drawPane(); }
    const use = t.closest("[data-use]");
    if (use) { await call("useModel", { repo: use.dataset.use, speech: use.dataset.speech === "true" }); models = null; }
    const del = t.closest("[data-delete-model]")?.dataset.deleteModel;
    if (del && confirm(tr("Delete %@?", del.split("/").pop()))) { await call("deleteModel", { repo: del }); models = null; }
    if (t.id === "custom-check") { customLink[customSpeech] = $("#custom-link").value; call("checkModel", { repo: customLink[customSpeech], speech: customSpeech }); }
    if (t.id === "custom-use" && confirm(tr("It isn't tested with Hesper. If results look wrong or processing fails, switch back to the recommended model here.")))
      call("useModel", { repo: state.modelJob.repo, speech: customSpeech });
    if (t.id === "add-window") { await save({ LaterWindows: [...s.LaterWindows, [18 * 60, 20 * 60]] }); drawPane(); }
    const rw = t.closest("[data-remove-window]")?.dataset.removeWindow;
    if (rw != null) { await save({ LaterWindows: s.LaterWindows.filter((_, i) => i !== +rw) }); drawPane(); }
    const hk = t.closest("[data-hotkey]")?.dataset.hotkey;
    if (hk) { hotkeyRecording = hk; drawPane(); }
    const hkClear = t.closest("[data-hotkey-clear]")?.dataset.hotkeyClear;
    if (hkClear) { await save({ [hkClear]: "" }); drawPane(); }
    if (t.id === "uninstall") {
      const notes = $("#remove-notes").checked;
      $("#uninstall-ask").innerHTML = `<div class="item" style="flex-direction:column;align-items:stretch;gap:8px"><b>${P("Remove Hesper from this Mac?")}</b>
        <div class="caption">${P(notes ? "Deletes the engine, the AI models, your settings and learned voices, and moves the app and your notes to the Trash. Hesper then quits."
                                       : "Deletes the engine, the AI models, your settings and learned voices, and moves the app to the Trash. Your notes are kept. Hesper then quits.")}</div>
        <div class="row"><span class="grow"></span><button class="btn small" id="uninstall-no">${L("Cancel")}</button><button class="btn small danger" id="uninstall-yes">${L("Remove Hesper")}</button></div></div>`;
      $("#uninstall-no").onclick = () => $("#uninstall-ask").innerHTML = "";
      $("#uninstall-yes").onclick = () => call("uninstall", { notes });
    }
  };
  el.querySelector("#custom-link")?.addEventListener("keydown", e => { if (e.key === "Enter") $("#custom-check").click(); });
}

// The shortcut field: the next key pressed with Ctrl, Alt or Win is the shortcut
addEventListener("keydown", async e => {
  if (!hotkeyRecording) return;
  e.preventDefault();
  if (e.key === "Escape") { hotkeyRecording = false; return drawPane(); }
  if (["Control", "Alt", "Shift", "Meta"].includes(e.key)) return;
  if (!e.ctrlKey && !e.altKey && !e.metaKey) return;
  const key = e.code.startsWith("Key") ? e.code.slice(3) : e.code.startsWith("Digit") ? e.code.slice(5) : e.key.length === 1 ? e.key.toUpperCase() : e.code;
  const combo = [e.ctrlKey && "Ctrl", e.altKey && "Alt", e.shiftKey && "Shift", e.metaKey && (linux() ? "Super" : "Win"), key].filter(Boolean).join("+");
  const which = hotkeyRecording;
  hotkeyRecording = false;
  await save({ [which]: combo });
  drawPane();
}, true);

/// A shortcut's button (click, then type it) and ✕ to remove it.
const hotkeyField = (key, value) => `<button class="btn hotkey" data-hotkey="${key}">${esc(hotkeyRecording === key ? tr("Type the shortcut…") : value || tr("None"))}</button>
  ${value ? `<button class="icon-btn" data-hotkey-clear="${key}" title="${L("Remove")}">✕</button>` : ""}`;

/// Where the notes go; with meetings already there, asks whether to move them (as the Mac does).
async function changeStorage(storage, path = "") {
  if (storage === "custom" && !path) path = await call("chooseFolder", { title: tr("Another folder…") }) ?? "";
  if (storage === "custom" && !path) return drawPane();
  const r = await call("changeStorage", { storage, path });
  if (typeof r === "number") {
    $("#move-ask").innerHTML = `<div class="item" style="flex-direction:column;align-items:stretch;gap:8px">
      <b>${esc(tr("Move your %@ existing meeting(s) to the new location?", r))}</b>
      <div class="caption">${L("Meetings left behind won't show in the history, but stay in their folder.")}</div>
      <div class="row"><span class="grow"></span><button class="btn small" id="move-no">${L("Leave them where they are")}</button>
        <button class="btn small primary" id="move-yes">${L("Move them")}</button></div></div>`;
    $("#move-no").onclick = async () => { await call("changeStorage", { storage, path, move: false }); await refresh(); drawPane(); };
    $("#move-yes").onclick = async () => {
      const res = await call("changeStorage", { storage, path, move: true });
      await refresh(); drawPane();
      if (String(res).startsWith("failed:")) alert(tr("%@ meeting(s) couldn't be moved — they're still in %@.", res.slice(7), ""));
    };
    return;
  }
  await refresh();
  drawPane();
}

// ============================================================ first launch
let step = 0, welcomeModels = null;
function renderWelcome() {
  document.title = tr("Welcome to Hesper");
  const s = state.settings;
  const steps = 4;
  // The models picked for this PC, said before they're downloaded (as the Mac's welcome)
  if (!welcomeModels && !state.ready) call("catalog", { lang }).then(c => { welcomeModels = c; if (step === 0 && c) renderWelcome(); });
  const modelName = (list, repo) => list?.find(m => m.repo === repo)?.name ?? repo;
  const c = welcomeModels?.catalog;
  const summary = c && !state.ready ? pc(tr("Next, Hesper downloads its AI models, picked for this Mac (%@): %@. It takes 10–20 minutes — you can finish the setup meanwhile.",
    c.hardware, `${modelName(c.notes, state.notesModel || c.recommendedNotes)} + Whisper ${modelName(c.speech, state.speechModel || c.recommendedSpeech)}`)) : "";
  const point = (ic, t) => `<div class="row" style="align-items:flex-start;gap:10px"><span style="color:var(--accent);padding-top:1px">${icon(ic)}</span><span>${P(t)}</span></div>`;
  const pages = [
    () => `<div style="display:flex;flex-direction:column;align-items:center;text-align:center;gap:8px;padding-top:6px">${appIcon(72)}
      <div class="title2" style="font-size:26px">${esc(tr("Welcome to Hesper"))}</div>
      <div class="secondary" style="font-size:15px">${esc(tr("Meeting notes that never leave your PC."))}</div></div>
      <div style="display:flex;flex-direction:column;gap:10px;padding:0 12px">
        ${point("wave", "Records Teams, Zoom and Meet calls — your voice and the other participants'.")}
        ${point("person", "Writes a transcript with who said what, then a summary, decisions and to-dos.")}
        ${point("lock", "Everything runs on this Mac: no account, no cloud, no subscription.")}</div>
      ${group("", [item(L("App language"), select("AppLanguage", [["", tr(linux() ? "Same as the system" : "Same as Windows")], ...Object.entries(LANGS)], s.AppLanguage))])}
      ${summary ? `<div class="caption">${esc(summary)}</div>` : ""}`,
    () => group(tr("You"), [item(L("Your name"), text("MyName", s.MyName))], tr("Used for your voice in transcripts and to find the to-dos that are yours.")) +
      `<div><div class="group-title">${esc(tr("Languages spoken in your meetings"))}</div><div class="group"><div class="langs">${
        Object.entries(SPOKEN).slice(0, 9).map(([c, l]) => `<label class="check"><input type="checkbox" data-lang="${c}" ${s.Languages.split(",").includes(c) ? "checked" : ""}>${esc(languageName(c))}</label>`).join("")}</div></div></div>` +
      group("", [item(L("Write the notes in"), select("NotesLanguage", [["auto", tr("Same as the meeting")], ...Object.entries(SPOKEN).map(([c, l]) => [l, languageName(c)])], s.NotesLanguage))]),
    () => group(tr("Audio"), [
        item(L("Microphone"), select("Microphone", [["", tr(linux() ? "System default" : "Windows default")], ...(devices?.mics ?? []).map(d => [d, d])], s.Microphone)),
        item(L("PC sound from"), select("Speakers", [["", tr(linux() ? "System default" : "Windows default")], ...(devices?.speakers ?? []).map(d => [d, d])], s.Speakers)),
      ]) + `<div class="caption">${esc(tr("Hesper records your microphone and what your PC plays (the other people in a call)."))}</div>`,
    () => `<div style="display:flex;flex-direction:column;align-items:center;text-align:center;gap:12px;padding-top:6px">
      <div style="width:56px;height:56px;color:var(--accent)">${glyph("currentColor")}</div>
      <div class="title2">${esc(tr("You're all set"))}</div>
      <div class="secondary" style="max-width:440px">${esc(!linux() ? tr("Click Hesper's icon in the notification area (bottom right, maybe under ^), then the record button when a meeting starts. Your notes appear there when it ends.")
        : desktop().tray ? tr("Click Hesper's icon in the top bar (or the system tray), then “Open Hesper” and the record button when a meeting starts. Your notes appear there when it ends.")
        : tr("Hesper opens in its own window: click the record button when a meeting starts. Your notes appear there when it ends. Closing the window keeps Hesper running; open it again from your apps."))}</div></div>` +
      group("", [
        item(L("Start / stop recording"), `<span class="mono">${esc(s.Hotkey || tr("None"))}</span>`),
        item(L("Record calls automatically"), toggle("AutoRecord", s.AutoRecord)),
        item(P("Open Hesper at login"), toggle("@login", state.launchAtLogin)),
      ], tr("Everything else — where notes are saved, meeting types, AI models — is in Settings (gear icon).")),
  ];
  $("#app").innerHTML = `<div class="window">
    <div class="pane welcome grow"><div class="steps">${Array.from({ length: steps }, (_, i) => `<div class="${i <= step ? "on" : ""}"></div>`).join("")}</div>
      <div id="page">${pages[step]()}</div></div>
    <div id="welcome-status" style="padding:0 32px"></div>
    <div class="welcome-foot" id="welcome-foot"></div></div>`;
  drawWelcomeStatus();
  $("#page").onchange = async e => {
    const t = e.target, s2 = { ...state.settings };
    if (t.dataset.key === "@login") return call("setLaunchAtLogin", { on: t.checked });
    if (t.dataset.lang) {
      const set = new Set(s2.Languages.split(",").filter(Boolean));
      t.checked ? set.add(t.dataset.lang) : set.delete(t.dataset.lang);
      s2.Languages = [...set].join(",");
    } else if (t.dataset.key) s2[t.dataset.key] = t.type === "checkbox" ? t.checked : t.value;
    state.settings = s2;
    await call("saveSettings", { settings: s2 });
    if (t.dataset.key === "AppLanguage") { await loadLanguage(state.settings); renderWelcome(); }
  };
}

/// The setup's progress and the buttons: redrawn as the setup goes, without touching the page
/// above (a list open in it would close).
function drawWelcomeStatus() {
  const steps = 4, setup = state.setup, ready = state.ready;
  const status = $("#welcome-status"), foot = $("#welcome-foot");
  if (!status || !foot) return;
  status.innerHTML = step === 0 || ready ? "" : setup ? `<div class="caption" style="margin-bottom:6px">${esc(tr(setup.text))}</div>${progressBar(setup.progress)}`
    : state.setupError ? `<div class="error-text">${esc(tr("Setup stopped"))}: ${esc(state.setupError)}</div>` : "";
  foot.innerHTML = `${step > 0 ? `<button class="btn" id="back">${esc(tr("Back"))}</button>` : ""}
    <span class="grow"></span>
    ${!ready && !setup && state.setupError ? `<button class="btn" id="retry">${esc(tr("Try again"))}</button>` : ""}
    ${step === 0 ? `<button class="btn primary" id="next">${esc(tr("Get started"))}</button>`
      : step < steps - 1 ? `<button class="btn primary" id="next">${esc(tr("Continue"))}</button>`
      : `<button class="btn primary" id="done" ${ready ? "" : "disabled"}>${esc(ready ? tr("Done") : tr("Hesper is setting up…"))}</button>`}`;
  $("#back") && ($("#back").onclick = () => { step--; renderWelcome(); });
  $("#retry") && ($("#retry").onclick = () => call("startSetup"));
  $("#next") && ($("#next").onclick = async () => {
    if (step === 0 && !state.ready) call("startSetup");
    if (step === 1) devices ??= await call("devices");
    step++; renderWelcome();
  });
  $("#done") && ($("#done").onclick = async () => { await call("welcomed"); call("close"); });
}

// ============================================================ routing
function route() {
  const [page, arg] = decodeURIComponent(location.hash.slice(1)).split(/\/(.*)/s);
  return { page: page || "home", arg: arg ?? "" };
}

function render() {
  const { page, arg } = route();
  if (page === "home") { homeView = "home"; renderHome(); }
  else if (page === "meeting") loadMeeting(arg);
  else if (page === "settings") { pane = arg || pane; renderSettings(); }
  else if (page === "welcome") renderWelcome();
}

handlers.state = async data => {
  const before = JSON.stringify(state?.settings);
  if (data) { state = data; markPlatform(); } else await refresh();
  if (!state.stopping && state.recording?.id !== stoppingId) { stoppingId = null; discarding = false; }  // stopped
  if (JSON.stringify(state.settings) !== before) await loadLanguage(state.settings);
  const { page, arg } = route();
  if (page === "home") { drawContent(); drawTabs(); }
  else if (page === "meeting" && view !== "speakers") {
    // Read the meeting again only when it changed; a job's progress on it only redraws it
    const seen = JSON.stringify([state.meetings.find(m => m.id === arg) ?? null, state.busy.includes(arg)]);
    if (seen !== meetingSeen) { meetingSeen = seen; loadMeeting(arg); }
    else if ((state.playing !== playingSeen || state.job?.id === arg) && meeting && !editing && view === "notes") renderMeeting();
    if (view === "notepad") drawPadStatus();
    playingSeen = state.playing;
  }
  else if (page === "welcome") drawWelcomeStatus();
  else if (page === "settings" && ["models", "about", "privacy", "general", "recording"].includes(pane) && !document.activeElement?.matches("input:not([type=checkbox]):not([type=radio]), select")) drawPane();
};
handlers.live = data => drawLive(data);
handlers.view = v => { if (route().page === "home") { homeView = v; renderHome(); } };
addEventListener("hashchange", render);
addEventListener("keydown", e => { if (e.key === "Escape" && route().page === "home" && !search && !detachedWindow()) call("hide"); });

(async () => {
  await refresh();
  if (!state) {  // a plain browser: a sample state, to look at the design
    state = { ready: true, settings: { MyName: "Guillaume", Languages: "en,fr", NotesFolder: "C:\\Users\\you\\Documents\\MeetingNotes", TodoFilter: "standard",
              Template: "general", SummaryStyle: "standard", NotesLanguage: "auto", Vocabulary: "", Microphone: "", Speakers: "", NotifyWhenReady: true, AppLanguage: "" },
              busy: [], meetings: [
                { id: "a", title: "Android 12 Login Fix Update", date: new Date().toISOString(), duration: 1520, hasNotes: true, actions: [{ owner: "Guillaume", task: "Call the vendor about the API keys", due_date: new Date().toISOString().slice(0, 10) }, { owner: "Priya", task: "fix login crash" }], done: [] },
                { id: "b", title: "Client pilot review", date: "2026-11-18T14:00:00", duration: 2710, hasNotes: true, actions: [], done: [] }],
              version: "0.7.0.0", gpu: true };
  }
  await loadLanguage(state.settings);
  render();
})();
