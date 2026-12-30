import { $, state, node, button, iconButton, select, request, photo, card, variants, refresh,
  openDialog, closeDialog, drawer, task, dateLabel, notice, copy, replaceCard } from "./common.js";
import { icon } from "./art.js";

const titleCase = v => v[0].toUpperCase() + v.slice(1);
const listOf = (s, sep = ",") => s.split(sep).map(x => x.trim()).filter(Boolean);
const fileLinks = value => listOf(value, "\n").map(s => s.replace(/^"(.*)"$/, "$1")).filter(Boolean);
const statuses = ["planned", "fitted", "tested"].map(s => [s, titleCase(s)]);
const field = (label, control) => node("label", "field", node("span", "", label), control);
const heading = text => node("h3", "minor", text);
const note = text => node("p", "muted", text);
const pair = (...fields) => node("div", "pair", ...fields);

function input(value = "", placeholder = "", maxLength = 120, rows = 0) {
  const control = node(rows ? "textarea" : "input");
  if (rows) control.rows = rows;
  control.value = value;
  control.placeholder = placeholder;
  control.maxLength = maxLength;
  return control;
}

function suggestions(control, values) {
  const data = node("datalist");
  data.id = "choices-" + crypto.randomUUID();
  for (const value of [...new Set(values.filter(Boolean))].sort()) data.append(new Option(value));
  control.setAttribute("list", data.id);
  return node("div", "", control, data);
}

function fold(label, ...contents) {
  return node("details", "fold", node("summary", "", label), ...contents);
}

function form(title, label, action, large = false) {
  task.classList.toggle("large", large);
  const el = node("form");
  const body = node("div", "form-body");
  const error = node("p", "error");
  error.setAttribute("role", "alert");
  const save = node("button", "primary", label);
  save.type = "submit";
  const cancel = button("Cancel", () => closeDialog(task), null, "flat");
  el.append(body, node("footer", "", error, cancel, save));
  el.onsubmit = async event => {
    event.preventDefault();
    if (save.disabled) return;
    error.textContent = "";
    save.disabled = true;
    try {
      await action();
    } catch (e) {
      error.textContent = e.message;
    } finally {
      save.disabled = false;
    }
  };
  el.addEventListener("invalid", e => {
    const parent = e.target.closest("details");
    if (parent) parent.open = true;
  }, true);
  openDialog(task, title, el);
  return { body, save, error };
}

async function relist() {
  await refresh();
  document.dispatchEvent(new Event("relist"));
}

async function changed(result, message, section = "Overview") {
  replaceCard(result);
  document.dispatchEvent(new Event("relist"));
  closeDialog(task);
  show(result, [], section);
  notice(message);
}

let requestId = 0;
export async function inspect(key, stack = []) {
  const id = ++requestId;
  try {
    const detail = await request("detail", { key });
    if (id === requestId) show(detail, stack, "Overview");
  } catch (error) { notice(error.message); }
}

function show(c, stack, tab) {
  const e = c.entry;
  const parent = stack.at(-1);
  const next = k => inspect(k, stack.concat([e.key]));
  const content = node("div", "detail");
  const lead = node("div", "detail-lead", photo(c));
  const title = c.kind === "group" ? variants(c) : [e.category, e.creator].filter(Boolean).join(" · ");
  const identity = button(e.key, () => copy(e.key), "copy", "identity flat reverse");
  identity.title = "Copy item key";
  const label = node("div", "identity-block", node("strong", "", title), identity);
  if (e.stockVersion) label.append(node("small", "", "Stock " + e.stockVersion));
  const credit = c.local.tags.find(t => renderLabels.has(t));
  if (credit) label.append(node("small", "", renderLabels.get(credit)));
  if (e.sourceUrl) {
    const link = node("a", "", "Store page", icon("external"));
    link.href = e.sourceUrl;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    label.append(link);
  }
  lead.append(label);
  const actions = node("div", "actions", button("Log edit", () => record(c), "plus", "primary"),
    button("Edit details", () => edit(c), "edit"));
  const tabs = node("div", "tabs"), panel = node("div", "tab-content");
  const sections = {
    Overview: () => overview(c, next),
    Sources: () => sources(c, next),
    History: () => historyView(c)
  };
  function activate(name) {
    for (const b of tabs.children) b.setAttribute("aria-pressed", String(b.textContent === name));
    panel.replaceChildren(sections[name]());
  }
  for (const name of Object.keys(sections)) tabs.append(button(name, () => activate(name), null, "flat"));
  activate(tab);
  content.append(lead, actions, tabs, panel);
  openDialog(drawer, e.title, content, parent && (() => inspect(parent, stack.slice(0, -1))));
}

