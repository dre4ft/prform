"use strict";

const API = "/macrotrack";
const LIFT_API = "/lifttrack";
const FIT_API = "/fittrack";

/* ---------- helpers ---------- */

const $ = (sel) => document.querySelector(sel);

const pad = (n) => String(n).padStart(2, "0");
function fmtDate(d) { return `${pad(d.getDate())}-${pad(d.getMonth() + 1)}-${d.getFullYear()}`; }
function todayStr() { return fmtDate(new Date()); }
function parseDate(s) { const [dd, mm, yyyy] = s.split("-").map(Number); return new Date(yyyy, mm - 1, dd); }
function toInputDate(s) { const [dd, mm, yyyy] = s.split("-"); return `${yyyy}-${mm}-${dd}`; }
function fromInputDate(v) { const [yyyy, mm, dd] = v.split("-"); return `${dd}-${mm}-${yyyy}`; }
function parsePortion(p) {
  const n = parseFloat(String(p).replace(/[^\d.,]/g, "").replace(",", "."));
  return Number.isFinite(n) && n > 0 ? n / 100 : 1;
}
function round1(n) { return Math.round(n * 10) / 10; }
const fmtNum = (n) => (Number.isInteger(n) ? String(n) : String(round1(n)));

const state = { date: todayStr(), liftDate: todayStr(), fitDate: todayStr(), foods: [], meals: [], exercises: [], facilities: [], prs: [], entryFoodId: null, entryMealId: null, workoutSummary: null, dashRange: 28 };

const ICONS = {
  trash: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>',
  flame: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.072-2.143-.224-4.054 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.153.433-2.294 1-3a2.5 2.5 0 0 0 2.5 2.5z"/></svg>',
  plus: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>',
  download: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" x2="12" y1="15" y2="3"/></svg>',
  pencil: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/></svg>',
  dumbbell: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14.4 14.4 9.6 9.6"/><path d="M18.657 21.485a2 2 0 1 1-2.829-2.828l-1.767 1.768a2 2 0 1 1-2.829-2.829l6.364-6.364a2 2 0 1 1 2.829 2.829l-1.768 1.767a2 2 0 1 1 2.828 2.829z"/><path d="m21.5 21.5-1.4-1.4"/><path d="M3.9 3.9 2.5 2.5"/><path d="M6.404 12.768a2 2 0 1 1-2.829-2.829l1.768-1.767a2 2 0 1 1-2.828-2.829l2.828-2.828a2 2 0 1 1 2.829 2.828l1.767-1.768a2 2 0 1 1 2.829 2.829z"/></svg>',
  activity: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 12h-4l-3 9L9 3l-3 9H2"/></svg>',
  refresh: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="23 4 23 10 17 10"/><polyline points="1 20 1 14 7 14"/><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/></svg>',
  image: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect width="18" height="18" x="3" y="3" rx="2" ry="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"/></svg>',
};

function h(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") node.className = v;
    else if (k === "html") node.innerHTML = v;
    else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2).toLowerCase(), v);
    else node.setAttribute(k, v === true ? "" : v);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined) continue;
    node.append(child.nodeType ? child : document.createTextNode(child));
  }
  return node;
}

const SVG_NS = "http://www.w3.org/2000/svg";

function hsvg(tag, attrs = {}, ...children) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    node.setAttribute(k, v === true ? "" : v);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined) continue;
    node.append(child.nodeType ? child : document.createTextNode(child));
  }
  return node;
}

async function rawApi(base, path, options = {}) {
  const res = await fetch(base + path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = data && data.detail;
    const msg = Array.isArray(detail)
      ? detail.map((d) => d.msg).join("; ")
      : detail || `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return data;
}

const api = (path, options) => rawApi(API, path, options);
const liftApi = (path, options) => rawApi(LIFT_API, path, options);
const fitApi = (path, options) => rawApi(FIT_API, path, options);

function toast(msg, kind = "") {
  const node = $("#toast");
  node.textContent = msg;
  node.className = "show" + (kind ? " " + kind : "");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => { node.className = ""; }, 4000);
}

async function run(btn, fn) {
  if (btn.disabled) return;
  btn.disabled = true;
  try { await fn(); } catch (e) { toast(e.message, "error"); }
  finally { btn.disabled = false; }
}

/* ---------- navigation ---------- */

const featureSub = { macro: "today", lift: "workout" };
const SUBVIEW_FEATURE = {
  today: "macro", foods: "macro", meals: "macro", goals: "macro",
  workout: "lift", exercises: "lift", facilities: "lift", prs: "lift",
  "lift-goals": "lift",
};
const SUBVIEW_LOADERS = {
  today: loadToday, foods: loadFoods, meals: loadMeals, goals: loadGoals,
  workout: loadWorkout, exercises: loadExercises, facilities: loadFacilities,
  prs: loadPRs, "lift-goals": loadLiftGoals,
};

function showView(name) {
  for (const v of document.querySelectorAll(".view")) v.hidden = v.id !== "view-" + name;
  for (const b of document.querySelectorAll(".nav-item")) {
    if (b.dataset.view === name) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  }
  $("#brand-feature").textContent = name === "macro" ? "MacroTrack" : name === "lift" ? "LiftTrack" : name === "fit" ? "FitTrack" : name === "dashboard" ? "Dashboard" : "Coach";
  $("#main").focus({ preventScroll: true });
  if (name === "macro") showSubview(featureSub.macro);
  else if (name === "lift") showSubview(featureSub.lift);
  else if (name === "fit") loadFit();
  else if (name === "dashboard") loadDashboard();
  else if (name === "coach") scrollChat();
}

function showSubview(sub) {
  const feature = SUBVIEW_FEATURE[sub];
  featureSub[feature] = sub;
  for (const s of document.querySelectorAll(`#view-${feature} .subview`)) {
    s.hidden = s.id !== "subview-" + sub;
  }
  for (const b of document.querySelectorAll(`#view-${feature} .subnav button[data-subview]`)) {
    if (b.dataset.subview === sub) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  }
  SUBVIEW_LOADERS[sub]();
}

for (const b of document.querySelectorAll(".nav-item")) {
  b.addEventListener("click", () => showView(b.dataset.view));
}
for (const b of document.querySelectorAll(".subnav button[data-subview]")) {
  b.addEventListener("click", () => showSubview(b.dataset.subview));
}

/* ---------- today ---------- */

function setDate(dateStr) {
  state.date = dateStr;
  loadToday();
}

async function loadToday() {
  $("#topbar-date").textContent = state.date;
  $("#date-input").value = toInputDate(state.date);
  $("#entry-hour").value ||= String(new Date().getHours());
  try {
    const [summary, entries, foods, meals, draft] = await Promise.all([
      api(`/days/${state.date}/summary`),
      api(`/days/${state.date}`),
      api("/foods"),
      api("/meals"),
      api(`/draft?date=${state.date}`),
    ]);
    state.foods = foods;
    state.meals = meals;
    state.summary = summary;
    syncEntryFoodField();
    renderSummary(summary);
    renderEntries(entries);
    draftState = draft;
    renderDraft(draft);
  } catch (e) {
    toast(e.message, "error");
  }
}

function renderSummary(s) {
  const cards = [
    { label: "Calories", unit: "kcal", consumed: s.consumed.kcal, goal: s.goal.kcal, hero: true, icon: ICONS.flame },
    { label: "Protein", unit: "g", consumed: s.consumed.protein, goal: s.goal.protein, tone: "tone-protein" },
    { label: "Carbs", unit: "g", consumed: s.consumed.carbs, goal: s.goal.carbs, tone: "tone-carbs" },
    { label: "Fat", unit: "g", consumed: s.consumed.fat, goal: s.goal.fat, tone: "tone-fat" },
  ];
  $("#summary").replaceChildren(...cards.map((c) => {
    const left = round1(c.goal - c.consumed);
    const over = c.consumed > c.goal;
    const pct = c.goal > 0 ? Math.min(100, Math.round((c.consumed / c.goal) * 100)) : 0;
    return h("div", { class: "macro-card " + (c.hero ? "hero" : c.tone) },
      h("span", { class: "label", html: c.icon || "" }, c.label),
      h("p", { class: "macro-num" }, fmtNum(c.consumed), h("small", {}, " / " + fmtNum(c.goal))),
      h("div", { class: "bar" }, h("div", { class: "bar-fill" + (over ? " over" : ""), style: `width:${pct}%` })),
      h("p", { class: "remain" + (over ? " over" : "") },
        over ? `over by ${fmtNum(-left)} ${c.unit}` : `${fmtNum(left)} ${c.unit} left`)
    );
  }));
}

function groupByHour(entries) {
  const groups = new Map();
  for (const e of entries) {
    if (!groups.has(e.hour)) groups.set(e.hour, []);
    groups.get(e.hour).push(e);
  }
  return [...groups.entries()].sort((a, b) => a[0].localeCompare(b[0], undefined, { numeric: true }));
}

function hourTotals(items) {
  const t = { kcal: 0, fat: 0, protein: 0, carbs: 0 };
  for (const e of items) {
    t.kcal = round1(t.kcal + e.food.kcal);
    t.fat = round1(t.fat + e.food.fat);
    t.protein = round1(t.protein + e.food.protein);
    t.carbs = round1(t.carbs + e.food.carbs);
  }
  return t;
}

function renderEntries(entries) {
  $("#entries-empty").hidden = entries.length > 0;
  $("#entries-list").replaceChildren(...groupByHour(entries).map(([hour, items]) => {
    const t = hourTotals(items);
    return h("li", { class: "hour-group" },
      h("div", { class: "hour-head" },
        h("span", { class: "hour-chip" }, hour.padStart(2, "0") + ":00"),
        h("span", { class: "meta hour-totals" }, `${fmtNum(t.kcal)} kcal · P ${fmtNum(t.protein)} · C ${fmtNum(t.carbs)} · F ${fmtNum(t.fat)}`),
        h("button", {
          type: "button",
          class: "btn-download",
          "aria-label": `Share card for ${hour.padStart(2, "0")}:00`,
          onClick: () => openHourCard(hour, items),
        }, h("span", { html: ICONS.image }), "Card")
      ),
      h("ul", { class: "entry-sub" }, ...items.map((e) =>
        h("li", {},
          h("div", { class: "main" },
            h("strong", {}, e.food.name),
            h("span", { class: "meta" },
              `${e.portion_size} g · ${fmtNum(e.food.kcal)} kcal · P ${fmtNum(e.food.protein)} · C ${fmtNum(e.food.carbs)} · F ${fmtNum(e.food.fat)}`)),
          h("button", {
            class: "icon-btn destructive",
            "aria-label": `Delete ${e.food.name} entry`,
            onClick: () => deleteEntry(e.id),
          }, h("span", { html: ICONS.trash }))
        )
      ))
    );
  }));
}

async function deleteEntry(id) {
  if (!confirm("Remove this entry?")) return;
  try {
    await api(`/days/${state.date}/entries/${id}`, { method: "DELETE" });
    toast("Entry removed");
    await loadToday();
  } catch (e) {
    toast(e.message, "error");
  }
}

function entrySelection() {
  if (state.entryFoodId) {
    const food = state.foods.find((f) => f.id === state.entryFoodId);
    if (food) return { kind: "food", food };
  }
  if (state.entryMealId) {
    const meal = state.meals.find((m) => m.id === state.entryMealId);
    if (meal) return { kind: "meal", meal };
  }
  return null;
}

function syncEntryFoodField() {
  const sel = entrySelection();
  if (!sel) {
    state.entryFoodId = null;
    state.entryMealId = null;
    $("#entry-food").value = "";
  } else {
    $("#entry-food").value = sel.kind === "food" ? sel.food.name : (sel.meal.name || "Meal");
  }
  const none = state.foods.length === 0;
  $("#entry-submit").disabled = !sel;
  $("#entry-draft").disabled = !sel || sel.kind === "meal";
  $("#food-empty-note").hidden = !none;
  $("#entry-match").hidden = !(sel && sel.kind === "food");
  renderEntryMacros();
}

function mealMacros(meal, mult) {
  const t = { kcal: 0, fat: 0, protein: 0, carbs: 0 };
  for (const p of meal.foods) {
    const m = parsePortion(p.portion_size) * mult;
    t.kcal += p.food.kcal * m;
    t.fat += p.food.fat * m;
    t.protein += p.food.protein * m;
    t.carbs += p.food.carbs * m;
  }
  return t;
}

function renderEntryMacros() {
  const box = $("#entry-macros");
  if (!box) return;
  const sel = entrySelection();
  const portion = parseFloat($("#entry-portion").value);
  if (!sel || !Number.isFinite(portion) || portion <= 0) {
    box.hidden = true;
    return;
  }
  let t, label;
  if (sel.kind === "food") {
    const m = portion / 100;
    t = { kcal: sel.food.kcal * m, fat: sel.food.fat * m, protein: sel.food.protein * m, carbs: sel.food.carbs * m };
    label = `${fmtNum(portion)} g : `;
  } else {
    t = mealMacros(sel.meal, portion);
    label = `×${fmtNum(portion)} : `;
  }
  box.hidden = false;
  box.replaceChildren(
    h("span", { class: "draft-label" }, label),
    h("span", {}, `${fmtNum(round1(t.kcal))} kcal`),
    " · ",
    h("span", { class: "text-protein" }, `P ${fmtNum(round1(t.protein))}`),
    " · ",
    h("span", { class: "text-carbs" }, `C ${fmtNum(round1(t.carbs))}`),
    " · ",
    h("span", { class: "text-fat" }, `F ${fmtNum(round1(t.fat))}`),
  );
}

$("#entry-portion").addEventListener("input", renderEntryMacros);

/* ---------- entry match buttons (fill portion to complete the day) ---------- */

