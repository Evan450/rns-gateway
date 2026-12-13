// app.js - the booth's page: welcome, people heard on the mesh, conversations.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Everything a visitor types goes into the DOM as text (textContent), never as
// HTML: messages come from strangers on the mesh.
//
// Privacy: nothing is stored unless the visitor turns on "Remember
// me". Then the identity, its announce stamp, the display name and the
// conversations go into this browser's localStorage, and nowhere else.
import { hex, unhex } from "./rns/bytes.js";
import { BoothClient, Identity } from "./rns/client.js";
import * as C from "./rns/crypto.js";
import { SINGLE_PACKET_MAX_CONTENT } from "./rns/lxmf.js";
import { meshtasticLine } from "./mesht.js";

const $ = (id) => document.getElementById(id);
const STORE = "booth.v1";
const EXPECTED_STAMP_ATTEMPTS = 2 ** 25;      // a cost-25 stamp takes 2^25 tries on average
// RNS transport nodes pass on one announce per address per hour, plus 5 extra.
// Joining, reconnecting and renaming spend those; the timer mustn't.
const REANNOUNCE_MS = 2 * 60 * 60 * 1000;
const RECEIPT_PATIENCE_MS = 90 * 1000;
const FIRST_SEND_GRACE_MS = 3000;
// The box counts Meshtastic radios on short visits every 10 minutes by default,
// and each /status request flashes its activity light, so ask rarely.
const MESHT_POLL_MS = 5 * 60 * 1000;
const utf8 = new TextEncoder();

// ---- tiny DOM helper --------------------------------------------------------------

function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "text") el.textContent = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "style") Object.assign(el.style, v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) el.append(kid);
  return el;
}
const svg = (paths, cls) => {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 24 14");
  if (cls) s.setAttribute("class", cls);
  for (const d of paths) {
    const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
    p.setAttribute("d", d);
    s.append(p);
  }
  return s;
};
const TICK = ["M2 7.5l3.5 3.5L12 4"];
const TICKS = ["M1 7.5l3.5 3.5L11 4", "M9 11l7-7"];

// ---- formatting -------------------------------------------------------------------------

const short = (addr) => addr.slice(0, 4) + "…" + addr.slice(-4);
const grouped = (addr) => addr.match(/.{1,4}/g).join(" ");
function ago(t) {
  const s = (Date.now() - t) / 1000;
  if (s < 45) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return new Date(t).toLocaleDateString([], { month: "short", day: "numeric" });
}
const clock = (t) => new Date(t).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
function day(t) {
  const d = new Date(t), today = new Date();
  if (d.toDateString() === today.toDateString()) return "Today";
  if (d.toDateString() === new Date(today - 86400000).toDateString()) return "Yesterday";
  return d.toLocaleDateString([], { weekday: "long", month: "short", day: "numeric" });
}
function where(hops) {
  if (!hops) return "";
  if (hops <= 2) return "right by the booth";
  return `${hops - 1} hops from the booth`;
}
const hopClass = (hops) => (hops <= 2 ? "h1" : hops <= 4 ? "h2" : "h3");

/** Two hues from the address bytes, and the name's first letter. */
function paintAvatar(el, addr, name) {
  const b = unhex(addr.slice(0, 6));
  const h1 = Math.round((b[0] / 255) * 360), h2 = (h1 + 40 + (b[1] % 90)) % 360;
  el.style.setProperty("--a", `hsl(${h1} 72% 58%)`);
  el.style.setProperty("--b", `hsl(${h2} 70% 42%)`);
  // No name: the address's first character, so two anonymous people still differ
  el.textContent = (name && Array.from(name.trim())[0]?.toUpperCase()) || addr[0].toUpperCase();
}

// ---- state ----------------------------------------------------------------------------------

const state = {
  keep: false,
  name: "",
  identity: null,
  stamp: null,
  convos: new Map(),     // hex address -> { addr, name, messages: [], unread, updated }
  peers: new Map(),      // hex address -> path entry (LXMF announces heard)
  open: null,            // hex address of the conversation on screen
  announced: false,
  sendReady: false,      // announced, plus a grace period for the announce to spread
};
let client;
let announcedResolve;
const announcedOnce = new Promise((r) => { announcedResolve = r; });