function related(title, keys, next) {
  const block = node("div", "related", heading(title));
  for (const k of keys) {
    const c = state.byKey.get(k);
    if (!c) continue;
    const b = button("", () => next(k), null, "row-link");
    b.append(photo(c), node("span", "", c.entry.title), icon("right"));
    block.append(b);
  }
  return block;
}

function overview(c, next) {
  const e = c.entry, parents = state.parents.get(e.key);
  const panel = node("div", "column");
  const event = c.history.find(h => h.revision === c.lastRevision);
  if (event) {
    panel.append(node("section", "last-edit", node("strong", "", "Last edit"), node("p", "", event.summary),
      event.next && node("small", "", "Next · " + event.next)));
  }
  if (e.notes) panel.append(node("p", "pre", e.notes));
  if (e.fits?.length) {
    panel.append(heading("Fits"));
    for (const fit of e.fits) {
      panel.append(node("div", "fit", node("div", "section", node("strong", "", fit.base),
        node("small", "", [fit.revision, titleCase(fit.status)].filter(Boolean).join(" · "))),
      fit.notes && node("p", "pre", fit.notes)));
    }
  }
  if (e.groups?.length) panel.append(related("Nested sets", e.groups, next));
  if (e.items?.length) {
    panel.append(heading("Pieces"), node("div", "parts", e.items.map(k => state.byKey.get(k)).filter(Boolean)
      .map(x => card(x, next))));
  }
  if (parents?.length) panel.append(related("Included in", parents.map(x => x.entry.key), next));
  if (c.local.tags.length) panel.append(node("div", "labels", c.local.tags.map(t => node("span", "", t))));
  if (!panel.childElementCount) panel.append(note("Add fit details or log your first edit."));
  return panel;
}

function sources(c, next) {
  const l = c.local;
  const block = node("div", "column");
  block.append(note("Private to this library. Catalog exports leave out sources and history."));
  if (l.acquired) block.append(node("strong", "", "Acquired " + l.acquired));
  if (l.sources.length) block.append(node("div", "labels", l.sources.map(t => node("span", "", t))));
  if (l.context) block.append(node("p", "pre", l.context));
  const parents = state.parents.get(c.entry.key) || [];
  if (parents.length) block.append(related("Parent sets", parents.map(p => p.entry.key), next));
  block.append(heading("Linked files and folders"));
  if (!l.files.length) block.append(note("No local files linked."));
  for (const p of l.files) {
    const row = button(p, () => copy(p), "copy", "path flat reverse");
    row.title = "Copy path";
    block.append(row);
  }
  return block;
}

function historyView(c) {
  const block = node("div", "timeline");
  for (const event of c.history) {
    const meta = ["r" + event.revision, event.project, event.version, dateLabel(event.date)].filter(Boolean);
    const item = node("article", "", node("small", "", meta.join(" · ")), node("strong", "pre", event.summary));
    if (event.test) item.append(heading("Checked"), node("p", "pre", event.test));
    if (event.next) item.append(heading("Next"), node("p", "pre", event.next));
    if (event.links?.length) {
      const links = event.links.map(path => node("p", "pre", path));
      item.append(fold("Linked paths", ...links));
    }
    if (event.artifacts?.length) {
      const files = event.artifacts.map(f => node("div", "artifact", node("p", "pre", f.path),
        node("code", "", "SHA-256 · " + f.sha256)));
      item.append(fold("Files at this revision", ...files));
    }
    if (event.revision < c.revision) {
      item.append(button("Restore details", () => restore(c, event), "history", "link"));
    }
    block.append(item);
  }
  return block;
}

