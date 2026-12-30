import { $, state, node, card, photo, button, select, refresh, notice, drawer, task } from "./common.js";
import { icon } from "./art.js";
import { inspect, create, transfers } from "./editor.js";

const view = { area: "Library", query: "", category: "", filter: "", sort: "featured", limit: 72 };
const search = $("#search");
const clean = value => value.toLowerCase().normalize("NFKC").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
const show = key => inspect(key);
const items = () => state.cards.filter(c => c.kind === "item");
const sets = () => state.cards.filter(c => c.kind === "group");
const featured = c => !!(c.entry.cover || c.entry.thumbnail || (state.demo && c.entry.key.startsWith("sample.")));

function navRow(label, iconName, area, total) {
  const b = button(label, () => navigate(area), iconName);
  if (area === view.area) b.setAttribute("aria-current", "page");
  b.append(node("small", "", total));
  return b;
}

function drawNav() {
  const all = items();
  const nav = $("nav");
  nav.replaceChildren(navRow("Library", "Library", "Library", all.length),
    navRow("Outfits & sets", "Sets", "Outfits", sets().length),
    navRow("Edit history", "history", "Edits", state.cards.filter(c => c.lastRevision).length),
    node("h3", "eyebrow", "Categories"));
  for (const area of Object.keys(state.types)) {
    const count = all.filter(c => state.sections.get(c.entry.category) === area).length;
    nav.append(navRow(area, area, area, count));
  }
  nav.append(node("h3", "eyebrow", "Sources"),
    navRow("Linked files", "file", "Files", state.cards.filter(c => c.fileCount > 0).length),
    navRow("Receipts", "receipt", "Receipts", state.cards.filter(receipt).length),
    navRow("Installed", "storage", "Installed", state.cards.filter(installed).length));
  $("#location").textContent = state.demo ? "Demo library" : "Local library";
  $("#location-note").textContent = state.demo ? "Resets on exit" : "Stored on this computer";
  $("#mode").textContent = state.demo ? "Demo" : "";
}

const receipt = c => c.sources.some(s => /receipt/i.test(s));
const installed = c => c.sources.includes("Installed package");

function selected(c) {
  if (view.area === "Outfits") return c.kind === "group";
  if (view.area === "Edits") return Boolean(c.lastRevision);
  if (view.area === "Files") return c.fileCount > 0;
  if (view.area === "Receipts") return receipt(c);
  if (view.area === "Installed") return installed(c);
  return view.area === "Library" || state.sections.get(c.entry.category) === view.area;
}

function matching(c) {
  if (!selected(c)) return false;
  if (view.category && view.category !== c.entry.category) return false;
  if (view.filter === "photos" && !featured(c)) return false;
  if (view.filter === "no-file" && c.fileCount) return false;
  if (view.filter === "fitted" && !c.entry.fits?.some(f => f.status !== "planned")) return false;
  if (view.filter.startsWith("base:") && !c.entry.fits?.some(f => f.base === view.filter.slice(5))) return false;
  if (view.filter.startsWith("source:") && !c.sources.includes(view.filter.slice(7))) return false;
  if (!view.query) return true;
  return view.query.split(" ").every(word => c.words.includes(word));
}

function index() {
  for (const c of state.cards) {
    const e = c.entry;
    const parents = state.parents.get(e.key) || [];
    const members = [...e.items || [], ...e.groups || []].map(k => state.byKey.get(k)?.entry.title);
    c.words = clean([e.title, e.key, e.creator, e.category, e.stockVersion, e.notes, c.editText, ...c.tags, ...c.sources, ...c.fileNames,
      ...parents.map(p => p.entry.title), ...members, ...(e.fits || []).flatMap(f => [f.base, f.revision, f.notes])].join(" "));
  }
}

const lastChange = c => view.area === "Edits" ? c.editedAt : c.updated;
const sorters = {
  featured: (a, b) => Number(featured(b)) - Number(featured(a)),
  az: (a, b) => a.entry.title.localeCompare(b.entry.title),
  newest: (a, b) => lastChange(b).localeCompare(lastChange(a)),
  purchase: (a, b) => b.acquired.localeCompare(a.acquired)
};

function navigate(area) {
  Object.assign(view, { area, query: "", category: "", filter: "", limit: 72, sort: area === "Edits" ? "newest" : "featured" });
  search.value = "";
  document.body.classList.remove("nav-open");
  window.scrollTo(0, 0);
  drawNav();
  draw();
}

function change(key, v) {
  view[key] = v;
  view.limit = 72;
  draw();
}

function filterControls() {
  const boxes = node("div", "controls");
  const inScope = state.cards.filter(selected);
  const categories = [...new Set(inScope.map(c => c.entry.category).filter(Boolean))].sort();
  const bases = [...new Set(inScope.flatMap(c => c.entry.fits?.map(f => f.base) || []))].sort();
  const sources = [...new Set(inScope.flatMap(c => c.sources))].sort();
  if (categories.length > 1) {
    boxes.append(select("Category", [["", "All categories"], ...categories], view.category, v => change("category", v)));
  }
  const labels = [["", "All items"], ["photos", "With pictures"], ["no-file", "No linked file"]];
  if (bases.length) labels.push(["fitted", "Fitted"], ...bases.map(b => ["base:" + b, "Fit · " + b]));
  labels.push(...sources.map(s => ["source:" + s, s]));
  boxes.append(select("Filter", labels, view.filter, v => change("filter", v)),
    select("Sort by", [["featured", "Pictures first"], ["az", "A to Z"], ["newest", "Recently updated"],
      ["purchase", "Purchase date"]], view.sort, v => change("sort", v)));
  return boxes;
}