$("#entry-match").addEventListener("click", (ev) => {
  const btn = ev.target.closest("[data-match]");
  if (!btn) return;
  const sel = entrySelection();
  if (!sel || sel.kind !== "food") return;
  const key = btn.dataset.match;
  const goal = state.summary && state.summary.goal ? state.summary.goal[key] : 0;
  const consumed = state.summary && state.summary.consumed ? state.summary.consumed[key] : 0;
  const remaining = round1(goal - consumed);
  const per100 = sel.food[key];
  if (!per100) { toast(`This food has no ${key}`, "error"); return; }
  if (remaining <= 0) { toast(`${key} goal already reached`, "error"); return; }
  $("#entry-portion").value = round1(remaining / (per100 / 100));
  renderEntryMacros();
});

/* ---------- entry combobox (foods + meals search) ---------- */

let entryFoodActive = -1;
let entrySuggestionItems = [];

function entryMatches(query) {
  const q = query.trim().toLowerCase();
  const foods = state.foods
    .filter((f) => !q || f.name.toLowerCase().includes(q) || f.brand.toLowerCase().includes(q)
      || (f.description || "").toLowerCase().includes(q))
    .map((f) => ({
      kind: "food", id: f.id,
      name: f.name + (f.brand ? ` — ${f.brand}` : ""),
      meta: `${f.kcal} kcal/100g`,
      sort: f.name.toLowerCase(),
    }));
  const meals = state.meals
    .filter((m) => {
      const n = (m.name || "").toLowerCase();
      return !q || n.includes(q) || m.foods.some((p) => p.food.name.toLowerCase().includes(q));
    })
    .map((m) => ({
      kind: "meal", id: m.id,
      name: m.name || "Meal",
      meta: `${m.foods.length} food(s)`,
      sort: (m.name || "meal").toLowerCase(),
    }));
  return [...foods, ...meals].sort((a, b) => a.sort.localeCompare(b.sort));
}

function renderEntrySuggestions() {
  const list = $("#entry-food-listbox");
  if (!list) return;
  entrySuggestionItems = entryMatches($("#entry-food").value).slice(0, 20);
  entryFoodActive = -1;
  $("#entry-food").removeAttribute("aria-activedescendant");
  list.hidden = entrySuggestionItems.length === 0;
  $("#entry-food").setAttribute("aria-expanded", String(!list.hidden));
  list.replaceChildren(...entrySuggestionItems.map((it, i) => {
    const selected = it.kind === "food" ? it.id === state.entryFoodId : it.id === state.entryMealId;
    return h("li", {
      class: "combobox-option" + (it.kind === "meal" ? " meal" : ""),
      role: "option",
      id: "entry-opt-" + i,
      "aria-selected": String(selected),
      onMousedown: (ev) => { ev.preventDefault(); selectEntryItem(it); },
    },
      h("span", {}, it.name),
      h("span", { class: "cb-meta" }, it.meta));
  }));
}

function setEntryFoodActive(index) {
  const list = $("#entry-food-listbox");
  const opts = list ? [...list.children] : [];
  if (index < 0 || opts.length === 0) {
    entryFoodActive = -1;
    $("#entry-food").removeAttribute("aria-activedescendant");
    return;
  }
  entryFoodActive = ((index % opts.length) + opts.length) % opts.length;
  opts.forEach((o, i) => o.classList.toggle("active", i === entryFoodActive));
  $("#entry-food").setAttribute("aria-activedescendant", opts[entryFoodActive].id);
  opts[entryFoodActive].scrollIntoView({ block: "nearest" });
}

function closeFoodSuggestions() {
  const list = $("#entry-food-listbox");
  if (!list) return;
  list.hidden = true;
  $("#entry-food").setAttribute("aria-expanded", "false");
  setEntryFoodActive(-1);
}

function selectEntryItem(it) {
  const prevKind = state.entryFoodId ? "food" : state.entryMealId ? "meal" : null;
  state.entryFoodId = it.kind === "food" ? it.id : null;
  state.entryMealId = it.kind === "meal" ? it.id : null;
  $("#entry-food").value = it.name;
  if (prevKind !== it.kind) {
    $("#entry-portion").value = it.kind === "food" ? 100 : 1;
    $("#entry-portion").min = it.kind === "food" ? "1" : "0.1";
    $("#entry-portion-label").textContent = it.kind === "food" ? "Portion (g)" : "Portion (×)";
  }
  closeFoodSuggestions();
  syncEntryFoodField();
}

$("#entry-food").addEventListener("input", () => {
  state.entryFoodId = null;
  state.entryMealId = null;
  $("#entry-submit").disabled = true;
  $("#entry-draft").disabled = true;
  $("#entry-match").hidden = true;
  renderEntryMacros();
  renderEntrySuggestions();
});

$("#entry-food").addEventListener("focus", () => {
  if (entrySelection()) $("#entry-food").select();
  renderEntrySuggestions();
});

$("#entry-food").addEventListener("blur", closeFoodSuggestions);

$("#entry-food").addEventListener("keydown", (ev) => {
  const list = $("#entry-food-listbox");
  if (!list || list.hidden) return;
  if (ev.key === "ArrowDown") {
    ev.preventDefault();
    setEntryFoodActive(entryFoodActive < 0 ? 0 : entryFoodActive + 1);
  } else if (ev.key === "ArrowUp") {
    ev.preventDefault();
    setEntryFoodActive(entryFoodActive < 0 ? list.children.length - 1 : entryFoodActive - 1);
  } else if (ev.key === "Enter") {
    const it = entrySuggestionItems[entryFoodActive];
    if (it) {
      ev.preventDefault();
      selectEntryItem(it);
    }
  } else if (ev.key === "Escape") {
    closeFoodSuggestions();
  }
});

$("#entry-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const sel = entrySelection();
  if (!sel) { toast("Select a food or a meal", "error"); return; }
  const hour = $("#entry-hour").value;
  const portion = $("#entry-portion").value;
  run($("#entry-submit"), async () => {
    if (sel.kind === "food") {
      await api(`/days/${state.date}/entries?hour=${hour}`, {
        method: "POST",
        body: JSON.stringify({ food_id: sel.food.id, portion_size: portion }),
      });
      toast("Food logged");
    } else {
      await api(`/days/${state.date}/meals/${sel.meal.id}?hour=${hour}&portion=${encodeURIComponent(portion)}`, { method: "POST" });
      toast("Meal logged");
    }
    $("#entry-portion").value = sel.kind === "food" ? 100 : 1;
    await loadToday();
  });
});

$("#entry-draft").addEventListener("click", async () => {
  const sel = entrySelection();
  if (!sel || sel.kind !== "food") { toast("Select a food", "error"); return; }
  const food = sel.food;
  await run($("#entry-draft"), async () => {
    await api("/draft", { method: "POST", body: JSON.stringify({
      name: food.name,
      kcal: food.kcal,
      fat: food.fat,
      protein: food.protein,
      carbs: food.carbs,
      portion_size: $("#entry-portion").value,
    }) });
    toast("Saved to draft");
    $("#entry-portion").value = 100;
    await loadToday();
  });
});

$("#quick-toggle").addEventListener("click", () => {
  const form = $("#quick-form");
  const show = form.hidden;
  form.hidden = !show;
  $("#quick-toggle").setAttribute("aria-expanded", String(show));
});

function quickBody() {
  return {
    name: $("#qa-name").value,
    kcal: Number($("#qa-kcal").value),
    fat: Number($("#qa-fat").value),
    protein: Number($("#qa-protein").value),
    carbs: Number($("#qa-carbs").value),
    portion_size: $("#qa-portion").value,
  };
}

$("#quick-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const body = quickBody();
  const hour = String(new Date().getHours());
  run($("#quick-submit"), async () => {
    if (draftEditingId) {
      await api(`/draft/${draftEditingId}`, { method: "PUT", body: JSON.stringify(body) });
      toast("Draft item updated");
      endDraftEdit();
    } else {
      await api(`/days/${state.date}/quick-add?hour=${hour}`, { method: "POST", body: JSON.stringify(body) });
      toast("Logged");
    }
    ev.target.reset();
    $("#quick-form").hidden = true;
    $("#quick-toggle").setAttribute("aria-expanded", "false");
    await loadToday();
  });
});

$("#qa-draft").addEventListener("click", async () => {
  const body = quickBody();
  if (!body.name.trim()) { toast("Enter a name", "error"); return; }
  await run($("#qa-draft"), async () => {
    await api("/draft", { method: "POST", body: JSON.stringify(body) });
    toast("Saved to draft");
    $("#quick-form").reset();
    await loadToday();
  });
});

/* ---------- describe (AI nutrition estimation) ---------- */

function showAIProposal(container, data, onAccept) {
  container.hidden = false;
  container.replaceChildren(
    h("div", { class: "proposal-body" },
      h("strong", {}, `AI proposal: ${data.name}`),
      h("span", { class: "meta" },
        `${fmtNum(data.kcal)} kcal · P ${fmtNum(data.protein)} · C ${fmtNum(data.carbs)} · F ${fmtNum(data.fat)} (per 100g)`)),
    h("button", {
      type: "button",
      class: "btn btn-primary",
      onClick: () => { container.hidden = true; onAccept(); },
    }, "Use"),
    h("button", {
      type: "button",
      class: "btn btn-ghost",
      onClick: () => { container.hidden = true; },
    }, "Discard")
  );
}

$("#qa-describe-btn").addEventListener("click", async () => {
  const text = $("#qa-describe").value.trim();
  if (!text) { toast("Describe the food first", "error"); return; }
  await run($("#qa-describe-btn"), async () => {
    const data = await api("/describe", { method: "POST", body: JSON.stringify({ description: text }) });
    showAIProposal($("#qa-proposal"), data, () => {
      $("#qa-name").value = data.name;
      $("#qa-kcal").value = data.kcal;
      $("#qa-fat").value = data.fat;
      $("#qa-protein").value = data.protein;
      $("#qa-carbs").value = data.carbs;
      toast("Proposal applied — review it, then log or save to draft");
    });
  });
});

$("#describe-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const text = $("#fd-describe").value.trim();
  if (!text) { toast("Describe the food first", "error"); return; }
  run($("#fd-describe-btn"), async () => {
    const data = await api("/describe", { method: "POST", body: JSON.stringify({ description: text }) });
    showAIProposal($("#fd-proposal"), data, () => {
      $("#fd-name").value = data.name;
      $("#fd-kcal").value = data.kcal;
      $("#fd-fat").value = data.fat;
      $("#fd-protein").value = data.protein;
      $("#fd-carbs").value = data.carbs;
      $("#describe-result-form").hidden = false;
      toast("Proposal applied — review it, then create the food");
    });
  });
});

$("#describe-result-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const body = {
    name: $("#fd-name").value,
    brand: $("#fd-brand").value,
    kcal: Number($("#fd-kcal").value),
    fat: Number($("#fd-fat").value),
    protein: Number($("#fd-protein").value),
    carbs: Number($("#fd-carbs").value),
  };
  run($("#fd-submit"), async () => {
    await api("/foods", { method: "POST", body: JSON.stringify(body) });
    toast("Food created");
    ev.target.reset();
    $("#describe-result-form").hidden = true;
    await loadFoods();
  });
});

/* ---------- draft ---------- */

let draftState = null;
let draftEditingId = null;

function renderDraft(d) {
  const items = d.items;
  $("#draft-empty").hidden = items.length > 0;
  $("#draft-list").replaceChildren(...items.map((i) => {
    const m = parsePortion(i.portion_size);
    return h("li", {},
      h("div", { class: "main" },
        h("strong", {}, i.name),
        h("span", { class: "meta" },
          `${i.portion_size} g · ${fmtNum(round1(i.kcal * m))} kcal · P ${fmtNum(round1(i.protein * m))} · C ${fmtNum(round1(i.carbs * m))} · F ${fmtNum(round1(i.fat * m))}`)),
      h("button", {
        class: "icon-btn",
        "aria-label": `Edit draft item ${i.name}`,
        onClick: () => startEditDraft(i.id),
      }, h("span", { html: ICONS.pencil })),
      h("button", {
        class: "icon-btn destructive",
        "aria-label": `Delete draft item ${i.name}`,
        onClick: () => deleteDraftItem(i.id, i.name),
      }, h("span", { html: ICONS.trash }))
    );
  }));
  const totals = $("#draft-totals");
  totals.hidden = items.length === 0;
  totals.replaceChildren(
    h("span", { class: "draft-label" }, "Total: "),
    h("span", {}, `${fmtNum(d.totals.kcal)} kcal`),
    " · ",
    h("span", { class: "text-protein" }, `P ${fmtNum(d.totals.protein)}`),
    " · ",
    h("span", { class: "text-carbs" }, `C ${fmtNum(d.totals.carbs)}`),
    " · ",
    h("span", { class: "text-fat" }, `F ${fmtNum(d.totals.fat)}`),
  );
  const remaining = $("#draft-remaining");
  remaining.hidden = items.length === 0;
  const rem = d.remaining;
  const span = (label, value, unit, tone) =>
    h("span", { class: value < 0 ? "over" : tone },
      `${label} ${fmtNum(Math.abs(value))} ${unit}${value < 0 ? " over" : " left"}`);
  remaining.replaceChildren(
    h("span", { class: "draft-label" }, `If logged on ${state.date}: `),
    span("", rem.kcal, "kcal", ""),
    " · ",
    span("P", rem.protein, "g", "text-protein"),
    " · ",
    span("C", rem.carbs, "g", "text-carbs"),
    " · ",
    span("F", rem.fat, "g", "text-fat"),
  );
  const commit = $("#draft-commit");
  commit.disabled = items.length === 0;
  commit.textContent = items.length > 0 ? `Log to ${state.date}` : "Log draft";
}

function startEditDraft(id) {
  const item = ((draftState && draftState.items) || []).find((i) => i.id === id);
  if (!item) return;
  draftEditingId = id;
  $("#qa-name").value = item.name;
  $("#qa-portion").value = item.portion_size || "100";
  $("#qa-kcal").value = item.kcal;
  $("#qa-fat").value = item.fat;
  $("#qa-protein").value = item.protein;
  $("#qa-carbs").value = item.carbs;
  const form = $("#quick-form");
  form.hidden = false;
  $("#quick-toggle").setAttribute("aria-expanded", "true");
  $("#quick-submit").textContent = "Save draft item";
  $("#qa-draft-cancel").hidden = false;
  form.scrollIntoView({ behavior: "smooth", block: "start" });
}