function restore(c, event) {
  const { body } = form("Restore revision " + event.revision + "?", "Restore", async () => {
    const saved = await request("restore", { key: c.entry.key, revision: c.revision, at: event.revision });
    await changed(saved, "Details restored", "History");
  });
  body.append(node("strong", "", event.summary), note("Creates a new revision with the saved details, picture and file links. The files on disk and all later history stay intact."));
}

function record(c) {
  const summary = input("", "What changed and why?", 1200, 3);
  summary.required = true;
  const version = input("", "Optional");
  const project = input("", "Project or scene", 160);
  const tested = input("", "How did it look? What still needs testing?", 1800, 2);
  const todo = input("", "Where to pick up next time", 1800, 2);
  const files = input("", "Paste one file or folder path per line", 100000, 3);
  const base = input("", "Base name");
  const status = select("Fit status", [["", "Keep status"], ...statuses]);
  const { body } = form("Log edit", "Save edit", async () => {
    const result = await request("record", { key: c.entry.key, revision: c.revision, base: base.value,
      status: status.value, links: fileLinks(files.value), event: { summary: summary.value, project: project.value,
        version: version.value, test: tested.value, next: todo.value } });
    await changed(result, "Edit recorded", "History");
  });
  body.append(node("strong", "", c.entry.title), field("Edit", summary),
    pair(field("Project", project), field("Revision", version)), field("Checked", tested), field("Next", todo));
  if (c.kind === "item") {
    body.append(fold("Update a fit", pair(field("Avatar base", suggestions(base, baseNames())), field("Status", status)),
      note("Fill in a base to save this revision on its fit. A new base starts as planned.")));
  }
  body.append(fold("Link files", field("File paths", files),
    note("Saved privately with this edit. The editor only stores the paths.")));
  summary.focus();
}

function baseNames() {
  return state.cards.flatMap(c => c.entry.fits?.map(f => f.base) || []);
}

function fitControls(fits) {
  const block = node("div", "fit-forms");
  const rows = [];
  function add(f = {}) {
    const base = input(f.base);
    base.required = true;
    const version = input(f.revision, "", 80);
    const status = select("Fit status", statuses, f.status || "planned");
    const notes = input(f.notes, "Optional", 1200, 2);
    const row = node("div", "fit-form");
    const controls = { base, version, status, notes };
    rows.push(controls);
    const remove = iconButton("Remove fit", () => { rows.splice(rows.indexOf(controls), 1); row.remove(); }, "trash");
    row.append(node("div", "section", field("Avatar base", suggestions(base, baseNames())), remove),
      pair(field("Revision", version), field("Status", status)), field("Fit notes", notes));
    block.append(row);
  }
  for (const f of fits) add(f);
  const buttonAdd = button("Add fit", () => add(), "plus", "link");
  return { el: fold("Fits (" + fits.length + ")", block, buttonAdd),
    read: () => rows.map(r => ({ base: r.base.value, revision: r.version.value, status: r.status.value, notes: r.notes.value })) };
}

