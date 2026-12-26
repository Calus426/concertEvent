/* Bukit Jalil event schedule - vanilla JS, no build step.
 * All times are Malaysia time (UTC+8). Event times are stored as
 * "YYYY-MM-DDTHH:MM+08:00" strings and parsed as text, so the phone's
 * own timezone setting never changes what is shown. */
"use strict";

const WEEKDAYS = ["星期日", "星期一", "星期二", "星期三", "星期四", "星期五", "星期六"];
const CATEGORY_ZH = {
  concert: "演唱会", festival: "音乐节", football: "足球赛",
  sports: "体育赛事", exhibition: "展览", other: "活动",
};

/* ---------- time helpers (pure, unit-tested) ---------- */

function nowMYT(ms) {
  // "YYYY-MM-DDTHH:MM" in Malaysia time
  return new Date((ms ?? Date.now()) + 8 * 3600e3).toISOString().slice(0, 16);
}

function addDays(dateStr, n) {
  const d = new Date(dateStr + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

function weekday(dateStr) {
  return WEEKDAYS[new Date(dateStr + "T00:00:00Z").getUTCDay()];
}

function dateLabel(dateStr) {
  const [, m, d] = dateStr.split("-").map(Number);
  return `${m}月${d}日（${weekday(dateStr)}）`;
}

function period(h) {
  if (h < 5) return "凌晨";
  if (h < 12) return "上午";
  if (h < 13) return "中午";
  if (h < 18) return "下午";
  return "晚上";
}

/** "22:30" -> "晚上 10:30". baseDate/onDate add "次日" when the time is on a later day. */
function fmtTime(hhmm, onDate, baseDate) {
  const [h, m] = hhmm.split(":").map(Number);
  const h12 = h % 12 === 0 ? 12 : h % 12;
  const next = onDate && baseDate && onDate > baseDate ? "次日" : "";
  return `${next}${period(h)} ${h12}:${String(m).padStart(2, "0")}`;
}

function splitIso(iso) {
  return { date: iso.slice(0, 10), time: iso.slice(11, 16) };
}

/** Range like "晚上 10:30 – 11:30" or "晚上 11:00 – 次日凌晨 12:30". */
function fmtRange(startIso, endIso, baseDate) {
  const a = splitIso(startIso), b = splitIso(endIso);
  const left = fmtTime(a.time, a.date, baseDate);
  if (startIso.slice(0, 16) === endIso.slice(0, 16)) return left;
  let right = fmtTime(b.time, b.date, baseDate);
  const samePeriodAndDay = a.date === b.date &&
    period(Number(a.time.slice(0, 2))) === period(Number(b.time.slice(0, 2)));
  if (samePeriodAndDay) right = right.replace(/^\S+ /, "");
  return `${left} – ${right}`;
}

/** Split a time / range into the period words and the digits, for big displays:
 *  {per: "晚上 – 次日凌晨", digits: "11:00–12:30"} */
function timeParts(hhmm, onDate, baseDate) {
  const [h, m] = hhmm.split(":").map(Number);
  const next = onDate && baseDate && onDate > baseDate ? "次日" : "";
  return { per: next + period(h), digits: `${h % 12 === 0 ? 12 : h % 12}:${String(m).padStart(2, "0")}` };
}

function rangeParts(startIso, endIso, baseDate) {
  const a = splitIso(startIso), b = splitIso(endIso);
  const pa = timeParts(a.time, a.date, baseDate);
  if (startIso.slice(0, 16) === endIso.slice(0, 16)) return pa;
  const pb = timeParts(b.time, b.date, baseDate);
  return { per: pa.per === pb.per ? pa.per : `${pa.per} – ${pb.per}`, digits: `${pa.digits}–${pb.digits}` };
}

/** The moment after which an event is no longer worth showing. */
function hideAfter(ev) {
  const t = ev.pickup_end || ev.end_latest;
  return t ? t.slice(0, 16) : ev.date + "T23:59";
}

function crowdText(ev, venue) {
  let t;
  if (ev.expected_attendance) {
    const n = ev.expected_attendance;
    t = n >= 10000 ? `约 ${(n / 10000).toFixed(1).replace(/\.0$/, "")} 万人` : `约 ${n} 人`;
  } else {
    t = venue ? venue.crowd_label_zh : "人数暂未公布";
  }
  if (ev.sold_out) t += "，门票已售罄";
  return t;
}

function safeUrl(u) {
  try {
    const p = new URL(u);
    return p.protocol === "https:" || p.protocol === "http:" ? p.href : null;
  } catch { return null; }
}

/* ---------- DOM helpers (text only -> no XSS) ---------- */

function el(tag, attrs, ...children) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") n.className = v;
    else n.setAttribute(k, v);
  }
  for (const c of children.flat()) {
    if (c == null || c === false) continue;
    n.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return n;
}

/* Lucide icons (ISC licence), inlined so no CDN is needed. */
const ICONS = {
  clock: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
  logOut: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5"/><path d="M21 12H9"/>',
  car: '<path d="M19 17h2c.6 0 1-.4 1-1v-3c0-.9-.7-1.7-1.5-1.9C18.7 10.6 16 10 16 10s-1.3-1.4-2.2-2.3c-.5-.4-1.1-.7-1.8-.7H5c-.6 0-1.1.4-1.4.9l-1.4 2.9A3.7 3.7 0 0 0 2 12v4c0 .6.4 1 1 1h2"/><circle cx="7" cy="17" r="2"/><path d="M9 17h6"/><circle cx="17" cy="17" r="2"/>',
  mapPin: '<path d="M20 10c0 4.993-5.539 10.193-7.399 11.799a1 1 0 0 1-1.202 0C9.539 20.193 4 14.993 4 10a8 8 0 0 1 16 0"/><circle cx="12" cy="10" r="3"/>',
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
  calendar: '<rect width="18" height="18" x="3" y="4" rx="2"/><path d="M16 2v4"/><path d="M8 2v4"/><path d="M3 10h18"/><path d="M8 14h.01"/><path d="M12 14h.01"/><path d="M16 14h.01"/><path d="M8 18h.01"/><path d="M12 18h.01"/><path d="M16 18h.01"/>',
  refresh: '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>',
};

function icon(name, cls) {
  const span = document.createElement("span");
  span.className = `icon${cls ? " " + cls : ""}`;
  span.setAttribute("aria-hidden", "true");
  // Static, trusted markup from the table above - never event data.
  span.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICONS[name]}</svg>`;
  return span;
}

/* ---------- rendering ---------- */

const state = { day: "all", venue: "all", events: [], venues: {}, meta: {}, fromCache: false };

function venueShort(id) {
  const v = state.venues[id];
  return v ? v.short : id;
}

function section(cls, iconName, label, value, note, missing) {
  return el("div", { class: `sec ${cls}` },
    el("div", { class: "sec-label" }, icon(iconName), label),
    value ? el("div", { class: "sec-value" }, value) : el("div", { class: "sec-value na" }, missing),
    value && note && el("div", { class: "sec-note" }, note));
}

/** Small event poster; tap to see it full screen. Removed if it fails to load. */
function poster(ev) {
  const src = safeUrl(ev.image_url);
  if (!src || !src.startsWith("https://")) return null;
  const img = el("img", { src, alt: "", loading: "lazy", decoding: "async", referrerpolicy: "no-referrer" });
  const btn = el("button", { type: "button", class: "poster", "aria-label": "放大海报" }, img);
  img.addEventListener("error", () => btn.remove());
  btn.addEventListener("click", () => openViewer(src));
  return btn;
}

function openViewer(src) {
  const box = document.getElementById("viewer");
  const img = box.querySelector("img");
  img.src = src;
  box.hidden = false;
  document.body.classList.add("no-scroll");
  box.querySelector(".viewer-close").focus();
}

function closeViewer() {
  const box = document.getElementById("viewer");
  box.hidden = true;
  box.querySelector("img").removeAttribute("src");
  document.body.classList.remove("no-scroll");
}

function renderCard(ev, today) {
  const venue = state.venues[ev.venue_id];
  const cancelled = ev.status === "cancelled";
  const [, m, d] = ev.date.split("-").map(Number);
  const rel = ev.date === today ? "今天" : ev.date === addDays(today, 1) ? "明天" : null;
  const startHm = ev.start_time || ev.door_time;
  const official = ev.end_method === "official";

  return el("article", { class: `card${cancelled ? " cancelled" : ""}` },
    el("div", { class: "card-top" },
      el("div", { class: `date-block${rel === "今天" ? " is-today" : ""}` },
        el("span", { class: "db-month" }, `${m}月`),
        el("span", { class: "db-day" }, String(d).padStart(2, "0")),
        el("span", { class: "db-week" }, weekday(ev.date))),
      el("div", { class: "card-info" },
        el("div", { class: "card-meta" },
          el("span", {}, CATEGORY_ZH[ev.category] || "活动"),
          rel && el("span", { class: `pill${rel === "今天" ? " today" : ""}` }, rel),
          cancelled && el("span", { class: "pill bad" }, "已取消"),
          ev.status === "postponed" && el("span", { class: "pill warn" }, "已改期")),
        el("h3", { class: "card-name" }, ev.name_zh ? `${ev.name_zh}（${ev.name}）` : ev.name),
        el("p", { class: "card-venue" }, icon("mapPin"), venueShort(ev.venue_id)),
        el("p", { class: "card-crowd" }, icon("users"), crowdText(ev, venue)),
        ev.notes_zh && el("p", { class: "card-note" }, ev.notes_zh)),
      poster(ev)),
    !cancelled && el("div", { class: "card-times" },
      el("div", { class: "start" },
        el("div", { class: "sec-label" }, icon("clock"), ev.start_time ? "开场时间" : ev.door_time ? "入场时间" : "开场时间"),
        startHm ? el("div", { class: "start-value" }, fmtTime(startHm))
          : el("div", { class: "start-value na" }, "暂未公布")),
      section("end", "logOut", official ? "官方散场时间" : "预计散场时间",
        ev.end_earliest && fmtRange(ev.end_earliest, ev.end_latest, ev.date),
        official ? "主办方公布的时间" : "估算时间，实际可能有所变动", "暂无法估算"),
      section("pickup", "car", "建议载客时段",
        ev.pickup_start && fmtRange(ev.pickup_start, ev.pickup_end, ev.date), null, "暂无法估算")),
  );
}

function renderHeader(visible, today) {
  const [y, m, d] = today.split("-").map(Number);
  document.getElementById("today-date").textContent = `${y}年${m}月${d}日 ${weekday(today)}`;
  const title = document.getElementById("today-title");
  const sub = document.getElementById("today-sub");
  const todays = visible.filter(e => e.date === today && e.status !== "cancelled");
  if (todays.length) {
    title.textContent = `今天有 ${todays.length} 场活动`;
    sub.replaceChildren(...todays.map(ev => el("span", {},
      `${venueShort(ev.venue_id)}：`,
      ev.end_earliest ? `散场 ${fmtRange(ev.end_earliest, ev.end_latest, ev.date)}` : "散场时间暂无法估算")));
    return;
  }
  title.textContent = "今天暂无已知大型活动";
  const next = visible.find(e => e.date > today && e.status !== "cancelled");
  if (next) {
    const [, nm, nd] = next.date.split("-").map(Number);
    sub.replaceChildren(el("span", {},
      `下一场：${next.date === addDays(today, 1) ? "明天，" : ""}${nm}月${nd}日 ${weekday(next.date)}，${venueShort(next.venue_id)}`));
  } else {
    sub.replaceChildren();
  }
}

function renderUpdated() {
  const p = document.getElementById("updated");
  const last = state.meta.last_success;
  const text = el("span", {});
  if (!last) {
    text.textContent = "资料尚未更新";
  } else {
    const { date, time } = splitIso(last);
    const [, m, d] = date.split("-").map(Number);
    const ageDays = (new Date(nowMYT() + ":00Z") - new Date(last.slice(0, 16) + ":00Z")) / 864e5;
    text.textContent = `资料最后更新：${m}月${d}日 ${fmtTime(time)}` + (ageDays > 5 ? "（资料可能已过时）" : "");
    p.classList.toggle("stale", ageDays > 5);
  }
  p.replaceChildren(icon("refresh"), text);
}

function renderBanner() {
  const b = document.getElementById("banner");
  const msgs = [];
  if (state.events.some(e => e.demo)) msgs.push("目前显示的是示范资料，不是真实活动。");
  if (state.fromCache) msgs.push("目前没有网络，显示的是上次保存的资料。");
  b.hidden = !msgs.length;
  b.replaceChildren(...msgs.map(m => el("div", {}, m)));
}

function render() {
  const now = nowMYT();
  const today = now.slice(0, 10);
  const visible = state.events
    .filter(e => hideAfter(e) > now)
    .sort((a, b) => (a.date + (a.start_time || "99")).localeCompare(b.date + (b.start_time || "99")));

  renderHeader(visible, today);

  let list = visible;
  if (state.day === "today") list = list.filter(e => e.date === today);
  if (state.day === "tomorrow") list = list.filter(e => e.date === addDays(today, 1));
  if (state.venue !== "all") list = list.filter(e => e.venue_id === state.venue);

  document.getElementById("list").replaceChildren(...(list.length
    ? list.map(e => renderCard(e, today))
    : [el("p", { class: "empty" },
        state.day === "today" ? "今天暂无已知大型活动" :
        state.day === "tomorrow" ? "明天暂无已知大型活动" : "暂无已知活动")]));

  renderUpdated();
  renderBanner();
}

async function getJson(url) {
  const r = await fetch(url, { cache: "no-store" });
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  if (r.headers.get("x-sw-cache") === "1") state.fromCache = true;
  return r.json();
}

async function load() {
  try {
    const [events, venues, meta] = await Promise.all([
      getJson("data/events.json"), getJson("data/venues.json"),
      getJson("data/meta.json").catch(() => ({})),
    ]);
    state.events = Array.isArray(events) ? events : [];
    state.venues = Object.fromEntries((venues || []).map(v => [v.id, v]));
    state.meta = meta || {};
  } catch (err) {
    console.error(err);
    document.getElementById("list").replaceChildren(
      el("p", { class: "empty" }, "资料载入失败，请检查网络后重新打开。"));
    return;
  }
  render();
}

/** Hard reload: drop every cached copy, update the service worker, load fresh. */
async function hardReload() {
  const btn = document.getElementById("refresh-btn");
  btn.disabled = true;
  btn.lastChild.textContent = "刷新中…";
  try {
    if ("caches" in window) {
      const keys = await caches.keys();
      await Promise.all(keys.map(k => caches.delete(k)));
    }
    if ("serviceWorker" in navigator) {
      const regs = await navigator.serviceWorker.getRegistrations();
      await Promise.all(regs.map(r => r.update().catch(() => {})));
    }
  } finally {
    location.replace(location.pathname + "?r=" + Date.now());
  }
}

function setup() {
  document.getElementById("header-icon").replaceChildren(icon("car"));
  const refreshBtn = document.getElementById("refresh-btn");
  refreshBtn.replaceChildren(icon("refresh"), document.createTextNode("刷新"));
  refreshBtn.addEventListener("click", hardReload);
  document.getElementById("header-cal").replaceChildren(icon("calendar"));
  document.querySelectorAll(".day-filters button").forEach(btn => {
    btn.addEventListener("click", () => {
      state.day = btn.dataset.day;
      document.querySelectorAll(".day-filters button").forEach(b => {
        b.classList.toggle("active", b === btn);
        b.setAttribute("aria-pressed", String(b === btn));
      });
      render();
    });
  });
  const viewer = document.getElementById("viewer");
  viewer.addEventListener("click", closeViewer);
  document.addEventListener("keydown", e => { if (e.key === "Escape" && !viewer.hidden) closeViewer(); });
  document.getElementById("venue-select").addEventListener("change", e => {
    state.venue = e.target.value;
    render();
  });
}

if (typeof document !== "undefined") {
  setup();
  load();
  setInterval(render, 60e3);                  // keep "today" and hiding correct
  document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => navigator.serviceWorker.register("service-worker.js").catch(() => {}));
  }
}

if (typeof module !== "undefined") {
  module.exports = { nowMYT, addDays, dateLabel, fmtTime, fmtRange, timeParts, rangeParts,
    hideAfter, crowdText, safeUrl };
}