function endDraftEdit() {
  draftEditingId = null;
  $("#quick-submit").textContent = "Log";
  $("#qa-draft-cancel").hidden = true;
}

$("#qa-draft-cancel").addEventListener("click", () => {
  endDraftEdit();
  $("#quick-form").reset();
});

async function deleteDraftItem(id, name) {
  if (!confirm(`Remove "${name}" from the draft?`)) return;
  try {
    await api(`/draft/${id}`, { method: "DELETE" });
    toast("Draft item removed");
    await loadToday();
  } catch (e) {
    toast(e.message, "error");
  }
}

$("#draft-commit").addEventListener("click", async () => {
  await run($("#draft-commit"), async () => {
    const entries = await api("/draft/commit", {
      method: "POST",
      body: JSON.stringify({ date: state.date, hour: String(new Date().getHours()) }),
    });
    toast(`${entries.length} food(s) logged to ${state.date}`);
    await loadToday();
  });
});

$("#prev-day").addEventListener("click", () => {
  const d = parseDate(state.date); d.setDate(d.getDate() - 1);
  setDate(fmtDate(d));
});
$("#next-day").addEventListener("click", () => {
  const d = parseDate(state.date); d.setDate(d.getDate() + 1);
  setDate(fmtDate(d));
});
$("#date-input").addEventListener("change", (ev) => {
  if (ev.target.value) setDate(fromInputDate(ev.target.value));
});

/* ---------- foods ---------- */

async function loadFoods() {
  try {
    const foods = await api("/foods");
    state.foods = foods;
    syncEntryFoodField();
    renderFoods("");
  } catch (e) {
    toast(e.message, "error");
  }
}

function renderFoods(query = "") {
  const q = query.trim().toLowerCase();
  const foods = state.foods.filter((f) =>
    !q || f.name.toLowerCase().includes(q) || f.brand.toLowerCase().includes(q)
    || (f.description || "").toLowerCase().includes(q));
  $("#foods-empty").hidden = foods.length > 0;
  $("#foods-list").replaceChildren(...foods
    .slice().sort((a, b) => a.name.localeCompare(b.name))
    .map((f) => h("li", {},
      h("div", { class: "main" },
        h("strong", {}, f.name + (f.brand ? ` — ${f.brand}` : "")),
        h("span", { class: "meta" },
          `${f.kcal} kcal · P ${f.protein} · C ${f.carbs} · F ${f.fat} (per 100g)`
          + (f.description ? ` · ${f.description}` : ""))),
      h("button", {
        class: "icon-btn",
        "aria-label": `Edit food ${f.name}`,
        onClick: () => startEditFood(f.id),
      }, h("span", { html: ICONS.pencil })),
      h("button", {
        class: "icon-btn destructive",
        "aria-label": `Delete food ${f.name}`,
        onClick: () => deleteFood(f.id, f.name),
      }, h("span", { html: ICONS.trash }))
    )));
}

$("#foods-search").addEventListener("input", (ev) => renderFoods(ev.target.value));

async function deleteFood(id, name) {
  if (!confirm(`Delete food "${name}"?`)) return;
  try {
    await api(`/foods/${id}`, { method: "DELETE" });
    toast("Food deleted");
    await loadFoods();
  } catch (e) {
    toast(e.message, "error");
  }
}

let editingFoodId = null;

function startEditFood(id) {
  const f = state.foods.find((x) => x.id === id);
  if (!f) return;
  editingFoodId = id;
  $("#food-name").value = f.name;
  $("#food-brand").value = f.brand;
  $("#food-description").value = f.description || "";
  $("#food-kcal").value = f.kcal;
  $("#food-fat").value = f.fat;
  $("#food-protein").value = f.protein;
  $("#food-carbs").value = f.carbs;
  $("#food-submit").textContent = "Save changes";
  $("#food-cancel").hidden = false;
  $("#food-form").scrollIntoView({ behavior: "smooth", block: "start" });
}

function resetFoodForm() {
  editingFoodId = null;
  $("#food-form").reset();
  $("#food-submit").textContent = "Create food";
  $("#food-cancel").hidden = true;
}

function showAddTab(name) {
  for (const p of document.querySelectorAll(".addtab-panel")) {
    p.hidden = p.id !== "addtab-" + name;
  }
  for (const b of document.querySelectorAll("[data-addtab]")) {
    if (b.dataset.addtab === name) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  }
}

for (const b of document.querySelectorAll("[data-addtab]")) {
  b.addEventListener("click", () => showAddTab(b.dataset.addtab));
}


$("#food-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const body = {
    name: $("#food-name").value,
    brand: $("#food-brand").value,
    description: $("#food-description").value.trim(),
    kcal: Number($("#food-kcal").value),
    fat: Number($("#food-fat").value),
    protein: Number($("#food-protein").value),
    carbs: Number($("#food-carbs").value),
  };
  run($("#food-submit"), async () => {
    if (editingFoodId) {
      await api(`/foods/${editingFoodId}`, { method: "PUT", body: JSON.stringify(body) });
      toast("Food updated");
    } else {
      await api("/foods", { method: "POST", body: JSON.stringify(body) });
      toast("Food created");
    }
    resetFoodForm();
    await loadFoods();
  });
});

$("#food-cancel").addEventListener("click", resetFoodForm);

$("#barcode-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const code = $("#food-barcode").value.trim();
  if (!code) { toast("Enter a barcode", "error"); return; }
  run($("#barcode-add"), async () => {
    const food = await api("/foods/barcode", { method: "POST", body: JSON.stringify({ code }) });
    toast(`Added "${food.name}" from barcode`);
    $("#food-barcode").value = "";
    await loadFoods();
  });
});

function renderOffResults(items) {
  const list = $("#off-results");
  $("#off-results-empty").hidden = items.length > 0;
  list.replaceChildren(...items.map((p) =>
    h("li", {},
      h("div", { class: "main" },
        h("strong", {}, p.name + (p.brand ? ` — ${p.brand}` : ""),
          p.source === "offline" ? h("span", { class: "off-badge" }, "offline") : null),
        h("span", { class: "meta" }, `${p.kcal} kcal · P ${p.protein} · C ${p.carbs} · F ${p.fat} (per 100g)`)),
      h("button", {
        class: "btn-download",
        "aria-label": `Add ${p.name} to the database`,
        onClick: () => addOffProduct(p),
      }, h("span", { html: ICONS.plus }), "Add")
    )
  ));
}

async function addOffProduct(p) {
  try {
    const food = await api("/foods/barcode", { method: "POST", body: JSON.stringify({ code: p.code }) });
    toast(`Added "${food.name}"`);
    await loadFoods();
  } catch (e) {
    toast(e.message, "error");
  }
}

$("#off-search-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const query = $("#off-search-input").value.trim();
  if (!query) return;
  run($("#off-search-btn"), async () => {
    const results = await api(`/foods/search-products?query=${encodeURIComponent(query)}`);
    renderOffResults(results);
  });
});

$("#barcode-photo").addEventListener("click", () => $("#barcode-image").click());

$("#barcode-image").addEventListener("change", async (ev) => {
  const file = ev.target.files[0];
  ev.target.value = "";
  if (!file) return;
  const body = new FormData();
  body.append("image", file);
  try {
    const res = await fetch(API + "/foods/barcode/image", { method: "POST", body: body });
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error((data && data.detail) || `Failed (${res.status})`);
    toast(`Added "${data.name}" from photo`);
    await loadFoods();
  } catch (e) {
    toast(e.message, "error");
  }
});

/* ---------- meals ---------- */

function mealRow(foodId, portion) {
  const row = h("div", { class: "meal-row" },
    h("select", { class: "meal-food", "aria-label": "Food" },
      ...state.foods.slice().sort((a, b) => a.name.localeCompare(b.name))
        .map((f) => h("option", { value: f.id }, `${f.name} (${f.kcal} kcal/100g)`))),
    h("input", { class: "meal-portion", type: "number", inputmode: "numeric", min: "1", value: portion || "100", "aria-label": "Portion in grams", required: true }),
    h("button", {
      type: "button",
      class: "icon-btn destructive",
      "aria-label": "Remove this food from the meal",
      onClick: () => row.remove(),
    }, h("span", { html: ICONS.trash }))
  );
  if (foodId) row.querySelector(".meal-food").value = foodId;
  return row;
}

async function loadMeals() {
  try {
    const [meals, foods] = await Promise.all([api("/meals"), api("/foods")]);
    state.foods = foods;
    state.meals = meals;
    if ($("#meal-rows").children.length === 0) $("#meal-rows").append(mealRow());
    renderMeals(meals);
  } catch (e) {
    toast(e.message, "error");
  }
}

function mealTotals(meal) {
  const t = { kcal: 0, fat: 0, protein: 0, carbs: 0 };
  for (const p of meal.foods) {
    const m = parsePortion(p.portion_size);
    t.kcal += Math.round(p.food.kcal * m);
    t.fat += Math.round(p.food.fat * m);
    t.protein += Math.round(p.food.protein * m);
    t.carbs += Math.round(p.food.carbs * m);
  }
  return t;
}

function renderMeals(meals) {
  $("#meals-empty").hidden = meals.length > 0;
  $("#meals-list").replaceChildren(...meals.map((m) => {
    const totals = mealTotals(m);
    const content = m.foods.map((p) => `${p.food.name} ${p.portion_size} g`).join(" + ");
    const title = m.name || content;
    const label = m.name || "Meal";
    return h("li", {},
      h("div", { class: "main" },
        h("strong", {}, title),
        h("span", { class: "meta" },
          m.name ? `${content} · P ${totals.protein} · C ${totals.carbs} · F ${totals.fat}`
                  : `P ${totals.protein} · C ${totals.carbs} · F ${totals.fat}`)),
      h("span", { class: "meal-totals" }, `${totals.kcal} kcal`),
      h("button", {
        class: "btn btn-ghost",
        onClick: () => logMeal(m.id),
      }, "Log to " + state.date),
      h("button", {
        class: "icon-btn",
        "aria-label": `Edit meal ${label}`,
        onClick: () => startEditMeal(m.id),
      }, h("span", { html: ICONS.pencil })),
      h("button", {
        class: "icon-btn destructive",
        "aria-label": `Delete meal ${label}`,
        onClick: () => deleteMeal(m.id, label),
      }, h("span", { html: ICONS.trash }))
    );
  }));
}

async function logMeal(id) {
  try {
    await api(`/days/${state.date}/meals/${id}`, { method: "POST" });
    toast(`Meal logged to ${state.date}`);
  } catch (e) {
    toast(e.message, "error");
  }
}

async function deleteMeal(id, content) {
  if (!confirm(`Delete meal "${content}"?`)) return;
  try {
    await api(`/meals/${id}`, { method: "DELETE" });
    toast("Meal deleted");
    await loadMeals();
  } catch (e) {
    toast(e.message, "error");
  }
}

$("#meal-add-row").addEventListener("click", () => $("#meal-rows").append(mealRow()));

let editingMealId = null;

function startEditMeal(id) {
  const m = state.meals.find((x) => x.id === id);
  if (!m) return;
  editingMealId = id;
  $("#meal-name").value = m.name || "";
  $("#meal-rows").replaceChildren(...m.foods.map((p) => mealRow(p.food.id, p.portion_size)));
  $("#meal-submit").textContent = "Save changes";
  $("#meal-cancel").hidden = false;
  $("#meal-form").scrollIntoView({ behavior: "smooth", block: "start" });
}

function resetMealForm() {
  editingMealId = null;
  $("#meal-name").value = "";
  $("#meal-rows").replaceChildren(mealRow());
  $("#meal-submit").textContent = "Save meal";
  $("#meal-cancel").hidden = true;
}

$("#meal-cancel").addEventListener("click", resetMealForm);

$("#meal-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const foods = [...document.querySelectorAll("#meal-rows .meal-row")].map((row) => ({
    food_id: row.querySelector(".meal-food").value,
    portion_size: row.querySelector(".meal-portion").value,
  }));
  if (foods.length === 0) { toast("Add at least one food", "error"); return; }
  const body = { name: $("#meal-name").value.trim(), foods };
  run($("#meal-submit"), async () => {
    if (editingMealId) {
      await api(`/meals/${editingMealId}`, { method: "PUT", body: JSON.stringify(body) });
      toast("Meal updated");
    } else {
      await api("/meals", { method: "POST", body: JSON.stringify(body) });
      toast("Meal saved");
    }
    resetMealForm();
    await loadMeals();
  });
});

/* ---------- goals ---------- */

async function loadGoals() {
  try {
    const g = await api("/goals");
    $("#goal-kcal").value = g.kcal;
    $("#goal-fat").value = g.fat;
    $("#goal-protein").value = g.protein;
    $("#goal-carbs").value = g.carbs;
  } catch (e) {
    toast(e.message, "error");
  }
}

$("#goals-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const body = {
    kcal: Number($("#goal-kcal").value),
    fat: Number($("#goal-fat").value),
    protein: Number($("#goal-protein").value),
    carbs: Number($("#goal-carbs").value),
  };
  run($("#goals-submit"), async () => {
    await api("/goals", { method: "PUT", body: JSON.stringify(body) });
    toast("Goals saved");
  });
});

/* ---------- coach ---------- */

const chatFiles = [];
let chatBusy = false;
let checkinActive = false;

async function activateCheckinUI(bannerText) {
  checkinActive = true;
  $("#checkin-start").hidden = true;
  $("#checkin-init").hidden = true;
  $("#checkin-end").hidden = false;
  $("#checkin-banner").textContent = bannerText;
  $("#checkin-banner").hidden = false;
}