function empty() {
  const e = node("div", "empty", icon(state.cards.length ? "search" : "mark"));
  if (state.cards.length) {
    e.append(node("h2", "", "No matches"), node("p", "", "Try a shorter name or clear the current filters."),
      button("Clear filters", () => navigate("Library")));
  } else {
    e.append(node("h2", "", "Start your library"), node("p", "", "Save a piece on its own or bring in an existing catalog."),
      node("div", "actions", button("Add an item", () => create("item"), "plus", "primary"),
        button("Import catalog", transfers, "upload")));
  }
  return e;
}

function setStrip(groups) {
  const title = node("h2", "", "Outfits & sets", node("span", "count", groups.length));
  const head = node("div", "section", title, button("View all", () => navigate("Outfits"), "right", "link reverse"));
  const row = node("div", "sets-grid");
  const top = groups.slice().sort((a, b) => Number(state.parents.has(a.entry.key)) - Number(state.parents.has(b.entry.key)));
  for (const c of top.slice(0, 4)) row.append(card(c, show, "set-card"));
  return node("section", "strip", head, row);
}

function recent(list) {
  const rows = node("div", "recent");
  for (const c of list.slice(0, view.limit)) {
    const r = button("", () => show(c.entry.key), null, "recent-row");
    const info = node("div", "", node("strong", "", c.entry.title), node("small", "", c.lastEdit || "Updated record"));
    r.append(photo(c), info, node("span", "count", "r" + c.lastRevision),
      node("small", "", new Date(c.editedAt).toLocaleDateString()), icon("right"));
    rows.append(r);
  }
  return rows;
}

function grid(list, panel, offset = 0) {
  const cards = offset ? $(".grid", panel) : node("div", "grid");
  for (const c of list.slice(offset, view.limit)) cards.append(card(c, show));
  if (!offset) panel.append(cards);
  if (list.length > view.limit) {
    const more = button("Show more (" + (list.length - view.limit) + ")", () => {
      const start = view.limit;
      view.limit += 72;
      more.remove();
      grid(list, panel, start);
      cards.children[start]?.focus({ preventScroll: true });
    }, "plus", "more");
    panel.append(more);
  }
}

function draw() {
  const home = view.area === "Library" && !view.query && !view.filter && !view.category;
  const label = { Library: "Library", Outfits: "Outfits & sets", Edits: "Edit history", Files: "Linked files" };
  const title = view.query ? "Search results" : label[view.area] || view.area;
  document.title = title + " · Wardrobe";
  const results = $("#results");
  const list = state.cards.filter(matching).sort(sorters[view.sort]);
  const groups = list.filter(c => c.kind === "group");
  const pieces = list.filter(c => c.kind === "item");
  const showStrip = home && groups.length > 0;
  const visible = home ? pieces : list;
  const head = node("h1", "", title);
  const intro = $("#intro");
  intro.replaceChildren(head);
  intro.append(button("New set", () => create("group"), "plus", "neutral"));
  results.replaceChildren();
  if (showStrip) results.append(setStrip(groups));
  const count = node("span", "count", visible.length);
  const subtitle = home ? "Items" : view.area === "Outfits" ? "Sets" : "Results";
  if (state.cards.length) results.append(node("div", "section item-head", node("h2", "", subtitle, count), filterControls()));
  if (!visible.length && !showStrip) results.append(empty());
  else if (view.area === "Edits") {
    results.append(recent(visible));
    if (view.limit < visible.length) results.append(button("Show more", () => { view.limit += 72; draw(); }, "plus", "more"));
  } else grid(visible, results);
}

function redraw() {
  index();
  drawNav();
  draw();
}

for (const el of document.querySelectorAll("[data-icon]")) el.prepend(icon(el.dataset.icon));
$("#add").onclick = () => create("item", view.category || state.types[view.area]?.[0]);
$("#transfer").onclick = transfers;
$("#toggle").onclick = () => document.body.classList.toggle("nav-open");
$("#main").addEventListener("click", () => document.body.classList.remove("nav-open"));
search.oninput = () => { change("query", clean(search.value)); window.scrollTo(0, 0); };
document.addEventListener("keydown", e => {
  if (e.key === "Escape") document.body.classList.remove("nav-open");
  if (drawer.open || task.open || document.activeElement === search || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === "/") { e.preventDefault(); search.focus(); }
});
document.addEventListener("relist", redraw);
document.addEventListener("visibilitychange", async () => {
  if (!document.hidden && !drawer.open && !task.open) {
    try { await refresh(); redraw(); } catch (error) { notice(error.message); }
  }
});
try { await refresh(); redraw(); } catch (error) { $("#loading").textContent = error.message; }