function storage() { try { return window.localStorage; } catch { return null; } }

function save() {
  const ls = storage();
  if (!ls) return;
  if (!state.keep) { ls.removeItem(STORE); return; }
  const convos = [...state.convos.values()].map((c) => ({
    ...c, messages: c.messages.slice(-200).map(({ retry, ...m }) => m),
  }));
  try {
    ls.setItem(STORE, JSON.stringify({
      v: 1, identity: hex(state.identity.prv), stamp: state.stamp ? hex(state.stamp) : null,
      name: state.name, convos,
    }));
  } catch { toast("This browser wouldn't let the booth save. Messages stay until you close the page."); }
}

function load() {
  try {
    const raw = storage()?.getItem(STORE);
    return raw ? JSON.parse(raw) : null;
  } catch { return null; }
}

function convo(addr) {
  let c = state.convos.get(addr);
  if (!c) {
    c = { addr, name: state.peers.get(addr)?.displayName || null, messages: [], unread: 0, updated: Date.now() };
    state.convos.set(addr, c);
  }
  return c;
}
const nameOf = (addr) => state.peers.get(addr)?.displayName || state.convos.get(addr)?.name || null;

// ---- toast ------------------------------------------------------------------------------

let toastTimer;
function toast(text) {
  const t = $("toast");
  t.textContent = text;
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 3200);
}

async function copy(text) {
  try { await navigator.clipboard.writeText(text); toast("Address copied"); return; } catch {}
  // navigator.clipboard needs HTTPS; the box serves plain HTTP
  const ta = h("textarea", { style: { position: "fixed", opacity: "0" } });
  ta.value = text;
  document.body.append(ta);
  ta.select();
  const ok = document.execCommand?.("copy");
  ta.remove();
  toast(ok ? "Address copied" : "Couldn't copy; press and hold the address instead");
}

// ---- rendering: home ---------------------------------------------------------------------------

function renderHome() {
  const convos = [...state.convos.values()].sort((a, b) => b.updated - a.updated);
  $("conversations").replaceChildren(...convos.map((c) => {
    const last = c.messages[c.messages.length - 1];
    const name = nameOf(c.addr);
    const av = h("span", { class: "avatar" });
    paintAvatar(av, c.addr, name);
    const preview = last ? (last.mine ? "You: " : "") + last.text.replace(/\s+/g, " ") : "No messages yet";
    return h("li", {},
      h("button", { type: "button", class: c.addr === state.open ? "active" : null, onclick: () => openChat(c.addr) },
        av,
        h("span", { class: "who" }, h("strong", { text: name || `Someone ${short(c.addr)}` }), h("small", { text: preview })),
        h("span", { class: "meta" },
          h("span", { text: last ? ago(last.ts) : "" }),
          c.unread ? h("span", { class: "unread", text: String(c.unread) }) : null)));
  }));
  $("no-conversations").hidden = convos.length > 0;

  const peers = [...state.peers.values()].sort((a, b) => b.heard - a.heard);
  $("peers").replaceChildren(...peers.map((p) => {
    const addr = hex(p.destHash);
    const av = h("span", { class: "avatar" });
    paintAvatar(av, addr, p.displayName);
    return h("li", {},
      h("button", { type: "button", onclick: () => openChat(addr) },
        av,
        h("span", { class: "who" },
          h("strong", { text: p.displayName || "Anonymous" }),
          h("small", { text: `${where(p.hops)} · ${short(addr)}` })),
        h("span", { class: "meta" },
          h("span", { class: `hops ${hopClass(p.hops)}`, title: `${p.hops} hops` }, h("i"), h("i"), h("i")),
          h("span", { text: ago(p.heard) }))));
  }));
  $("no-peers").hidden = peers.length > 0;
  $("peer-count").textContent = peers.length ? String(peers.length) : "";

  const unread = convos.reduce((n, c) => n + c.unread, 0);
  document.title = (unread ? `(${unread}) ` : "") + (boothName || "Mesh Booth");
  renderStatus();
}