function membership(entry) {
  const selected = new Set(entry.items.concat(entry.groups));
  const options = state.cards.filter(c => c.entry.key !== entry.key);
  const list = node("div", "picker");
  const search = input("", "Find a piece or a set");
  search.type = "search";
  const count = node("strong");
  const selectedOnly = button("Show selected", () => {
    only = !only;
    selectedOnly.textContent = only ? "Show all" : "Show selected";
    update();
  }, null, "link");
  let only = false;
  function update() {
    count.textContent = selected.size + " selected";
    const q = search.value.toLowerCase();
    const matches = options.filter(c => (!only || selected.has(c.entry.key)) &&
      [c.entry.key, c.entry.title, c.entry.creator].join(" ").toLowerCase().includes(q));
    matches.sort((a, b) => Number(selected.has(b.entry.key)) - Number(selected.has(a.entry.key)));
    list.replaceChildren();
    for (const c of matches) {
      const checkbox = node("input");
      checkbox.type = "checkbox";
      checkbox.checked = selected.has(c.entry.key);
      checkbox.onchange = () => {
        if (checkbox.checked) selected.add(c.entry.key);
        else selected.delete(c.entry.key);
        count.textContent = selected.size + " selected";
      };
      list.append(node("label", "pick", checkbox, photo(c), node("span", "", c.entry.title),
        node("small", "", c.entry.category || "Set")));
    }
    if (!matches.length) list.append(note("No pieces or sets match."));
  }
  search.oninput = update;
  update();
  return { el: node("div", "column", node("div", "section", count, selectedOnly), search, list),
    read: kind => [...selected].filter(k => state.byKey.get(k).kind === kind) };
}

async function encodeImage(file, group) {
  if (!["image/png", "image/jpeg", "image/webp"].includes(file.type) || file.size > 16000000) {
    throw Error("Choose a PNG, JPEG or WebP under 16 MB.");
  }
  const img = await createImageBitmap(file);
  try {
    for (let size = group ? 512 : 320; size >= 80; size = Math.floor(size * 0.77)) {
      const canvas = node("canvas");
      const ratio = Math.min(size / img.width, size / img.height, 1);
      canvas.width = Math.max(1, Math.round(img.width * ratio));
      canvas.height = Math.max(1, Math.round(img.height * ratio));
      canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
      for (const q of [0.9, 0.75, 0.58]) {
        const uri = canvas.toDataURL("image/webp", q);
        if (uri.startsWith("data:image/webp;") && uri.length <= (group ? 48000 : 18000)) return uri;
      }
    }
    throw Error("Could not make a small WebP in this browser.");
  } finally { img.close(); }
}

function photoControl(c, formState, clearPreview) {
  const attr = c.kind === "group" ? "cover" : "thumbnail";
  const picker = node("input");
  picker.type = "file";
  picker.accept = "image/png,image/jpeg,image/webp";
  picker.hidden = true;
  const line = node("div", "photo-control");
  function update(value) {
    c.entry[attr] = value;
    clearPreview();
    render();
  }
  function render() {
    line.replaceChildren(photo(c), button(c.entry[attr] ? "Replace image" : "Add image", () => picker.click(), "photo"), picker);
    if (c.entry[attr]) line.append(button("Remove", () => update(""), null, "link"));
  }
  picker.onchange = async () => {
    if (!picker.files[0]) return;
    formState.save.disabled = true;
    try {
      update(await encodeImage(picker.files[0], c.kind === "group"));
      formState.error.textContent = "";
    } catch (e) { formState.error.textContent = e.message; }
    finally { picker.value = ""; formState.save.disabled = false; }
  };
  render();
  return line;
}

function itemFields(e) {
  const creator = input(e.creator, "Creator name");
  const categories = [...new Set([e.category, ...Object.values(state.types).flat()].filter(Boolean))].sort();
  const category = select("Category", categories, e.category || "Other");
  const stock = input(e.stockVersion, "Optional", 80);
  const url = input(e.sourceUrl, "https://", 500);
  url.type = "url";
  const notes = input(e.notes, "Included in sync and catalog exports", 1200, 2);
  const fits = fitControls(e.fits);
  const form = node("div", "column", pair(field("Creator", suggestions(creator, state.cards.map(c => c.entry.creator))),
    field("Category", category)), pair(field("Store page", url), field("Stock version", stock)),
    field("Item notes", notes), fits.el);
  return { el: form, read: () => ({ creator: creator.value, category: category.value, stockVersion: stock.value,
    sourceUrl: url.value, notes: notes.value, fits: fits.read() }) };
}