$("#checkin-start")?.addEventListener("click", async () => {
  await run($("#checkin-start"), async () => {
    const res = await fetch("/checkin/start", { method: "POST" });
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error((data && data.detail) || `Check-in failed (${res.status})`);
    const p = data.context && data.context.checkin_context
      ? data.context.checkin_context.period : null;
    await activateCheckinUI(p
      ? `Check-in in progress — period ${p.start_date} → ${p.end_date}`
      : "Check-in in progress");
    appendChat("agent", data.answer || "(no answer)", { tools: data.tool_calls });
    if (data.form) renderCheckinForm(data.form);
  });
});

$("#checkin-init")?.addEventListener("click", async () => {
  await run($("#checkin-init"), async () => {
    const res = await fetch("/checkin/init", { method: "POST" });
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error((data && data.detail) || `Initialization failed (${res.status})`);
    if (data.reset_required) {
      if (!confirm(data.message + "\n\nProceed with the full reset? The current cycle is archived, nothing is deleted.")) return;
      const fd = new FormData();
      fd.append("confirm", "true");
      const res2 = await fetch("/checkin/reset", { method: "POST", body: fd });
      const data2 = await res2.json().catch(() => null);
      if (!res2.ok) throw new Error((data2 && data2.detail) || `Reset failed (${res2.status})`);
      await activateCheckinUI("Coaching initialization in progress");
      appendChat("agent", data2.answer || "(no answer)", { tools: data2.tool_calls });
      if (data2.form) renderCheckinForm(data2.form);
      return;
    }
    await activateCheckinUI("Coaching initialization in progress");
    appendChat("agent", data.answer || "(no answer)", { tools: data.tool_calls });
    if (data.form) renderCheckinForm(data.form);
  });
});

$("#checkin-end")?.addEventListener("click", () => {
  checkinActive = false;
  $("#checkin-start").hidden = false;
  $("#checkin-init").hidden = false;
  $("#checkin-end").hidden = true;
  $("#checkin-banner").hidden = true;
  appendChat("agent", "Session ended. I'm still here for daily follow-up.");
});

/* ---------- dynamic check-in forms (agent-generated, declarative only) ---------- */

function renderCheckinForm(def) {
  const progress = h("span", {
    class: "ckf-progress",
    title: "Required answers",
  }, "0/0");
  const box = h("div", { class: "checkin-form" },
    h("div", { class: "ckf-head" },
      h("h4", {}, def.title || "Form"),
      progress),
    def.description ? h("p", { class: "form-desc" }, def.description) : null,
    h("ol", { class: "ckf-questions" },
      ...(def.questions || []).map((q, i) => formQuestion(q, i))),
    h("button", {
      type: "button",
      class: "btn btn-primary ckf-submit",
      disabled: true,
      onClick: () => submitCheckinForm(def),
    }, "Send answers"));
  box.addEventListener("input", () => updateFormProgress(box, def));
  box.addEventListener("change", () => updateFormProgress(box, def));
  $("#chat-messages").append(h("li", {}, h("div", { class: "chat-msg agent form-msg" }, box)));
  updateFormProgress(box, def);
  scrollChat();
}

function formQuestion(q, index) {
  const name = "ckf-" + q.id;
  const num = h("span", { class: "ckf-qnum", "aria-hidden": "true" }, String(index + 1));
  const label = h("label", {}, q.question);
  if (q.required) label.append(h("span", { class: "ckf-req" }, "required"));
  const wrap = h("li", { class: "form-q" },
    h("div", { class: "ckf-qhead" }, num, label));
  if (q.type === "yes_no" || q.type === "multiple_choice" || q.type === "rating") {
    const options = q.type === "yes_no" ? ["Yes", "No"] : (q.options || []);
    wrap.append(h("div", { class: "ckf-opts" }, ...options.map((o) =>
      h("label", { class: "form-opt" },
        h("input", { type: "radio", name, value: o }),
        h("span", { class: "ckf-pill" }, h("span", { class: "ckf-dot" }), " " + o)))));
  } else if (q.type === "multi_select") {
    wrap.append(h("div", { class: "ckf-opts" }, ...(q.options || []).map((o) =>
      h("label", { class: "form-opt" },
        h("input", { type: "checkbox", name, value: o }),
        h("span", { class: "ckf-pill" }, h("span", { class: "ckf-dot" }), " " + o)))));
  } else if (q.type === "text_input") {
    wrap.append(h("input", { id: name, type: "text", placeholder: q.placeholder || "" }));
  } else if (q.type === "numeric") {
    wrap.append(h("input", { id: name, type: "number", inputmode: "numeric" }));
  } else if (q.type === "date") {
    wrap.append(h("input", { id: name, type: "date" }));
  }
  return wrap;
}

function collectQuestionValue(q) {
  const name = "ckf-" + q.id;
  if (q.type === "multi_select") {
    return [...document.querySelectorAll(`input[name="${name}"]:checked`)]
      .map((i) => i.value);
  }
  if (q.type === "yes_no" || q.type === "multiple_choice" || q.type === "rating") {
    const checked = document.querySelector(`input[name="${name}"]:checked`);
    return checked ? checked.value : null;
  }
  const el = document.getElementById(name);
  return el ? (el.value || null) : null;
}

function isEmptyAnswer(v) {
  return v === null || v === "" || (Array.isArray(v) && v.length === 0);
}

function updateFormProgress(box, def) {
  const questions = def.questions || [];
  const required = questions.filter((q) => q.required);
  const answered = required.filter((q) => !isEmptyAnswer(collectQuestionValue(q))).length;
  const progress = box.querySelector(".ckf-progress");
  const submit = box.querySelector(".ckf-submit");
  if (!progress || !submit) return;
  progress.textContent = `${answered}/${required.length}`;
  progress.classList.toggle("complete", answered === required.length);
  progress.hidden = required.length === 0;
  submit.disabled = answered < required.length;
  box.querySelectorAll(".form-q").forEach((li, i) => {
    const q = questions[i];
    if (!q) return;
    const empty = isEmptyAnswer(collectQuestionValue(q));
    li.querySelector(".ckf-qnum").classList.toggle("done", !empty);
  });
}

function markQuestionInvalid(q, invalid) {
  const name = "ckf-" + q.id;
  const input = document.getElementById(name)
    || document.querySelector(`input[name="${name}"]`);
  if (!input) return;
  const li = input.closest(".form-q");
  if (li) li.classList.toggle("invalid", invalid);
  const err = li && li.querySelector(".ckf-error");
  if (err) err.hidden = !invalid;
}

function collectFormAnswers(def) {
  const answers = {};
  let invalid = false;
  for (const q of def.questions || []) {
    const v = collectQuestionValue(q);
    answers[q.id] = v;
    if (q.required && isEmptyAnswer(v)) {
      markQuestionInvalid(q, true);
      invalid = true;
    } else {
      markQuestionInvalid(q, false);
    }
  }
  return invalid ? null : answers;
}

async function submitCheckinForm(def) {
  const answers = collectFormAnswers(def);
  if (!answers) return;
  const formBox = document.querySelector(".checkin-form");
  const submit = formBox && formBox.querySelector(".ckf-submit");
  if (submit) submit.disabled = true;
  const res = await fetch("/checkin/form-answer", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ form_id: def.form_id, answers }),
  });
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    if (submit) submit.disabled = false;
    toast((data && data.detail) || `Failed (${res.status})`, "error");
    return;
  }
  if (formBox) {
    formBox.closest("li").replaceWith(
      h("li", {}, h("div", { class: "chat-msg user" }, "Answers sent")));
  }
  appendChat("agent", data.answer || "(no answer)", { tools: data.tool_calls });
  if (data.form) renderCheckinForm(data.form);
}

function scrollChat() {
  const list = $("#chat-messages");
  list.scrollTop = list.scrollHeight;
}

function renderAnswer(text) {
  return DOMPurify.sanitize(marked.parse(text));
}

function thumbnails(files) {
  return h("span", { class: "attached" },
    ...files.map((f) => h("img", { src: URL.createObjectURL(f), alt: f.name })));
}

function appendChat(role, text, opts = {}) {
  const list = $("#chat-messages");
  const bubble = h("div", { class: "chat-msg " + role });
  if (opts.thinking) {
    bubble.append(h("span", { class: "thinking" }, h("span"), h("span"), h("span")));
  } else {
    if (text) bubble.append(h("span", { html: renderAnswer(text) }));
    if (opts.images && opts.images.length) bubble.append(thumbnails(opts.images));
    if (opts.tools && opts.tools.length) {
      bubble.append(h("span", { class: "tools" }, "tools: " + opts.tools.join(" → ")));
    }
  }
  list.append(h("li", {}, bubble));
  scrollChat();
  return bubble;
}

function renderChatPreview() {
  const box = $("#chat-preview");
  box.replaceChildren(...chatFiles.map((file, i) => {
    const item = h("div", { class: "preview-item" },
      h("img", { src: URL.createObjectURL(file), alt: file.name }),
      h("button", {
        type: "button",
        "aria-label": `Remove ${file.name}`,
        onClick: () => { chatFiles.splice(i, 1); renderChatPreview(); },
      }, "×")
    );
    return item;
  }));
}

$("#chat-attach").addEventListener("click", () => $("#chat-images").click());

$("#chat-images").addEventListener("change", (ev) => {
  for (const file of ev.target.files) chatFiles.push(file);
  ev.target.value = "";
  renderChatPreview();
});

$("#chat-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const text = $("#chat-input").value.trim();
  if (chatBusy || (!text && chatFiles.length === 0)) return;
  const images = [...chatFiles];
  chatFiles.length = 0;
  renderChatPreview();
  $("#chat-input").value = "";
  appendChat("user", text || "(photos)", { images });
  chatBusy = true;
  $("#chat-send").disabled = true;
  const thinking = appendChat("agent", "", { thinking: true });

  const body = new FormData();
  body.append("message", text || "Describe these photos.");
  for (const file of images) body.append("images", file);

  fetch(checkinActive ? "/checkin/chat" : "/agent/chat", { method: "POST", body: body })
    .then(async (res) => {
      const data = await res.json().catch(() => null);
      if (!res.ok) throw new Error((data && data.detail) || `Agent error (${res.status})`);
      return data;
    })
    .then((data) => {
      thinking.remove();
      appendChat("agent", data.answer || "(no answer)", { tools: data.tool_calls });
      if (data.form) renderCheckinForm(data.form);
    })
    .catch((e) => {
      thinking.remove();
      appendChat("error", "Error: " + e.message);
    })
    .finally(() => {
      chatBusy = false;
      $("#chat-send").disabled = false;
    });
});

appendChat("agent", "Hi, I'm your PRFORM assistant. For now I manage your nutrition with MacroTrack — macros, foods, meals and goals — and I can analyze photos of your meals.");

/* ---------- lift: workout ---------- */

function setLiftDate(dateStr) {
  state.liftDate = dateStr;
  loadWorkout();
}

async function loadWorkout() {
  $("#topbar-date").textContent = state.liftDate;
  $("#lift-date-input").value = toInputDate(state.liftDate);
  try {
    const [summary, sets, exercises, facilities] = await Promise.all([
      liftApi(`/workouts/${state.liftDate}/summary`),
      liftApi(`/workouts/${state.liftDate}`),
      liftApi("/exercises"),
      liftApi("/facilities"),
    ]);
    state.exercises = exercises;
    state.facilities = facilities;
    state.workoutSummary = summary;
    populateSetFacilityFilter();
    populateBrandFilter();
    populateSetExerciseSelect();
    renderWorkoutName(summary);
    renderLiftSummary(summary);
    renderVolumeRing(summary);
    renderSets(sets);
    if (setExerciseId) requestLiveCoaching();
  } catch (e) {
    toast(e.message, "error");
  }
}

function filteredExercises() {
  const group = $("#set-target-filter").value;
  const facility = $("#set-facility-filter").value;
  const brand = $("#set-brand-filter").value;
  return state.exercises.filter((x) =>
    (!group || x.target === group) && (!facility || x.facility_id === facility)
    && (!brand || x.brand === brand));
}

function populateBrandFilter() {
  const select = $("#set-brand-filter");
  if (!select) return;
  const prev = select.value;
  const brands = [...new Set(state.exercises.map((x) => (x.brand || "").trim()).filter(Boolean))]
    .sort((a, b) => a.localeCompare(b));
  select.replaceChildren(
    h("option", { value: "" }, "All"),
    ...brands.map((b) => h("option", { value: b }, b))
  );
  if (prev && brands.includes(prev)) select.value = prev;
}

function populateSetFacilityFilter() {
  const select = $("#set-facility-filter");
  const prev = select.value;
  select.replaceChildren(
    h("option", { value: "" }, "All"),
    ...state.facilities.slice().sort((a, b) => a.name.localeCompare(b.name))
      .map((f) => h("option", { value: f.id }, f.name))
  );
  if (prev && state.facilities.some((f) => f.id === prev)) select.value = prev;
}

function populateSetExerciseSelect() {
  renderSetExerciseSuggestions();
}

/* ---------- set exercise combobox ---------- */

let setExerciseId = null;
let setExerciseActive = -1;
let setExerciseSuggestionItems = [];

function setExerciseMatches(query) {
  const q = query.trim().toLowerCase();
  return filteredExercises()
    .filter((x) => !q || x.name.toLowerCase().includes(q) || (x.brand || "").toLowerCase().includes(q)
      || (x.target || "").toLowerCase().includes(q))
    .slice()
    .sort((a, b) => a.name.localeCompare(b.name))
    .map((x) => ({
      id: x.id,
      name: x.name + (x.brand ? ` — ${x.brand}` : ""),
      meta: x.target || "no target",
    }));
}

