import { art, icon } from "./art.js";

export const $ = (selector, root = document) => root.querySelector(selector);
export const state = { cards: [], byKey: new Map(), parents: new Map(), types: {}, demo: false };
export const drawer = $("#drawer"), task = $("#task");

const secret = location.hash.slice(1) || sessionStorage.getItem("wardrobe");
if (location.hash) {
  sessionStorage.setItem("wardrobe", secret);
  history.replaceState(null, "", "/");
}

export async function request(action, data = {}) {
  const r = await fetch("/api/" + action, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Wardrobe": secret || "" },
    body: JSON.stringify(data)
  });
  if (r.status === 403) throw Error("Open the private link printed by Wardrobe in your terminal.");
  const value = await r.json();
  if (!r.ok) throw Error(value.error || "Could not complete this action.");
  return value;
}

export async function refresh() {
  const data = await request("list");
  Object.assign(state, data);
  rebuild();
}

export function replaceCard(c) {
  const { local, history, ...summary } = c;
  const fresh = { ...summary, tags: local.tags, sources: local.sources, acquired: local.acquired,
    fileCount: local.files.length, lastEdit: history[0].summary,
    fileNames: local.files.map(p => p.split(/[\\/]/).filter(Boolean).at(-1)),
    editText: history.filter(h => h.revision > 1)
      .flatMap(h => [h.summary, h.project, h.version, h.test, h.next]).join(" ") };
  const index = state.cards.findIndex(x => x.entry.key === c.entry.key);
  if (index < 0) state.cards.unshift(fresh);
  else state.cards[index] = fresh;
  rebuild();
}

function rebuild() {
  state.byKey = new Map(state.cards.map(c => [c.entry.key, c]));
  state.parents.clear();
  state.sections = new Map();
  for (const [section, types] of Object.entries(state.types)) {
    for (const type of types) state.sections.set(type, section);
  }
  for (const c of state.cards) {
    if (c.kind !== "group") continue;
    for (const key of c.entry.items.concat(c.entry.groups)) {
      if (!state.parents.has(key)) state.parents.set(key, []);
      state.parents.get(key).push(c);
    }
  }
}

export function node(tag, cls = "", ...children) {
  const x = document.createElement(tag);
  if (cls) x.className = cls;
  for (const child of children.flat()) {
    if (child !== null && child !== false && child !== undefined) x.append(child);
  }
  return x;
}

export function button(text, fn, name, cls = "") {
  const el = node("button", cls, name && icon(name), text);
  el.type = "button";
  el.addEventListener("click", fn);
  return el;
}

export function iconButton(text, fn, name) {
  const el = button("", fn, name, "icon-only flat");
  el.setAttribute("aria-label", text);
  el.title = text;
  return el;
}

export function select(label, values, current = "", fn) {
  const s = node("select");
  s.setAttribute("aria-label", label);
  for (const pair of values) {
    const [v, text] = Array.isArray(pair) ? pair : [pair, pair];
    s.add(new Option(text, v));
  }
  s.value = current;
  if (fn) s.onchange = () => fn(s.value);
  return s;
}

export function dateLabel(iso) {
  return new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

export function notice(message) {
  const box = $("#notice");
  (task.open ? task : drawer.open ? drawer : document.body).append(box);
  box.textContent = message;
  clearTimeout(notice.timer);
  notice.timer = setTimeout(() => { box.textContent = ""; }, 4500);
}

export async function copy(value) {
  try {
    await navigator.clipboard.writeText(value);
    notice("Copied");
  } catch {
    notice("Select the text to copy it.");
  }
}

export function closeDialog(d) {
  if (d.contains($("#notice"))) document.body.append($("#notice"));
  d.close();
  d.replaceChildren();
}

export function openDialog(d, title, contents, back) {
  const heading = node("h2", "", title);
  heading.id = d.id + "-title";
  const close = iconButton("Close", () => closeDialog(d), "close");
  const top = node("div", "dialog-top", back && iconButton("Back", back, "back"), heading, close);
  if (d.contains($("#notice"))) document.body.append($("#notice"));
  d.replaceChildren(top, contents);
  if (!d.open) d.showModal();
  d.scrollTop = 0;
  close.focus({ preventScroll: true });
}

export function variants(c) {
  const e = c.entry;
  if (c.kind !== "group") return e.fits.map(f => f.base).join(", ");
  const keys = new Set(e.items), pending = new Set(e.groups);
  for (const k of pending) {
    const child = state.byKey.get(k)?.entry;
    child?.items.forEach(i => keys.add(i));
    child?.groups.forEach(i => pending.add(i));
  }
  return keys.size + (keys.size === 1 ? " piece" : " pieces");
}

// Extend a uniform studio backdrop into the gutters without cropping a full outfit.
function extendBackdrop(frame, img) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 2;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.imageSmoothingEnabled = false;
  for (const x of [0, 1]) {
    for (const y of [0, 1]) {
      ctx.drawImage(img, x * (img.naturalWidth - 1), y * (img.naturalHeight - 1), 1, 1, x, y, 1, 1);
    }
  }
  const pixels = ctx.getImageData(0, 0, 2, 2).data;
  if (pixels[3] < 253 || pixels.some((v, i) => Math.abs(v - pixels[i % 4]) > 5)) return;
  const [r, g, b] = pixels;
  frame.style.backgroundColor = "rgb(" + [r, g, b].join(",") + ")";
}

export function photo(c, cls = "") {
  const { entry: e } = c;
  const image = e.thumbnail || e.cover;
  const demoArt = state.demo && e.key?.startsWith("sample.");
  const frame = node("div", "picture " + cls);
  if (image) {
    const img = node("img");
    img.alt = "";
    if (c.kind !== "group") img.loading = "lazy";
    if (c.kind === "group") img.onload = () => extendBackdrop(frame, img);
    img.src = image;
    frame.append(img);
    if (c.tags?.includes("Mesh preview") || c.local?.tags.includes("Mesh preview")) {
      frame.title = "Studio preview of the mesh. Colors are illustrative.";
    }
  } else if (demoArt) {
    frame.append(art(e.key.slice(7)));
    frame.classList.add("art");
  } else {
    const section = c.kind === "group" ? "Sets" : state.sections.get(e.category) || "Resources";
    frame.classList.add("empty-art", section);
    frame.append(icon(e.category || section), node("small", "", e.category || "Set"));
  }
  return frame;
}

export function card(c, open, cls = "") {
  const e = c.entry, isGroup = c.kind === "group";
  const block = button("", () => open(e.key), null, "card " + cls);
  const media = photo(c);
  const info = node("div", "caption", node("strong", "", e.title));
  const text = isGroup ? variants(c) : [e.creator, e.category].filter(Boolean).join(" · ");
  info.append(node("small", "", text));
  if (isGroup && c.entry.groups.length) media.append(node("span", "stack", icon("Sets")));
  if (e.fits?.some(f => f.status !== "planned")) {
    const badge = node("span", "fit-mark", icon("fit"));
    badge.title = "Fitted for " + variants(c);
    media.append(badge);
  }
  block.title = e.title + "\n" + text;
  block.append(media, info);
  return block;
}