function privateFields(local) {
  const skip = tag => ["local only", "removed on vrdex"].includes(tag.toLowerCase());
  const held = local.tags.filter(skip);
  const keep = node("input");
  keep.type = "checkbox";
  keep.checked = held.length > 0;
  const tagList = local.tags.filter(t => !skip(t));
  const tags = input(tagList.join(", "), "Separate tags with commas", 4000);
  const retention = node("label", "keep-local", keep, node("span", "", "Keep this card out of sync",
    node("small", "", "An existing copy on VRDex stays there. Catalog exports still include this card.")));
  retention.hidden = state.demo;
  function readTags() {
    const values = listOf(tags.value);
    if (!keep.checked || values.some(skip)) return values;
    return values.concat(held.length ? held : ["Local only"]);
  }
  const sources = input(local.sources.join(", "), "Store or archive", 4000);
  const acquired = input(local.acquired, "", 30);
  const files = input(local.files.join("\n"), "One file or folder path per line", 100000, 3);
  const context = input(local.context, "Private notes about this source or fit", 8000, 4);
  return { retention, el: fold("Private details", note("Stays in the local library."), field("Tags", tags),
    pair(field("Sources", sources), field("Acquired", acquired)), field("File links", files), field("Working notes", context)),
    clearPreview: () => {
      if (!local.tags.some(t => renderLabels.has(t))) return;
      local.tags = local.tags.filter(t => !renderLabels.has(t));
      tags.value = listOf(tags.value).filter(t => !renderLabels.has(t)).join(", ");
    },
    read: () => ({ tags: readTags(), sources: listOf(sources.value), acquired: acquired.value,
      files: fileLinks(files.value), context: context.value }) };
}

export function create(kind, category = "Other") {
  const entry = kind === "item" ? { title: "", category, fits: [] } : { title: "", groups: [], items: [] };
  edit({ entry, kind, revision: 0, local: { sources: [], files: [], tags: [] } });
}

function autoKey(title, kind) {
  const name = title.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 80);
  const key = (kind === "group" ? "set." : "item.") + (name || crypto.randomUUID().slice(0, 8));
  return state.byKey.has(key) ? key + "-" + crypto.randomUUID().slice(0, 6) : key;
}

function edit(source) {
  const c = structuredClone(source);
  const { kind, entry, revision } = c;
  const isSet = kind === "group";
  const label = isSet ? "set" : "item";
  const title = input(entry.title);
  title.required = true;
  const key = input(entry.key, "Generated from title");
  const metadata = isSet ? membership(entry) : itemFields(entry);
  const priv = privateFields(c.local);
  const message = input("", "Optional summary for the edit log", 1200);
  const actions = form((revision ? "Edit " : "New ") + label, revision ? "Save changes" : "Add " + label, async () => {
    const data = isSet ? { items: metadata.read("item"), groups: metadata.read("group") } : metadata.read();
    const result = await request("save", { kind, revision, local: priv.read(),
      entry: { ...entry, ...data, title: title.value, key: key.value.trim() || autoKey(title.value, kind) },
      summary: message.value.trim() || (revision ? "Updated " + label + " details" : "Added to library") });
    await changed(result, revision ? "Changes saved" : "Added to library");
  }, true);
  const body = actions.body;
  body.append(photoControl(c, actions, priv.clearPreview), field("Title", title), metadata.el, priv.el, priv.retention);
  if (revision) body.append(field("Change note", message));
  else body.append(fold("Custom key", field("Stable key", key)));
  title.focus();
}