function renderSetExerciseSuggestions() {
  const input = $("#set-exercise");
  const list = $("#set-exercise-listbox");
  if (!input || !list) return;
  setExerciseSuggestionItems = setExerciseMatches(input.value).slice(0, 20);
  setExerciseActive = -1;
  input.removeAttribute("aria-activedescendant");
  const open = document.activeElement === input && setExerciseSuggestionItems.length > 0;
  list.hidden = !open;
  input.setAttribute("aria-expanded", String(open));
  list.replaceChildren(...setExerciseSuggestionItems.map((it, i) => {
    const selected = it.id === setExerciseId;
    return h("li", {
      class: "combobox-option",
      role: "option",
      id: "set-exercise-opt-" + i,
      "aria-selected": String(selected),
      onMousedown: (ev) => { ev.preventDefault(); selectSetExerciseItem(it); },
    },
      h("span", {}, it.name),
      h("span", { class: "cb-meta" }, it.meta));
  }));
  const none = state.exercises.length === 0;
  const noMatch = setExerciseSuggestionItems.length === 0;
  $("#set-submit").disabled = !setExerciseId;
  $("#exercise-empty-note").hidden = !(none || noMatch);
  $("#exercise-empty-note").textContent = none
    ? "No exercises yet — create one in the Exercises tab."
    : "No exercises match the filters.";
}

function setSetExerciseActive(index) {
  const list = $("#set-exercise-listbox");
  const opts = list ? [...list.children] : [];
  if (index < 0 || opts.length === 0) {
    setExerciseActive = -1;
    $("#set-exercise").removeAttribute("aria-activedescendant");
    return;
  }
  setExerciseActive = ((index % opts.length) + opts.length) % opts.length;
  opts.forEach((o, i) => o.classList.toggle("active", i === setExerciseActive));
  $("#set-exercise").setAttribute("aria-activedescendant", opts[setExerciseActive].id);
  opts[setExerciseActive].scrollIntoView({ block: "nearest" });
}

function closeSetExerciseSuggestions() {
  const list = $("#set-exercise-listbox");
  if (!list) return;
  list.hidden = true;
  $("#set-exercise").setAttribute("aria-expanded", "false");
  setSetExerciseActive(-1);
}

function selectSetExerciseItem(it) {
  setExerciseId = it.id;
  $("#set-exercise").value = it.name;
  closeSetExerciseSuggestions();
  $("#set-submit").disabled = false;
  $("#exercise-empty-note").hidden = true;
  requestLiveCoaching();
}

function clearSetExerciseSelection() {
  setExerciseId = null;
  $("#set-submit").disabled = true;
  requestLiveCoaching();
}

$("#set-exercise").addEventListener("input", () => {
  clearSetExerciseSelection();
  renderSetExerciseSuggestions();
});

$("#set-exercise").addEventListener("focus", () => {
  if (setExerciseId) $("#set-exercise").select();
  renderSetExerciseSuggestions();
});

$("#set-exercise").addEventListener("blur", closeSetExerciseSuggestions);

$("#set-exercise").addEventListener("keydown", (ev) => {
  const list = $("#set-exercise-listbox");
  if (!list || list.hidden) return;
  if (ev.key === "ArrowDown") {
    ev.preventDefault();
    setSetExerciseActive(setExerciseActive < 0 ? 0 : setExerciseActive + 1);
  } else if (ev.key === "ArrowUp") {
    ev.preventDefault();
    setSetExerciseActive(setExerciseActive < 0 ? list.children.length - 1 : setExerciseActive - 1);
  } else if (ev.key === "Enter") {
    const it = setExerciseSuggestionItems[setExerciseActive];
    if (it) {
      ev.preventDefault();
      selectSetExerciseItem(it);
    }
  } else if (ev.key === "Escape") {
    closeSetExerciseSuggestions();
  }
});

$("#set-target-filter").addEventListener("change", () => {
  clearSetExerciseSelection();
  $("#set-exercise").value = "";
  renderSetExerciseSuggestions();
});
$("#set-facility-filter").addEventListener("change", () => {
  clearSetExerciseSelection();
  $("#set-exercise").value = "";
  renderSetExerciseSuggestions();
});
$("#set-brand-filter")?.addEventListener("change", () => {
  clearSetExerciseSelection();
  $("#set-exercise").value = "";
  renderSetExerciseSuggestions();
});

/* ---------- live coaching ---------- */

let liveCoachingEnabled = false;
let liveCoachingToken = 0;
const LIVE_COACH_HINT = $("#live-coach-hint").textContent;