function renderStatus() {
  const s = $("status");
  const on = client?.connected;
  s.className = "status " + (on ? "on" : "off");
  const n = state.peers.size;
  s.lastElementChild.textContent = !on ? "Reconnecting to the booth…"
    : !state.announced ? "Connected · getting you on the mesh"
    : `On the mesh · ${n} ${n === 1 ? "person" : "people"} heard`;
}

function renderMe() {
  const addr = hex(client.dest);
  paintAvatar($("me-avatar"), addr, state.name);
  paintAvatar($("me-avatar-large"), addr, state.name);
  $("me-name").textContent = state.name || "Anonymous";
  $("me-address").textContent = grouped(addr);
  $("rename").value = state.name;
  $("keep2").checked = state.keep;
  $("crypto-note").textContent = C.backend() === "webcrypto"
    ? "Encryption runs in your browser's built-in WebCrypto."
    : "Encryption runs in this page's own JavaScript, because the booth serves plain HTTP and browsers keep their built-in crypto for HTTPS.";
}

// ---- rendering: one conversation ---------------------------------------------------------------------

const STAGES = {
  waiting: "Getting you on the mesh first…",
  finding: "Looking for a route…",
  stamping: "Doing the proof of work they ask for…",
  sending: "Sending…",
};

function renderChat() {
  const addr = state.open;
  if (!addr) return;
  const c = convo(addr);
  const name = nameOf(addr);
  const peer = state.peers.get(addr);
  paintAvatar($("chat-avatar"), addr, name);
  $("chat-name").textContent = name || "Someone";
  $("chat-sub").textContent = peer ? `${where(peer.hops)} · heard ${ago(peer.heard)}` : `${short(addr)} · not heard yet`;

  const list = $("messages");
  const atBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 80;
  const items = [];
  let lastDay = "";
  for (const m of c.messages) {
    const d = day(m.ts);
    if (d !== lastDay) { items.push(h("li", { class: "day", text: d })); lastDay = d; }
    items.push(renderMessage(m));
  }
  if (!c.messages.length) items.push(h("li", { class: "day", text: peer ? "Say hello. Messages are end-to-end encrypted." : "Nobody has heard this address announce yet. You can still try." }));
  list.replaceChildren(...items);
  if (atBottom || c.justSent) { list.scrollTop = list.scrollHeight; c.justSent = false; }
  if (c.unread) { c.unread = 0; save(); renderHome(); }
}

function renderMessage(m) {
  const info = h("span", { class: "info" });
  if (m.mine) {
    if (STAGES[m.state]) info.append(h("span", { class: "working" }), m.stageText || STAGES[m.state]);
    else if (m.state === "sent") info.append(clock(m.ts), svg(TICK), m.slow ? "sent, no receipt yet" : "sent");
    else if (m.state === "delivered") { info.classList.add("delivered"); info.append(clock(m.ts), svg(TICKS), "delivered"); }
    else if (m.state === "failed") {
      info.classList.add("failed");
      info.append(m.error || "Didn't send", " · ", h("button", { type: "button", text: "Try again", onclick: () => retry(m) }));
    }
  } else {
    info.append(clock(m.ts));
    if (m.verified === null) info.append(h("span", { class: "warn", text: "· sender not verified yet" }));
  }
  return h("li", { class: `msg ${m.mine ? "mine" : "theirs"}${m.state === "failed" ? " failed" : ""}` },
    h("div", { class: "bubble", text: m.text }), info);
}

// ---- navigation --------------------------------------------------------------------------------------------

function show(view) { document.body.dataset.view = view; }

function openChat(addr, { push = true } = {}) {
  state.open = addr;
  convo(addr);
  show("chat");
  renderChat();
  renderHome();
  updateBudget();
  if (push) history.pushState({ chat: addr }, "", `#${addr}`);
  if (matchMedia("(pointer: fine)").matches) $("draft").focus();
}

function closeChat() {
  state.open = null;
  show("home");
  renderHome();
}

window.addEventListener("popstate", (e) => {
  if (e.state?.chat) openChat(e.state.chat, { push: false });
  else if (document.body.dataset.view === "chat") closeChat();
});

// ---- sending ------------------------------------------------------------------------------------------------