async function download() {
  const data = await request("export");
  const url = URL.createObjectURL(new Blob([JSON.stringify(data)], { type: "application/json" }));
  const anchor = node("a");
  anchor.download = "catalog-" + new Date().toISOString().slice(0, 10) + ".json";
  anchor.href = url;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

function importReview(status, report) {
  const { items, groups, unchanged, different, fillable = [] } = report;
  const counts = [];
  if (items) counts.push(items === 1 ? "1 new item" : items + " new items");
  if (groups) counts.push(groups === 1 ? "1 new set" : groups + " new sets");
  if (unchanged) counts.push(unchanged + " already present");
  status.replaceChildren();
  if (counts.length) status.append(node("p", "", counts.join(" · ")));
  if (different.length) {
    const label = different.length === 1 ? "Keep 1 local version" : "Keep " + different.length + " local versions";
    status.append(fold(label, note("These details differ from the file."), ...recordNames(different)));
  }
  if (fillable.length) {
    status.append(fold("Matching records without images", ...recordNames(fillable)));
  }
  if (!status.childElementCount) status.append("This catalog is empty.");
}

function recordNames(keys) {
  return keys.map(key => {
    const title = state.byKey.get(key)?.entry.title;
    return node("p", "pre", title ? title + " · " + key : key);
  });
}

export function transfers() {
  task.classList.remove("large");
  const panel = node("div", "form-body");
  const result = node("div", "column");
  const backupResult = node("p", "pre");
  backupResult.setAttribute("role", "status");
  result.setAttribute("role", "status");
  const file = node("input");
  file.type = "file";
  file.accept = ".json,application/json";
  file.hidden = true;
  let incoming;
  function action(label, name, fn, message = result) {
    const b = button(label, async () => {
      b.disabled = true;
      try { await fn(); } catch (e) { message.textContent = e.message; }
      finally { b.disabled = false; }
    }, name);
    return b;
  }
  const fill = node("input");
  fill.type = "checkbox";
  const caption = node("span");
  const option = node("label", "pick", fill, caption);
  option.hidden = true;
  const apply = action("Import selection", "upload", async () => {
    const response = await request("import", { data: incoming, apply: true, fillImages: fill.checked });
    await relist();
    closeDialog(task);
    const changes = [[response.items, "item"], [response.groups, "set"], [response.filled?.length, "image"]]
      .filter(([count]) => count).map(([count, noun]) => count + " " + noun + (count === 1 ? "" : "s"));
    notice(changes.length ? "Added " + changes.join(", ") + "." : "Already up to date.");
  });
  apply.hidden = true;
  file.onchange = async () => {
    apply.hidden = true;
    option.hidden = true;
    fill.checked = false;
    if (!file.files[0]) return;
    choose.disabled = true;
    try {
      if (file.files[0].size > 64000000) throw Error("Choose a file under 64 MB.");
      incoming = JSON.parse(await file.files[0].text());
      const v = await request("import", { data: incoming });
      importReview(result, v);
      const count = v.fillable?.length || 0;
      option.hidden = !count;
      caption.textContent = count === 1 ? "Fill 1 missing image" : "Fill " + count + " missing images";
      fill.onchange = () => { apply.hidden = !(v.items + v.groups || fill.checked); };
      fill.onchange();
    } catch (e) { result.textContent = e.message; }
    file.value = "";
    choose.disabled = false;
  };
  const choose = button("Import", () => file.click(), "upload");
  panel.append(heading("Catalog"), note("Imports add missing keys. Exports include pictures, titles, notes and fits. Review before sharing."),
    node("div", "actions", choose, action("Export", "download", download)), file, result, option, apply,
    heading("Private backup"), note("Save the full database and edit history in your library’s Backups folder. Linked files stay in place."),
    action("Create backup", "storage", async () => {
      backupResult.textContent = "Backup saved\n" + (await request("backup")).path;
    }, backupResult), backupResult);
  openDialog(task, "Library files", panel);
}

const renderLabels = new Map([
  ["Mesh preview", "Mesh preview · Studio colors"],
  ["Poiyomi preview", "Unity · Authored Poiyomi materials"],
  ["Studio finish", "Unity · Textured in Poiyomi"],
  ["Estimated finish", "Unity · Some finishes estimated"]
]);