async function requestLiveCoaching() {
  if (!liveCoachingEnabled) return;
  const token = ++liveCoachingToken;
  const card = $("#live-coach-card");
  const hint = $("#live-coach-hint");
  const loading = $("#live-coach-loading");
  const advice = $("#live-coach-advice");
  card.hidden = false;
  if (!setExerciseId) {
    hint.textContent = LIVE_COACH_HINT;
    hint.hidden = false;
    loading.hidden = true;
    advice.hidden = true;
    return;
  }
  hint.hidden = true;
  loading.hidden = false;
  advice.hidden = true;
  try {
    const data = await liftApi("/live-coaching", {
      method: "POST",
      body: JSON.stringify({ exercise_id: setExerciseId, date: state.liftDate }),
    });
    if (token !== liveCoachingToken) return;
    const stripMd = (s) => s.replace(/[*_`#]/g, "").trim();
    const lines = String(data.advice || "").split("\n").map(stripMd).filter(Boolean);
    $("#live-coach-reco").textContent = lines[0] || "";
    $("#live-coach-explain").textContent = lines.slice(1).join("\n");
    loading.hidden = true;
    advice.hidden = false;
  } catch (e) {
    if (token !== liveCoachingToken) return;
    loading.hidden = true;
    hint.textContent = "Live coach unavailable: " + e.message;
    hint.hidden = false;
  }
}

$("#live-coach-switch").addEventListener("change", (ev) => {
  liveCoachingEnabled = ev.target.checked;
  if (!liveCoachingEnabled) {
    liveCoachingToken++;
    $("#live-coach-card").hidden = true;
    return;
  }
  requestLiveCoaching();
});

function renderWorkoutName(summary) {
  const row = $("#workout-name-row");
  if (!row) return;
  // a workout can only be named once at least one set is logged
  row.hidden = summary.sets === 0;
  $("#workout-name").value = summary.name || "";
}

$("#workout-name-save")?.addEventListener("click", async () => {
  await run($("#workout-name-save"), async () => {
    const name = $("#workout-name").value.trim();
    const summary = await liftApi(`/workouts/${state.liftDate}/name`, {
      method: "PUT",
      body: JSON.stringify({ name }),
    });
    toast("Workout name saved");
    state.workoutSummary = summary;
    $("#workout-name").value = summary.name || "";
  });
});

$("#workout-name")?.addEventListener("keydown", (ev) => {
  if (ev.key === "Enter") {
    ev.preventDefault();
    $("#workout-name-save").click();
  }
});

function renderLiftSummary(s) {
  const cards = [
    { label: "Volume", value: s.volume, unit: "kg", hero: true, icon: ICONS.dumbbell, sub: "total load" },
    { label: "Sets", value: s.sets, unit: "", tone: "tone-protein", sub: "performed" },
    { label: "Exercises", value: s.exercises.length, unit: "", tone: "tone-carbs", sub: "movements" },
  ];
  $("#lift-summary").replaceChildren(...cards.map((c) =>
    h("div", { class: "macro-card " + (c.hero ? "hero" : c.tone) },
      h("span", { class: "label", html: c.icon || "" }, c.label),
      h("p", { class: "macro-num" }, String(c.value), h("small", {}, " " + c.unit)),
      h("div", { class: "bar" }, h("div", { class: "bar-fill", style: "width:100%" })),
      h("p", { class: "remain" }, c.sub)
    )
  ));
}

const TARGET_COLORS = {
  chest: "#38BDF8",
  lats: "#A3FF5F",
  traps: "#FBBF24",
  "front delt": "#F472B6",
  "side delt": "#FB7185",
  "rear delt": "#F97316",
  biceps: "#22D3EE",
  triceps: "#818CF8",
  forearms: "#C084FC",
  abs: "#FDE047",
  quads: "#34D399",
  hamstrings: "#A78BFA",
  glutes: "#F9A8D4",
  adductors: "#4ADE80",
  calves: "#2DD4BF",
  "full body": "#94A3B8",
  other: "#64748B",
};

function targetColor(target) {
  return TARGET_COLORS[target] || TARGET_COLORS.other;
}

function renderVolumeRing(summary) {
  const box = $("#volume-ring");
  const byTarget = {};
  for (const e of summary.exercises) {
    const target = e.target || "other";
    byTarget[target] = round1((byTarget[target] || 0) + e.volume);
  }
  const entries = Object.entries(byTarget).sort((a, b) => b[1] - a[1]);
  const total = round1(entries.reduce((acc, [, v]) => acc + v, 0));

  const cardBtn = $("#ring-card");
  if (total === 0) {
    if (cardBtn) cardBtn.hidden = true;
    box.replaceChildren(h("p", { class: "empty" }, "No sets yet — the volume per muscle group will appear here."));
    return;
  }
  if (cardBtn) cardBtn.hidden = false;

  const R = 74, C = 2 * Math.PI * R;
  const circles = [];
  let offset = 0;
  for (const [target, vol] of entries) {
    const frac = vol / total;
    circles.push(hsvg("circle", {
      cx: 90, cy: 90, r: R,
      fill: "none",
      stroke: targetColor(target),
      "stroke-width": 26,
      "stroke-dasharray": `${frac * C} ${C}`,
      "stroke-dashoffset": String(-offset * C),
      transform: "rotate(-90 90 90)",
    }));
    offset += frac;
  }

  const donut = hsvg("svg", {
    class: "ring-donut",
    viewBox: "0 0 180 180",
    "aria-hidden": "true",
  },
    hsvg("circle", { cx: 90, cy: 90, r: R, fill: "none", stroke: "#232D38", "stroke-width": 26 }),
    ...circles,
    hsvg("text", {
      x: 90, y: 84, "text-anchor": "middle",
      class: "ring-center-num",
    }, String(total)),
    hsvg("text", {
      x: 90, y: 106, "text-anchor": "middle",
      class: "ring-center-label",
    }, "kg volume")
  );

  const legend = h("ul", { class: "ring-legend" }, ...entries.map(([target, vol]) =>
    h("li", {},
      h("span", { class: "dot", style: `background:${targetColor(target)}` }),
      h("span", { class: "ring-name" }, target),
      h("span", { class: "vol" }, `${vol} kg · ${Math.round((vol / total) * 100)}%`)
    )
  ));

  box.replaceChildren(donut, legend);
}

function renderSets(sets) {
  $("#sets-empty").hidden = sets.length > 0;
  const groups = [];
  for (const s of sets) {
    let g = groups.find((x) => x.exercise_id === s.exercise_id);
    if (!g) { g = { exercise_id: s.exercise_id, sets: [] }; groups.push(g); }
    g.sets.push(s);
  }
  $("#sets-list").replaceChildren(...groups.map((g) => {
    const ex = state.exercises.find((x) => x.id === g.exercise_id);
    const name = ex ? ex.name : g.exercise_id;
    const target = ex && ex.target ? ex.target : "";
    const volume = round1(g.sets.reduce((acc, s) => acc + s.weight * s.reps, 0));
    return h("li", { class: "set-group" },
      h("div", { class: "set-head" },
        h("div", { class: "main" },
          h("strong", {}, name + (target ? ` — ${target}` : "")),
          h("span", { class: "meta" }, `${g.sets.length} sets · ${volume} kg volume`)),
      ),
      h("ul", { class: "entry-sub" }, ...g.sets.map((s) =>
        h("li", {},
          h("div", { class: "main set-line" },
            h("span", { class: "set-weight" }, `${s.weight} kg × ${s.reps}`),
            s.rir > 0 ? h("span", { class: "meta" }, `RIR ${s.rir}`) : null),
          h("button", {
            class: "icon-btn destructive",
            "aria-label": `Delete set ${s.weight} kg x ${s.reps}`,
            onClick: () => deleteSet(s.id),
          }, h("span", { html: ICONS.trash }))
        )
      ))
    );
  }));
}

async function deleteSet(id) {
  if (!confirm("Remove this set?")) return;
  try {
    await liftApi(`/workouts/${state.liftDate}/sets/${id}`, { method: "DELETE" });
    toast("Set removed");
    await loadWorkout();
  } catch (e) {
    toast(e.message, "error");
  }
}

$("#set-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  if (!setExerciseId) { toast("Select an exercise", "error"); return; }
  const body = {
    exercise_id: setExerciseId,
    weight: Number($("#set-weight").value),
    reps: Number($("#set-reps").value),
    rir: parseInt($("#set-rir").value || "0", 10),
  };
  run($("#set-submit"), async () => {
    await liftApi(`/workouts/${state.liftDate}/sets`, { method: "POST", body: JSON.stringify(body) });
    toast("Set logged");
    $("#set-reps").value = "";
    $("#set-rir").value = "0";
    await loadWorkout();
  });
});

$("#lift-prev-day").addEventListener("click", () => {
  const d = parseDate(state.liftDate); d.setDate(d.getDate() - 1);
  setLiftDate(fmtDate(d));
});
$("#lift-next-day").addEventListener("click", () => {
  const d = parseDate(state.liftDate); d.setDate(d.getDate() + 1);
  setLiftDate(fmtDate(d));
});
$("#lift-date-input").addEventListener("change", (ev) => {
  if (ev.target.value) setLiftDate(fromInputDate(ev.target.value));
});

/* ---------- lift: exercises ---------- */

function facilityName(id) {
  const f = state.facilities.find((x) => x.id === id);
  return f ? f.name : "";
}

async function loadExercises() {
  try {
    const [exercises, facilities] = await Promise.all([liftApi("/exercises"), liftApi("/facilities")]);
    state.exercises = exercises;
    state.facilities = facilities;
    populateSetExerciseSelect();
    populateBrandFilter();
    populateFacilitySelect();
    renderExercises($("#ex-search").value);
  } catch (e) {
    toast(e.message, "error");
  }
}

function populateFacilitySelect() {
  const select = $("#ex-facility");
  const prev = select.value;
  select.replaceChildren(
    h("option", { value: "" }, "None"),
    ...state.facilities.slice().sort((a, b) => a.name.localeCompare(b.name))
      .map((f) => h("option", { value: f.id }, f.name))
  );
  if (prev && state.facilities.some((f) => f.id === prev)) select.value = prev;
}

function renderExercises(query) {
  const q = query.trim().toLowerCase();
  const items = state.exercises.filter((x) =>
    !q || x.name.toLowerCase().includes(q) || x.target.toLowerCase().includes(q));
  $("#exercises-empty").hidden = items.length > 0;
  $("#exercises-list").replaceChildren(...items
    .slice().sort((a, b) => a.name.localeCompare(b.name))
    .map((x) => {
      const details = [x.weight_type, x.bias !== "unknown" ? x.bias : "", x.brand, facilityName(x.facility_id)]
        .filter(Boolean).join(" · ");
      return h("li", {},
        h("div", { class: "main" },
          h("strong", {}, x.name + (x.target ? ` — ${x.target}` : "")),
          h("span", { class: "meta" }, details || "no details")),
        h("button", {
          class: "icon-btn",
          "aria-label": `Edit exercise ${x.name}`,
          onClick: () => startEditExercise(x.id),
        }, h("span", { html: ICONS.pencil })),
        h("button", {
          class: "icon-btn destructive",
          "aria-label": `Delete exercise ${x.name}`,
          onClick: () => deleteExercise(x.id, x.name),
        }, h("span", { html: ICONS.trash }))
      );
    }));
}

async function deleteExercise(id, name) {
  if (!confirm(`Delete exercise "${name}"?`)) return;
  try {
    await liftApi(`/exercises/${id}`, { method: "DELETE" });
    toast("Exercise deleted");
    await loadExercises();
  } catch (e) {
    toast(e.message, "error");
  }
}

let editingExerciseId = null;

function startEditExercise(id) {
  const x = state.exercises.find((e) => e.id === id);
  if (!x) return;
  editingExerciseId = id;
  $("#ex-name").value = x.name;
  $("#ex-target").value = x.target;
  $("#ex-facility").value = x.facility_id;
  $("#ex-weight-type").value = x.weight_type;
  $("#ex-bias").value = x.bias;
  $("#ex-brand").value = x.brand || "";
  $("#ex-submit").textContent = "Save changes";
  $("#ex-cancel").hidden = false;
  $("#exercise-form").scrollIntoView({ behavior: "smooth", block: "start" });
}

function resetExerciseForm() {
  editingExerciseId = null;
  $("#exercise-form").reset();
  $("#ex-submit").textContent = "Create exercise";
  $("#ex-cancel").hidden = true;
}

$("#ex-cancel").addEventListener("click", resetExerciseForm);

$("#ex-search").addEventListener("input", (ev) => renderExercises(ev.target.value));

$("#exercise-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const body = {
    name: $("#ex-name").value,
    target: $("#ex-target").value,
    facility_id: $("#ex-facility").value,
    weight_type: $("#ex-weight-type").value,
    bias: $("#ex-bias").value,
    brand: $("#ex-brand").value.trim(),
  };
  run($("#ex-submit"), async () => {
    if (editingExerciseId) {
      await liftApi(`/exercises/${editingExerciseId}`, { method: "PUT", body: JSON.stringify(body) });
      toast("Exercise updated");
    } else {
      await liftApi("/exercises", { method: "POST", body: JSON.stringify(body) });
      toast("Exercise created");
    }
    resetExerciseForm();
    await loadExercises();
  });
});

/* ---------- lift: facilities ---------- */

async function loadFacilities() {
  try {
    const facilities = await liftApi("/facilities");
    state.facilities = facilities;
    populateFacilitySelect();
    renderFacilities();
  } catch (e) {
    toast(e.message, "error");
  }
}

function renderFacilities() {
  const facilities = state.facilities.slice().sort((a, b) => a.name.localeCompare(b.name));
  $("#facilities-empty").hidden = facilities.length > 0;
  $("#facilities-list").replaceChildren(...facilities.map((f) =>
    h("li", {},
      h("div", { class: "main" },
        h("strong", {}, f.name + (f.isRegular ? " · regular" : "")),
        h("span", { class: "meta" }, f.location || "no location")),
      h("button", {
        class: "icon-btn",
        "aria-label": `Edit facility ${f.name}`,
        onClick: () => startEditFacility(f.id),
      }, h("span", { html: ICONS.pencil })),
      h("button", {
        class: "icon-btn destructive",
        "aria-label": `Delete facility ${f.name}`,
        onClick: () => deleteFacility(f.id, f.name),
      }, h("span", { html: ICONS.trash }))
    )
  ));
}

async function deleteFacility(id, name) {
  if (!confirm(`Delete facility "${name}"?`)) return;
  try {
    await liftApi(`/facilities/${id}`, { method: "DELETE" });
    toast("Facility deleted");
    await loadFacilities();
  } catch (e) {
    toast(e.message, "error");
  }
}

let editingFacilityId = null;

function startEditFacility(id) {
  const f = state.facilities.find((x) => x.id === id);
  if (!f) return;
  editingFacilityId = id;
  $("#fac-name").value = f.name;
  $("#fac-location").value = f.location;
  $("#fac-regular").checked = f.isRegular;
  $("#fac-submit").textContent = "Save changes";
  $("#fac-cancel").hidden = false;
  $("#facility-form").scrollIntoView({ behavior: "smooth", block: "start" });
}

function resetFacilityForm() {
  editingFacilityId = null;
  $("#facility-form").reset();
  $("#fac-submit").textContent = "Create facility";
  $("#fac-cancel").hidden = true;
}

$("#fac-cancel").addEventListener("click", resetFacilityForm);

$("#facility-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const body = {
    name: $("#fac-name").value,
    location: $("#fac-location").value,
    isRegular: $("#fac-regular").checked,
  };
  run($("#fac-submit"), async () => {
    if (editingFacilityId) {
      await liftApi(`/facilities/${editingFacilityId}`, { method: "PUT", body: JSON.stringify(body) });
      toast("Facility updated");
    } else {
      await liftApi("/facilities", { method: "POST", body: JSON.stringify(body) });
      toast("Facility created");
    }
    resetFacilityForm();
    await loadFacilities();
  });
});

/* ---------- lift: training goals ---------- */

async function loadLiftGoals() {
  try {
    const days = lastNDays(7);
    const [goals, workouts] = await Promise.all([
      liftApi("/goals"),
      liftApi("/workouts"),
    ]);
    const workoutSet = new Set(workouts);
    const summaries = await Promise.all(
      days.filter((d) => workoutSet.has(d))
        .map((d) => liftApi(`/workouts/${d}/summary`).catch(() => null)));
    const current = {};
    for (const s of summaries) {
      if (!s) continue;
      for (const e of s.exercises) {
        const t = e.target || "other";
        current[t] = (current[t] || 0) + e.sets;
      }
    }
    renderLiftGoals(goals, current);
  } catch (e) {
    toast(e.message, "error");
  }
}

function renderLiftGoals(goals, current) {
  const form = $("#lift-goals-form");
  form.replaceChildren(
    ...Object.keys(goals).map((name) => {
      const slug = name.replace(/ /g, "-");
      const cap = name.charAt(0).toUpperCase() + name.slice(1);
      return h("div", { class: "field" },
        h("label", { for: `lift-goal-${slug}` }, cap),
        h("input", {
          id: `lift-goal-${slug}`, type: "number", inputmode: "numeric", min: "0",
          value: String(goals[name] || 0), "aria-label": `${cap} target sets per cycle`,
        }),
        h("p", { class: "helper" }, current[name] ? `${current[name]} sets in 7d` : ""));
    }),
    h("div", { class: "span4" },
      h("button", { type: "submit", class: "btn btn-primary", id: "lift-goals-submit" }, "Save goals"))
  );
}

$("#lift-goals-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const goals = {};
  for (const input of $("#lift-goals-form").querySelectorAll("input[type=number]")) {
    goals[input.id.replace("lift-goal-", "").replace(/-/g, " ")] = parseInt(input.value || "0", 10);
  }
  run($("#lift-goals-submit"), async () => {
    await liftApi("/goals", { method: "PUT", body: JSON.stringify({ goals }) });
    toast("Training goals saved");
    await loadLiftGoals();
  });
});

/* ---------- lift: personal records ---------- */

async function loadPRs() {
  try {
    const prs = await liftApi("/prs");
    state.prs = prs;
    renderPRs(prs);
  } catch (e) {
    toast(e.message, "error");
  }
}

$("#prs-search").addEventListener("input", (ev) => {
  const q = ev.target.value.trim().toLowerCase();
  renderPRs((state.prs || []).filter((p) =>
    !q || p.name.toLowerCase().includes(q) || (p.target || "").toLowerCase().includes(q)
    || (p.facility || "").toLowerCase().includes(q) || (p.brand || "").toLowerCase().includes(q)));
});

function prCell(record, kind) {
  if (!record) return h("td", { class: "pr-cell" }, h("span", { class: "pr-num muted" }, "—"));
  const main = kind === "volume" ? `${record.volume} kg` : `${record.weight} kg`;
  const sub = kind === "volume"
    ? `${record.weight} kg × ${record.reps} · RIR ${record.rir} · ${record.date}`
    : `${record.reps} reps · RIR ${record.rir} · ${record.date}`;
  return h("td", { class: "pr-cell" },
    h("span", { class: "pr-num" }, main),
    h("span", { class: "pr-date" }, sub)
  );
}

function renderPRs(prs) {
  $("#prs-empty").hidden = prs.length > 0;
  $("#prs-body").replaceChildren(...prs.map((p) => {
    const context = [p.facility, p.brand, p.target].filter(Boolean).join(" · ");
    return h("tr", {},
      h("td", { class: "pr-name" },
        h("strong", {}, p.name),
        context ? h("span", { class: "pr-date" }, context) : null),
      prCell(p.pr_volume, "volume"),
      prCell(p.pr_weight, "weight")
    );
  }));
}

/* ---------- share card modal ---------- */

function scaleShareCard() {
  const scale = Math.min(
    (window.innerWidth * 0.94) / 1080,
    (window.innerHeight * 0.88) / 1350,
  );
  $("#card-scale").style.transform = `translate(-50%, -50%) scale(${scale})`;
}

function openShareCard() {
  scaleShareCard();
  $("#card-modal").hidden = false;
  document.body.style.overflow = "hidden";
}

function closeShareCard() {
  $("#card-modal").hidden = true;
  document.body.style.overflow = "";
}

$("#card-close")?.addEventListener("click", closeShareCard);
$("#card-modal-backdrop")?.addEventListener("click", closeShareCard);
document.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape" && !$("#card-modal").hidden) closeShareCard();
});
window.addEventListener("resize", () => {
  if (!$("#card-modal").hidden) scaleShareCard();
});

function shareRing(entries) {
  const total = entries.reduce((a, e) => a + e.value, 0);
  const R = 195, C = 2 * Math.PI * R;
  const circles = [];
  let offset = 0;
  for (const e of entries) {
    if (e.value <= 0) continue;
    const frac = e.value / total;
    circles.push(hsvg("circle", {
      cx: 235, cy: 235, r: R,
      fill: "none",
      stroke: e.color,
      "stroke-width": 80,
      "stroke-dasharray": `${frac * C} ${C}`,
      "stroke-dashoffset": String(-offset * C),
      transform: "rotate(-90 235 235)",
    }));
    offset += frac;
  }
  return hsvg("svg", {
    viewBox: "0 0 470 470",
    width: 470, height: 470,
    "aria-hidden": "true",
  },
    hsvg("circle", { cx: 235, cy: 235, r: R, fill: "none", stroke: "#232D38", "stroke-width": 80 }),
    ...circles);
}

function shareCell(left, top, color, name, value, stacked) {
  const cell = h("li", { class: "share-cell " + (stacked ? "stacked" : "inline"), style: `left:${left}px; top:${top}px` },
    h("span", { class: "share-dot", style: `background:${color}` }),
    h("span", { class: "share-name" }, name),
    h("span", { class: "share-val" }, value));
  return cell;
}

function openWorkoutCard() {
  const s = state.workoutSummary;
  if (!s || s.sets === 0) return;
  const byTarget = {};
  for (const e of s.exercises) {
    const t = e.target || "other";
    byTarget[t] = round1((byTarget[t] || 0) + e.volume);
  }
  const entries = Object.entries(byTarget).sort((a, b) => b[1] - a[1]);
  const total = round1(entries.reduce((acc, [, v]) => acc + v, 0));

  $("#share-date").textContent = state.liftDate;
  $("#share-title").textContent = "WORKOUT";
  $("#share-side").textContent = `${s.sets} SETS`;
  const num = $("#share-big");
  num.classList.toggle("long", fmtNum(total).length > 5);
  $("#share-big-num").textContent = fmtNum(total);
  $("#share-unit").textContent = "KG VOLUME";
  $("#share-ring").replaceChildren(shareRing(
    entries.map(([t, v]) => ({ value: v, color: targetColor(t) }))));

  const slot = (1080 - 144) / 2;
  const max = 6;
  const shown = entries.length > max ? entries.slice(0, max - 1) : entries;
  const cells = shown.map(([target, vol], i) => shareCell(
    72 + (i % 2) * slot,
    1196 + Math.floor(i / 2) * 44,
    targetColor(target),
    target,
    `${fmtNum(vol)} kg · ${total > 0 ? Math.round((vol / total) * 100) : 0}%`,
  ));
  if (entries.length > max) {
    cells.push(h("li", {
      class: "share-cell inline",
      style: `left:${72 + slot}px; top:${1196 + 2 * 44}px`,
    }, h("span", { class: "share-val" }, `+${entries.length - (max - 1)} more groups`)));
  }
  $("#share-legend").replaceChildren(...cells);
  openShareCard();
}

function openHourCard(hour, items) {
  const t = hourTotals(items);
  const totalG = t.protein + t.carbs + t.fat;

  $("#share-date").textContent = state.date;
  $("#share-title").textContent = `${String(hour).padStart(2, "0")}:00`;
  $("#share-side").textContent = "";
  const num = $("#share-big");
  num.classList.toggle("long", fmtNum(t.kcal).length > 5);
  $("#share-big-num").textContent = fmtNum(t.kcal);
  $("#share-unit").textContent = "KCAL";
  $("#share-ring").replaceChildren(shareRing([
    { value: t.protein, color: "#38BDF8" },
    { value: t.carbs, color: "#FBBF24" },
    { value: t.fat, color: "#F472B6" },
  ]));

  const slot = (1080 - 144) / 3;
  $("#share-legend").replaceChildren(...[
    ["PROTEIN", t.protein, "#38BDF8"],
    ["CARBS", t.carbs, "#FBBF24"],
    ["FAT", t.fat, "#F472B6"],
  ].map(([label, grams, color], i) => shareCell(
    72 + i * slot,
    1196,
    color,
    label,
    `${fmtNum(grams)}g · ${totalG > 0 ? Math.round((grams / totalG) * 100) : 0}%`,
    true,
  )));
  openShareCard();
}

$("#ring-card")?.addEventListener("click", openWorkoutCard);

/* ---------- fit ---------- */

function setFitDate(dateStr) {
  state.fitDate = dateStr;
  loadFit();
}

async function loadFit() {
  $("#topbar-date").textContent = state.fitDate;
  $("#fit-date-input").value = toInputDate(state.fitDate);
  try {
    renderFit(await fitApi(`/${state.fitDate}`));
  } catch (e) {
    toast(e.message, "error");
  }
}

const fmtHours = (mins) => `${Math.round(mins / 6) / 10} h`;

function renderFit(data) {
  $("#fit-errors-card").hidden = true;
  if (!data.synced) {
    $("#fit-summary").replaceChildren(
      h("div", { class: "macro-card hero" },
        h("span", { class: "label", html: ICONS.activity }, "No data"),
        h("p", { class: "macro-num", style: "font-size:1.5rem; margin-top:10px" },
          "This day has not been synced yet."),
        h("p", { class: "remain" }, "Press Sync to fetch it from Google Health.")
      ));
    $("#fit-exercises-empty").hidden = true;
    $("#fit-exercises-list").replaceChildren();
    return;
  }
  const hr = data.heart_rate;
  const cards = [
    { label: "Steps", value: data.steps, fmt: (v) => v.toLocaleString("en-US"), hero: true, icon: ICONS.activity, sub: "from bracelet" },
    { label: "Calories", value: data.total_calories_kcal, fmt: fmtNum, unit: "kcal", tone: "tone-protein", sub: "burned" },
    { label: "Heart rate", value: hr ? hr.avg : null, fmt: fmtNum, unit: "bpm", tone: "tone-carbs", sub: hr ? `min ${fmtNum(hr.min)} · max ${fmtNum(hr.max)}` : "not recorded" },
    { label: "Sleep", value: data.sleep_minutes_asleep, fmt: fmtHours, tone: "tone-fat", sub: "asleep" },
    { label: "Weight", value: data.weight_kg, fmt: fmtNum, unit: "kg", sub: "latest" },
    { label: "Floors", value: data.floors, fmt: fmtNum, sub: "climbed" },
  ];
  $("#fit-summary").replaceChildren(...cards.map((c) =>
    h("div", { class: "macro-card " + (c.hero ? "hero" : c.tone || "") },
      h("span", { class: "label", html: c.icon || "" }, c.label),
      h("p", { class: "macro-num" },
        c.value === null || c.value === undefined ? "—" : c.fmt(c.value),
        c.unit ? h("small", {}, " " + c.unit) : null),
      h("p", { class: "remain" }, c.sub)
    )));
  renderFitExercises(data.exercises || []);
  renderFitErrors(data);
}

const timeOf = (iso) => (iso ? iso.slice(11, 16) : "");

function renderFitExercises(exercises) {
  $("#fit-exercises-empty").hidden = exercises.length > 0;
  $("#fit-exercises-list").replaceChildren(...exercises.map((e) =>
    h("li", {},
      h("div", { class: "main" },
        h("strong", {}, e.name || "Exercise"),
        h("span", { class: "meta" },
          [timeOf(e.start), timeOf(e.end)].filter(Boolean).join(" – ") || "no time"))
    )));
}

function renderFitErrors(data) {
  const errors = [
    ["steps_error", "Steps"],
    ["calories_error", "Calories"],
    ["floors_error", "Floors"],
    ["heart_rate_error", "Heart rate"],
    ["sleep_error", "Sleep"],
    ["weight_error", "Weight"],
    ["exercises_error", "Exercises"],
  ].filter(([key]) => data[key]);
  $("#fit-errors-card").hidden = errors.length === 0;
  if (errors.length) {
    $("#fit-errors-list").replaceChildren(...errors.map(([key, label]) =>
      h("li", {},
        h("div", { class: "main" },
          h("strong", {}, label),
          h("span", { class: "meta" }, String(data[key]))))));
  }
}

async function ensureFitAuth() {
  const status = await fitApi("/auth/status");
  if (status.authenticated) return true;
  const { auth_url } = await fitApi("/auth/url");
  window.open(auth_url, "_blank");
  toast("Sign in with Google in the new tab — sync resumes automatically");
  for (let i = 0; i < 120; i++) {
    await new Promise((r) => setTimeout(r, 1000));
    const s = await fitApi("/auth/status").catch(() => null);
    if (s && s.authenticated) return true;
  }
  return false;
}

$("#fit-sync")?.addEventListener("click", async () => {
  await run($("#fit-sync"), async () => {
    if (!(await ensureFitAuth())) {
      toast("Google sign-in was not completed — press Sync again to retry", "error");
      return;
    }
    const data = await fitApi(`/${state.fitDate}/refresh`, { method: "POST" });
    toast("FitTrack synced with Google Health");
    renderFit(data);
  });
});

$("#fit-prev-day")?.addEventListener("click", () => {
  const d = parseDate(state.fitDate); d.setDate(d.getDate() - 1);
  setFitDate(fmtDate(d));
});
$("#fit-next-day")?.addEventListener("click", () => {
  const d = parseDate(state.fitDate); d.setDate(d.getDate() + 1);
  setFitDate(fmtDate(d));
});
$("#fit-date-input")?.addEventListener("change", (ev) => {
  if (ev.target.value) setFitDate(fromInputDate(ev.target.value));
});

/* ---------- dashboard (desktop only) ---------- */

function lastNDays(n) {
  const out = [];
  const base = new Date();
  for (let i = n - 1; i >= 0; i--) {
    const d = new Date(base);
    d.setDate(base.getDate() - i);
    out.push(fmtDate(d));
  }
  return out;
}

const dashShort = (d) => d.slice(0, 5);

function dashColors() {
  const cs = getComputedStyle(document.documentElement);
  const get = (name, fb) => cs.getPropertyValue(name).trim() || fb;
  return {
    primary: get("--color-primary", "#A3FF5F"),
    muted: get("--color-muted", "#8995A3"),
    text: get("--color-text", "#F5F7FA"),
    dim: get("--color-surface-2", "#232D38"),
    grid: get("--color-border", "#232D38"),
    protein: get("--color-protein", "#38BDF8"),
    onPrimary: get("--color-on-primary", "#0B0F14"),
  };
}

function dashBars(values, opts = {}) {
  const C = dashColors();
  const W = 720, H = opts.height || 180;
  const top = 18, bottom = 30;
  const plot = H - top - bottom;
  const numeric = values.map((v) => v.value).filter((v) => v != null);
  if (numeric.length === 0 || Math.max(...numeric) === 0) {
    return h("p", { class: "empty" }, opts.empty || "No data yet.");
  }
  const max = Math.max(opts.target || 0, ...numeric, 1) * 1.1;
  const dataMax = Math.max(...numeric, 1);
  const bw = W / values.length;
  const children = [];
  // gridlines at 0 / 50 / 100% of the data range + max label
  [0, 0.5, 1].forEach((f) => {
    const y = top + plot * (1 - (dataMax * f) / max);
    children.push(hsvg("line", { x1: 0, y1: y, x2: W, y2: y, stroke: C.grid,
      "stroke-opacity": "0.55", "stroke-width": 1 }));
  });
  children.push(hsvg("text", { x: 4, y: top - 6, fill: C.muted, "font-size": 11 },
    "max " + fmtNum(round1(dataMax))));
  if (opts.target && opts.target > 0) {
    const y = top + plot * (1 - opts.target / max);
    children.push(hsvg("line", { x1: 0, y1: y, x2: W, y2: y, stroke: C.protein,
      "stroke-width": 2, "stroke-dasharray": "6 5" }));
    children.push(hsvg("text", { x: W - 4, y: y - 5, "text-anchor": "end",
      fill: C.protein, "font-size": 12, "font-weight": 700 },
      `${opts.targetLabel || "target"} ${fmtNum(opts.target)}`));
  }
  const showLabels = values.length <= 10;
  const labelStep = Math.max(1, Math.ceil(values.length / 16));
  values.forEach((v, i) => {
    const x = i * bw + bw * 0.18;
    const w = bw * 0.64;
    const hgt = v.value == null ? 0 : Math.max(3, (v.value / max) * plot);
    const isLast = i === values.length - 1;
    children.push(hsvg("rect", {
      x, y: top + plot - hgt, width: w, height: hgt, rx: 3,
      fill: v.dim ? C.dim : C.primary,
      opacity: v.dim || isLast ? 1 : 0.45,
    }));
    if (showLabels && v.value != null) {
      children.push(hsvg("text", { x: x + w / 2, y: top + plot - hgt - 5,
        "text-anchor": "middle", fill: isLast ? C.primary : C.muted,
        "font-size": 11, "font-weight": 700 }, fmtNum(v.value)));
    }
    if (i % labelStep === 0 || isLast) {
      children.push(hsvg("text", { x: i * bw + bw / 2, y: H - 8, "text-anchor": "middle",
        fill: C.muted, "font-size": 11 }, v.label));
    }
  });
  return hsvg("svg", { viewBox: `0 0 ${W} ${H}`, "aria-hidden": "true" }, ...children);
}

function dashLine(points, opts = {}) {
  if (points.length < 2) return h("p", { class: "empty" }, "Not enough weight data yet.");
  const C = dashColors();
  const W = 720, H = opts.height || 160;
  const padL = 44, padR = 16, top = 16, bottom = 26;
  const vals = points.map((p) => p.value);
  const min = Math.min(...vals), max = Math.max(...vals);
  const span = max - min || 1;
  const xs = points.map((_, i) => padL + (i / (points.length - 1)) * (W - padL - padR));
  const ys = points.map((p) => top + (H - top - bottom) * (1 - (p.value - min) / span));
  const d = xs.map((x, i) => `${i === 0 ? "M" : "L"}${x.toFixed(1)},${ys[i].toFixed(1)}`).join(" ");
  const area = `${d} L${xs[xs.length - 1].toFixed(1)},${H - bottom} L${xs[0].toFixed(1)},${H - bottom} Z`;
  const children = [
    hsvg("path", { d: area, fill: C.primary, opacity: 0.12 }),
    hsvg("path", { d, fill: "none", stroke: C.primary, "stroke-width": 3,
      "stroke-linejoin": "round", "stroke-linecap": "round" }),
  ];
  const labelStep = Math.max(1, Math.ceil(points.length / 12));
  points.forEach((p, i) => {
    const isLast = i === points.length - 1;
    children.push(hsvg("circle", { cx: xs[i], cy: ys[i], r: isLast ? 5 : 3.5,
      fill: C.primary, stroke: isLast ? C.text : "none", "stroke-width": 1.5 }));
    children.push(hsvg("text", { x: xs[i], y: ys[i] - 9, "text-anchor": "middle",
      fill: C.text, "font-size": 11, "font-weight": 700 }, fmtNum(p.value)));
    if (i % labelStep === 0 || isLast) {
      children.push(hsvg("text", { x: xs[i], y: H - 8, "text-anchor": "middle",
        fill: C.muted, "font-size": 11 }, p.label));
    }
  });
  return hsvg("svg", { viewBox: `0 0 ${W} ${H}`, "aria-hidden": "true" }, ...children);
}

function dashDonut(entries, size = 190) {
  const C = dashColors();
  const total = entries.reduce((a, e) => a + e.value, 0);
  if (total <= 0) return h("p", { class: "empty" }, "No training volume yet.");
  const stroke = 30;
  const R = (size - stroke) / 2;
  const CIR = 2 * Math.PI * R;
  const c = size / 2;
  const circles = [];
  let offset = 0;
  for (const e of entries) {
    const frac = e.value / total;
    const seg = Math.max(frac - 0.015, 0.004);
    circles.push(hsvg("circle", {
      cx: c, cy: c, r: R, fill: "none", stroke: e.color,
      "stroke-width": stroke, "stroke-linecap": "round",
      "stroke-dasharray": `${seg * CIR} ${CIR}`,
      "stroke-dashoffset": String(-offset * CIR),
      transform: `rotate(-90 ${c} ${c})`,
    }));
    offset += frac;
  }
  return hsvg("svg", { viewBox: `0 0 ${size} ${size}`, width: size, height: size, "aria-hidden": "true" },
    hsvg("circle", { cx: c, cy: c, r: R, fill: "none", stroke: C.dim, "stroke-width": stroke }),
    ...circles,
    hsvg("text", { x: c, y: c - 6, "text-anchor": "middle", fill: C.text,
      "font-size": 30, "font-weight": 700 }, fmtNum(total)),
    hsvg("text", { x: c, y: c + 20, "text-anchor": "middle", fill: C.muted,
      "font-size": 13 }, "kg volume"));
}

function dashSpark(values, color, height = 40) {
  const numeric = values.filter((v) => v != null);
  if (numeric.length < 2) return null;
  const W = 140, H = 40, pad = 4;
  const min = Math.min(...numeric), max = Math.max(...numeric);
  const span = max - min || 1;
  const n = values.length;
  const xAt = (i) => pad + (i / (n - 1)) * (W - 2 * pad);
  const yAt = (v) => pad + (H - 2 * pad) * (1 - (v - min) / span);
  const pts = values.map((v, i) => (v == null ? null : [xAt(i), yAt(v)]));
  const solid = pts.filter(Boolean);
  const d = solid.map((p, i) => `${i === 0 ? "M" : "L"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
  const area = `${d} L${solid[solid.length - 1][0].toFixed(1)},${H} L${solid[0][0].toFixed(1)},${H} Z`;
  const last = solid[solid.length - 1];
  return hsvg("svg", {
    viewBox: `0 0 ${W} ${H}`, width: "100%", height, "aria-hidden": "true",
    preserveAspectRatio: "none",
  },
    hsvg("path", { d: area, fill: color, opacity: 0.15 }),
    hsvg("path", { d, fill: "none", stroke: color, "stroke-width": 2,
      "stroke-linejoin": "round", "stroke-linecap": "round" }),
    hsvg("circle", { cx: last[0], cy: last[1], r: 3, fill: color }));
}

function dashTiles(items) {
  return items.map((it) => h("div", { class: "dash-tile" },
    h("span", { class: "dash-tile-label" }, it.label),
    h("span", { class: "dash-tile-value" },
      it.value == null ? "—" : fmtNum(it.value) + (it.unit ? (it.unit.startsWith("/") ? it.unit : " " + it.unit) : ""))));
}

function roadmapStatusBadge(status) {
  if (status === "completed") return h("span", { class: "rm-status done" }, "done");
  if (status === "blocked") return h("span", { class: "rm-status blocked" }, "blocked");
  if (status === "cancelled") return h("span", { class: "rm-status cancelled" }, "cancelled");
  if (status === "in_progress") return h("span", { class: "rm-status progress" }, "in progress");
  return h("span", { class: "rm-status" }, "upcoming");
}

async function toggleRoadmapGoal(goal, checked) {
  try {
    await fetch(`/coaching/goals/${goal.id}/status`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: checked ? "completed" : "in_progress" }),
    });
    toast(checked ? `"${goal.title}" completed` : `"${goal.title}" reopened`);
    await loadDashboard();
  } catch (e) {
    toast(e.message, "error");
  }
}

function toggleRoadmapMacro(btn) {
  const list = btn.closest(".rm-macro").querySelector(".rm-micros");
  const collapsed = !list.hidden;
  list.hidden = collapsed;
  btn.textContent = collapsed ? "▸" : "▾";
  btn.setAttribute("aria-expanded", String(!collapsed));
}

function renderRoadmap(view) {
  const box = $("#dash-roadmap");
  if (!box) return;
  if (!view || !view.active) {
    box.replaceChildren(h("p", { class: "empty" },
      "No coaching roadmap yet — initialize your coaching from the Coach tab."));
    return;
  }
  const lt = view.long_term_goal || {};
  box.replaceChildren(
    h("div", { class: "rm-lt" },
      h("strong", {}, lt.title || "Coaching roadmap"),
      lt.description ? h("p", {}, lt.description) : null,
      view.phase ? h("span", { class: "rm-phase" }, view.phase) : null,
      lt.target_date ? h("span", { class: "rm-date" }, "target " + lt.target_date) : null),
    h("ul", { class: "rm-macros" }, ...(view.macro_goals || []).map((m) => {
      const micros = (view.micro_goals || []).filter((g) => g.parent_id === m.id);
      const p = m.progress || { done: 0, total: 0, pct: 0 };
      return h("li", { class: "rm-macro" },
        h("div", { class: "rm-macro-head" },
          h("button", {
            type: "button", class: "rm-toggle", "aria-expanded": "true",
            onClick: (ev) => toggleRoadmapMacro(ev.target),
          }, "▾"),
          h("strong", {}, m.title),
          m.due_date ? h("span", { class: "rm-date" }, m.due_date) : null,
          h("span", { class: "rm-progress" }, `${p.done}/${p.total}`)),
        h("div", { class: "rm-bar" },
          h("div", { class: "rm-bar-fill", style: `width:${p.pct}%` })),
        h("ul", { class: "rm-micros" }, ...micros.map((g) => {
          const done = g.status === "completed";
          return h("li", { class: "rm-micro" + (done ? " done" : "") },
            h("label", {},
              h("input", {
                type: "checkbox", checked: done,
                onChange: (ev) => toggleRoadmapGoal(g, ev.target.checked),
              }),
              h("span", { class: "rm-title" }, g.title),
              g.due_date ? h("span", { class: "rm-date" }, g.due_date) : null,
              roadmapStatusBadge(g.status)));
        })));
    })));
}

function renderDashboard({ nutritionDays, macroSet, macroSummaries, goals, fitDays, workoutSummaries, prs, roadmap }) {
  const C = dashColors();
  const R = nutritionDays.length;
  const todayIdx = nutritionDays.length - 1;
  const todayMacro = macroSummaries[todayIdx];
  const todayFit = fitDays[todayIdx];
  const weights = fitDays.filter((f) => f && f.synced && f.weight_kg != null);
  const latestWeight = weights[weights.length - 1];

  const byTarget = {};
  let totalSets = 0, totalVol = 0;
  for (const s of workoutSummaries) {
    if (!s) continue;
    totalSets += s.sets;
    totalVol += s.volume;
    for (const e of s.exercises) {
      const t = e.target || "other";
      byTarget[t] = round1((byTarget[t] || 0) + e.volume);
    }
  }

  // KPI cards
  const stepVals = nutritionDays.map((_, i) =>
    fitDays[i] && fitDays[i].synced && fitDays[i].steps != null ? fitDays[i].steps : null);
  const stepsLogged = stepVals.filter((v) => v != null);
  const avgSteps = stepsLogged.length ? Math.round(stepsLogged.reduce((a, b) => a + b, 0) / stepsLogged.length) : null;
  const kcal = todayMacro ? todayMacro.consumed.kcal : 0;
  const kcalPct = goals.kcal > 0 ? Math.min(100, Math.round((kcal / goals.kcal) * 100)) : 0;
  const kcalOver = kcal > goals.kcal;
  const weightDelta = weights.length > 1
    ? round1(weights[weights.length - 1].weight_kg - weights[0].weight_kg) : null;
  const cards = [
    { label: "Steps today", value: todayFit && todayFit.synced && todayFit.steps != null ? todayFit.steps : null,
      fmt: (v) => v.toLocaleString("en-US"), hero: true, icon: ICONS.activity,
      sub: avgSteps != null ? `avg ${avgSteps.toLocaleString("en-US")} steps/day` : "from bracelet",
      spark: dashSpark(stepVals, C.onPrimary) },
    { label: "Kcal today", value: todayMacro ? kcal : null, fmt: fmtNum, tone: "tone-protein",
      sub: kcalOver ? `over by ${fmtNum(round1(kcal - goals.kcal))} kcal` : `${kcalPct}% of ${fmtNum(goals.kcal)} kcal goal`,
      bar: kcalPct, barOver: kcalOver },
    { label: "Weight", value: latestWeight ? latestWeight.weight_kg : null, fmt: fmtNum, unit: "kg",
      tone: "tone-carbs", sub: `${weights.length} weigh-in(s) in ${R}d`,
      delta: weightDelta, spark: dashSpark(weights.map((f) => f.weight_kg), C.primary) },
    { label: `Sessions ${R}d`, value: workoutSummaries.length, fmt: fmtNum, tone: "tone-fat",
      sub: `${totalSets} sets · ${fmtNum(round1(totalVol))} kg volume` },
  ];
  $("#dash-cards").replaceChildren(...cards.map((c) =>
    h("div", { class: "macro-card " + (c.hero ? "hero" : c.tone || "") },
      h("span", { class: "label", html: c.icon || "" }, c.label),
      h("p", { class: "macro-num" },
        c.value == null ? "—" : c.fmt(c.value),
        c.unit ? h("small", {}, " " + c.unit) : null),
      c.bar != null ? h("div", { class: "bar" },
        h("div", { class: "bar-fill" + (c.barOver ? " over" : ""), style: `width:${c.bar}%` })) : null,
      c.spark ? h("div", { class: "kpi-spark" }, c.spark) : null,
      h("p", { class: "remain" },
        c.delta != null ? h("span", { class: "kpi-delta " + (c.delta > 0 ? "up" : c.delta < 0 ? "down" : "flat") },
          (c.delta > 0 ? "▲ " : c.delta < 0 ? "▼ " : "") + fmtNum(Math.abs(c.delta)) + " kg") : null,
        c.delta != null ? " · " : null,
        c.sub)
    )));

  // nutrition
  $("#dash-nutrition-chart").replaceChildren(dashBars(
    nutritionDays.map((d, i) => ({
      label: dashShort(d),
      value: macroSet.has(d) && macroSummaries[i] ? macroSummaries[i].consumed.kcal : null,
      dim: !macroSet.has(d),
    })),
    { target: goals.kcal, targetLabel: "goal", empty: `No nutrition logged in the last ${R} days.` }));
  const logged = macroSummaries.filter((s) => s && s.consumed.kcal > 0);
  const avg = (key) => logged.length ? round1(logged.reduce((a, s) => a + s.consumed[key], 0) / logged.length) : null;
  $("#dash-nutrition-stats").replaceChildren(...dashTiles([
    { label: "Avg kcal", value: avg("kcal") },
    { label: "Avg protein", value: avg("protein"), unit: "g" },
    { label: "Avg carbs", value: avg("carbs"), unit: "g" },
    { label: "Avg fat", value: avg("fat"), unit: "g" },
    { label: "Days logged", value: logged.length, unit: `/${R}` },
  ]));

  // training
  $("#dash-training-chart").replaceChildren(dashBars(
    workoutSummaries.map((s) => ({ label: dashShort(s.date), value: s.volume })),
    { empty: `No training logged in the last ${R} days.` }));
  const ringEntries = Object.entries(byTarget).sort((a, b) => b[1] - a[1])
    .map(([t, v]) => ({ label: t, value: v, color: targetColor(t) }));
  $("#dash-training-ring").replaceChildren(dashDonut(ringEntries));
  const legendCols = [];
  for (let i = 0; i < ringEntries.length; i += 5) {
    legendCols.push(h("ul", { class: "dash-legend-col" },
      ...ringEntries.slice(i, i + 5).map((e) => h("li", {},
        h("span", { class: "dot", style: `background:${e.color}` }),
        h("span", { class: "name" }, e.label),
        h("span", { class: "vol" }, `${fmtNum(e.value)} kg · ${totalVol ? Math.round((e.value / totalVol) * 100) : 0}%`)))));
  }
  $("#dash-training-legend").replaceChildren(...(legendCols.length
    ? legendCols
    : [h("p", { class: "empty" }, "No training volume yet.")]));
  $("#dash-training-stats").replaceChildren(...dashTiles([
    { label: "Sessions", value: workoutSummaries.length },
    { label: "Sets", value: totalSets },
    { label: "Volume", value: round1(totalVol), unit: "kg" },
    { label: "PRs", value: prs.length },
  ]));

  // health
  const stepBars = nutritionDays.map((d, i) => ({
    label: dashShort(d),
    value: stepVals[i],
    dim: !(fitDays[i] && fitDays[i].synced),
  }));
  $("#dash-steps-chart").replaceChildren(dashBars(stepBars,
    { empty: `No activity synced in the last ${R} days — sync FitTrack.` }));
  const weightPoints = weights.map((f) => ({ label: dashShort(f.date), value: f.weight_kg }));
  $("#dash-weight-chart").replaceChildren(dashLine(weightPoints));
  const sleepList = fitDays.filter((f) => f && f.synced && f.sleep_minutes_asleep != null);
  $("#dash-health-stats").replaceChildren(...dashTiles([
    { label: "Avg steps", value: stepsLogged.length ? round1(stepsLogged.reduce((a, b) => a + b, 0) / stepsLogged.length) : null },
    { label: "Sleep", value: sleepList.length ? round1(sleepList.reduce((a, f) => a + f.sleep_minutes_asleep, 0) / sleepList.length / 60) : null, unit: "h" },
    { label: "Weight change", value: weightDelta, unit: "kg" },
  ]));
}

function syncDashRangeUI() {
  for (const b of document.querySelectorAll("#dash-range .range-chip")) {
    if (Number(b.dataset.range) === state.dashRange) b.setAttribute("aria-pressed", "true");
    else b.removeAttribute("aria-pressed");
  }
  for (const chip of document.querySelectorAll(".dash-period")) {
    chip.textContent = `Last ${state.dashRange} days`;
  }
}

function setDashRange(days) {
  state.dashRange = days;
  syncDashRangeUI();
  loadDashboard();
}

$("#dash-range").addEventListener("click", (ev) => {
  const btn = ev.target.closest(".range-chip");
  if (!btn || Number(btn.dataset.range) === state.dashRange) return;
  setDashRange(Number(btn.dataset.range));
});

async function loadDashboard() {
  $("#topbar-date").textContent = todayStr();
  syncDashRangeUI();
  try {
    const days = lastNDays(state.dashRange);
    const [goals, trackedMacro, workouts, prs, roadmap] = await Promise.all([
      api("/goals"),
      api("/days"),
      liftApi("/workouts"),
      liftApi("/prs"),
      fetch("/coaching/roadmap").then((r) => r.json()).catch(() => null),
    ]);
    const macroSet = new Set(trackedMacro);
    const workoutSet = new Set(workouts);
    const [macroSummaries, fitDays, workoutSummaries] = await Promise.all([
      Promise.all(days.map((d) => api(`/days/${d}/summary`).catch(() => null))),
      Promise.all(days.map((d) => fitApi(`/${d}`).catch(() => null))),
      Promise.all(days.filter((d) => workoutSet.has(d))
        .map((d) => liftApi(`/workouts/${d}/summary`).catch(() => null))),
    ]);
    renderRoadmap(roadmap);
    renderDashboard({ nutritionDays: days, macroSet, macroSummaries, goals, fitDays, workoutSummaries, prs, roadmap });
  } catch (e) {
    toast(e.message, "error");
  }
}

/* ---------- init ---------- */

showView("macro");