function updateBudget() {
  const left = SINGLE_PACKET_MAX_CONTENT - utf8.encode($("draft").value).length;
  const b = $("budget");
  b.textContent = left < 120 ? String(left) : "";
  b.className = "budget" + (left < 0 ? " over" : left < 40 ? " low" : "");
  $("send").disabled = left < 0 || !$("draft").value.trim();
  const ta = $("draft");
  ta.style.height = "auto";
  ta.style.height = Math.min(ta.scrollHeight + 2, 144) + "px";
}

async function send(addr, m) {
  const c = convo(addr);
  const step = (s, text) => { m.state = s; m.stageText = text; if (state.open === addr) renderChat(); };
  try {
    if (!state.sendReady) {
      step("waiting");
      await announcedOnce;
    }
    const sent = await client.sendMessage(unhex(addr), m.text, { onStage: (s) => step(s) });
    m.id = hex(sent.id);
    m.ts = Date.now();
    step("sent");
    save();
    const slow = setTimeout(() => { if (m.state === "sent") { m.slow = true; if (state.open === addr) renderChat(); } }, RECEIPT_PATIENCE_MS);
    if (await sent.delivered) {
      clearTimeout(slow);
      m.state = "delivered";
      m.slow = false;
      save();
      if (state.open === addr) renderChat();
      renderHome();
    }
  } catch (err) {
    m.state = "failed";
    m.error = /no path/.test(err.message) ? "Couldn't find a route to them"
      : /not connected/.test(err.message) ? "Not connected to the booth"
      : err instanceof RangeError ? "Too long for one packet" : "Didn't send";
    save();
    if (state.open === addr) renderChat();
  }
  c.updated = Date.now();
  renderHome();
}

function retry(m) {
  m.state = "finding";
  m.error = null;
  send(state.open, m);
}

$("composer").addEventListener("submit", (e) => {
  e.preventDefault();
  const text = $("draft").value.trim();
  if (!text || !state.open || utf8.encode(text).length > SINGLE_PACKET_MAX_CONTENT) return;
  const c = convo(state.open);
  const m = { mine: true, text, ts: Date.now(), state: "finding" };
  c.messages.push(m);
  c.updated = Date.now();
  c.justSent = true;
  $("draft").value = "";
  updateBudget();
  renderChat();
  send(state.open, m);
});
$("draft").addEventListener("input", updateBudget);
$("draft").addEventListener("keydown", (e) => {
  // Enter sends on a keyboard; on a phone it's a new line and the button sends
  if (e.key === "Enter" && !e.shiftKey && matchMedia("(pointer: fine)").matches) {
    e.preventDefault();
    $("composer").requestSubmit();
  }
});
$("back").addEventListener("click", () => history.back());

// ---- receiving ------------------------------------------------------------------------------------------------

function onMessage(m) {
  const addr = hex(m.sourceHash);
  const c = convo(addr);
  const id = hex(m.id);
  if (c.messages.some((x) => x.id === id)) return;                // LXMF may deliver twice
  const text = (m.title ? m.title + "\n" : "") + m.content;
  c.messages.push({ mine: false, id, text, ts: Math.min(Date.now(), m.timestamp * 1000 || Date.now()), verified: m.verified });
  if (m.sourceName) c.name = m.sourceName;
  c.updated = Date.now();
  const looking = state.open === addr && document.visibilityState === "visible";
  if (!looking) {
    c.unread++;
    toast(`New message from ${nameOf(addr) || "someone"}`);
    navigator.vibrate?.(60);
  }
  save();
  renderHome();
  if (state.open === addr) renderChat();
}

let peerRender;
function onPeer(entry) {
  const addr = hex(entry.destHash);
  state.peers.set(addr, entry);
  const c = state.convos.get(addr);
  if (c && entry.displayName) c.name = entry.displayName;
  clearTimeout(peerRender);
  peerRender = setTimeout(() => { renderHome(); if (state.open === addr) renderChat(); }, 150);
}

// ---- announcing -------------------------------------------------------------------------------------------------

async function announce() {
  if (!client.connected || !state.stamp) return;
  try {
    await client.announce();
    if (!state.announced) {
      state.announced = true;
      // A first message sent right behind the announce can reach the
      // recipient before the box has passed the announce on (transport nodes
      // wait up to half a second, and LoRa caps announce airtime). The
      // recipient then can't check its signature. A short grace avoids that.
      setTimeout(() => { state.sendReady = true; announcedResolve(); }, FIRST_SEND_GRACE_MS);
      const note = $("announce-note");
      note.replaceChildren(h("span", { text: "✓" }), `You're on the mesh. People can find you as ${state.name || "Anonymous"}.`);
      setTimeout(() => { note.hidden = true; }, 6000);
    }
    renderStatus();
  } catch { /* not connected; we try again on reconnect */ }
}

let renameTimer;
function rename(name) {
  state.name = name.trim().slice(0, 32);
  client.displayName = state.name;
  save();
  renderMe();
  clearTimeout(renameTimer);
  renameTimer = setTimeout(announce, 800);      // the stamp doesn't change; only the name does
}

// ---- welcome and minting -------------------------------------------------------------------------------------------

function showMinting(attempts, done) {
  const frac = done ? 1 : 1 - Math.exp(-attempts / EXPECTED_STAMP_ATTEMPTS);
  const offset = (97.4 * (1 - frac)).toFixed(1);
  for (const ring of document.querySelectorAll(".mint-ring")) ring.style.strokeDashoffset = offset;
  $("mint-ring").style.strokeDashoffset = offset;
  if (done) {
    $("minting").classList.add("done");
    $("mint-title").textContent = "Your address is ready";
    $("mint-detail").textContent = grouped(hex(client.dest));
  }
}

function enterHome() {
  show("home");
  renderMe();
  renderHome();
  if (!state.announced) {
    const note = $("announce-note");
    note.hidden = false;
    const ring = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    ring.setAttribute("viewBox", "0 0 36 36");
    ring.setAttribute("class", "progress");
    ring.innerHTML = '<circle class="bg" cx="18" cy="18" r="15.5"/><circle class="fg mint-ring" cx="18" cy="18" r="15.5"/>';
    note.replaceChildren(ring, h("span", { text: "Minting your address. You can look around; messages go out as soon as it's done." }));
  }
  if (location.hash.length === 33) openChat(location.hash.slice(1), { push: false });
}

$("join").addEventListener("submit", (e) => {
  e.preventDefault();
  state.keep = $("keep").checked;
  rename($("name").value);
  history.replaceState({}, "", location.pathname);
  enterHome();
  announce();
});

// ---- sheets ----------------------------------------------------------------------------------------------------------

$("open-me").addEventListener("click", () => { renderMe(); $("me").showModal(); });
$("me-address").addEventListener("click", () => copy(hex(client.dest)));
$("rename").addEventListener("input", (e) => rename(e.target.value));
$("keep2").addEventListener("change", (e) => {
  state.keep = e.target.checked;
  save();
  toast(state.keep ? "Kept on this phone" : "Will be forgotten when you close the page");
});
$("forget").addEventListener("click", () => {
  if (!confirm("Start over? This address and every conversation on this phone will be gone for good.")) return;
  storage()?.removeItem(STORE);
  location.replace(location.pathname);
});
$("status").addEventListener("click", () => { renderMe(); $("me").showModal(); });

$("new-message").addEventListener("click", () => {
  $("to").value = "";
  $("to-error").textContent = "";
  $("compose-to").showModal();
  $("to").focus();
});
// Cancel is type="button": Enter in the field submits with the form's first
// submit button, and that must be Open, not Cancel
$("to-cancel").addEventListener("click", () => $("compose-to").close());
$("to-form").addEventListener("submit", (e) => {
  const addr = $("to").value.replace(/[^0-9a-f]/gi, "").toLowerCase();
  if (addr.length !== 32) {
    e.preventDefault();
    $("to-error").textContent = "An address is 32 characters, 0-9 and a-f.";
    return;
  }
  if (addr === hex(client.dest)) {
    e.preventDefault();
    $("to-error").textContent = "That's you.";
    return;
  }
  setTimeout(() => openChat(addr), 0);
});
for (const d of document.querySelectorAll("dialog")) {
  d.addEventListener("click", (e) => { if (e.target === d) d.close(); });   // tap outside closes
}

// ---- start -------------------------------------------------------------------------------------------------------------

let boothName = "";
async function boothInfo() {
  // The box may say what it's called and where it is; the dev bridge doesn't
  try {
    const r = await fetch("booth.json", { cache: "no-store" });
    if (!r.ok || !(r.headers.get("content-type") || "").includes("json")) return;
    const info = await r.json();
    if (typeof info.name === "string" && info.name.trim()) {
      boothName = info.name.trim().slice(0, 40);
      $("booth-name").textContent = boothName;
      $("home-title").textContent = boothName;
    }
    if (typeof info.tagline === "string" && info.tagline.trim()) $("booth-tagline").textContent = info.tagline.trim().slice(0, 160);
    // The operator's own wording for the public-resource notice (theirs to word, and to check)
    if (typeof info.notice === "string" && info.notice.trim()) {
      for (const el of document.querySelectorAll(".booth-notice")) el.textContent = info.notice.trim().slice(0, 600);
    }
  } catch {}
}

let meshtAsked = 0;
async function meshtastic() {
  // Only the box has /status; the dev bridge answers it with the page, and isn't JSON
  if (document.hidden || Date.now() - meshtAsked < 60000) return;
  meshtAsked = Date.now();
  let line = null;
  try {
    const r = await fetch("status", { cache: "no-store" });
    if (r.ok && (r.headers.get("content-type") || "").includes("json")) line = meshtasticLine((await r.json()).meshtastic);
  } catch {}
  $("mesht").hidden = !line;
  if (!line) return;
  $("mesht-count").textContent = line.count;
  $("mesht-text").textContent = line.text;
}

async function start() {
  if (typeof BigInt === "undefined" || typeof WebSocket === "undefined" || !globalThis.crypto?.getRandomValues) {
    show("unsupported");
    return;
  }
  boothInfo();
  meshtastic();
  setInterval(meshtastic, MESHT_POLL_MS);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) meshtastic(); });
  // ?crypto=javascript tries the box's plain-HTTP path from a secure origin
  const force = new URLSearchParams(location.search).get("crypto");
  await C.init(force === "javascript" || force === "webcrypto" ? force : undefined);

  const saved = load();
  if (saved?.identity?.length === 128) {
    state.keep = true;
    state.name = saved.name || "";
    state.identity = await Identity.fromBytes(unhex(saved.identity));
    state.stamp = saved.stamp ? unhex(saved.stamp) : null;
    for (const c of saved.convos || []) {
      // A message that was mid-send when the page closed didn't go
      for (const m of c.messages) if (m.mine && !["sent", "delivered", "failed"].includes(m.state)) { m.state = "failed"; m.error = "Didn't send"; }
      state.convos.set(c.addr, c);
    }
  } else {
    state.identity = await Identity.generate();
  }

  client = new BoothClient(state.identity, { displayName: state.name, announceStamp: state.stamp });
  client.addEventListener("message", (e) => onMessage(e.detail));
  client.addEventListener("peer", (e) => onPeer(e.detail));
  client.addEventListener("refused", () => toast("Someone sent you something too big for the booth to take"));
  client.addEventListener("status", (e) => {
    renderStatus();
    if (e.detail.connected && document.body.dataset.view !== "welcome") announce();
  });
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  client.connect(`${proto}//${location.host}/ws`).catch(() => renderStatus());

  if (saved) enterHome();
  else {
    show("welcome");
    $("name").focus({ preventScroll: true });
  }

  if (state.stamp) showMinting(0, true);
  else {
    state.stamp = await client.prepareStamp((n) => showMinting(n, false));
    showMinting(0, true);
    save();
  }
  if (document.body.dataset.view !== "welcome") announce();

  setInterval(announce, REANNOUNCE_MS);
  setInterval(() => { if (document.body.dataset.view !== "welcome") { renderHome(); if (state.open) renderChat(); } }, 30000);
}

start().catch((err) => {
  console.error(err);
  show("unsupported");
  $("unsupported").querySelector("p").textContent = `The booth couldn't start: ${err.message}`;
});
