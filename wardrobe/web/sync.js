import { $, state, node, button, request, drawer, task, openDialog, notice, refresh } from "./common.js";

const host = "https://vrdex.net";
const panel = $("#connection");
let latest;
let seen;
let polling = false;
let activePage;
let cancelPair;

function message(s) {
  if (!s.connected) return "Connect to VRDex";
  if (s.running) return "Syncing…";
  if (s.issue) return s.paused ? "Reconnect" : "Check connection";
  if (s.paused) return "Sync paused";
  if (s.conflicts.length) return "Review changes (" + s.conflicts.length + ")";
  if (!s.last) return "Preparing sync…";
  if (s.dirty) return "Changes pending";
  return "Up to date";
}

function update(s) {
  latest = s;
  $("#location").textContent = s.connected ? "VRDex" : "Local library";
  $("#location-note").textContent = message(s);
  panel.classList.toggle("connected", !!s.connected && !s.paused);
  panel.classList.toggle("attention", !!s.issue || !!s.conflicts.length);
  if (activePage === "overview" && task.open) {
    const summary = $("#sync-line", task);
    if (summary) summary.textContent = detail(s);
  }
}

function detail(s) {
  if (s.issue) return s.issue;
  if (s.running || s.paused || !s.last || !s.connected) return message(s);
  const when = new Date(s.last).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
  return "Last checked " + when;
}

function show(title, children, page = "detail", back = overview) {
  activePage = page;
  task.classList.remove("large");
  const body = node("div", "sync-body", ...children);
  openDialog(task, title, body, back);
  return body;
}

function link(label, path) {
  const a = node("a", "", label);
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  a.href = host + path;
  return a;
}

async function command(action, body = {}) {
  try {
    const s = await request("sync/" + action, body);
    update(s);
    overview();
  } catch (error) {
    notice(error.message);
  }
}

function forget() {
  show("Disconnect this computer?", [
    node("p", "", "Both libraries will keep their current items. This computer will forget its saved connection."),
    node("p", "", "To remove access on VRDex too, revoke Wardrobe desktop in ", link("Manage access", "/developers/tokens"), "."),
    node("div", "actions", button("Cancel", overview), button("Disconnect", () => command("forget"), null, "primary"))
  ]);
}

function overview() {
  const s = latest;
  if (!s) return;
  document.body.classList.remove("nav-open");
  const children = [];
  if (!s.connected) {
    children.push(node("h3", "", "Sync this library"),
      node("p", "", "Combine this library with your private VRDex Wardrobe. Changes sync when you open Wardrobe, after edits and every minute while it’s running."),
      node("p", "", "Item details, photos, fit notes and sets sync. File paths, sources, local tags and edit history stay here."),
      node("p", "", "To skip a card, open its editor and select “Keep this card out of sync”."),
      button("Connect to VRDex", connect, null, "primary"));
  } else {
    const line = node("p", "sync-time", detail(s));
    line.id = "sync-line";
    line.role = "status";
    children.push(node("div", "sync-summary", node("strong", "", s.paused ? "Paused" : "Automatic sync"), line));
    if (s.conflicts.length) {
      const choices = node("div", "sync-list", node("h3", "", "Changes to review"));
      for (const key of s.conflicts) {
        choices.append(button(state.byKey.get(key)?.entry.title || key, () => compare(key)));
      }
      children.push(choices);
    }
    if (!s.paused) children.push(node("p", "", "Checks for changes every minute while Wardrobe is open. Your local files and edit history stay on this computer."));
    const actions = node("div", "actions");
    if (s.issue && s.paused) actions.append(button("Reconnect", connect, null, "primary"));
    if (!s.paused) actions.append(button("Sync now", () => command("now"), null, "primary"));
    actions.append(button(s.paused ? "Resume" : "Pause", () => command(s.paused ? "resume" : "pause")));
    children.push(actions, node("div", "sync-links", link("Open VRDex", "/account/library"),
      link("Manage access", "/developers/tokens"), button("Disconnect", forget, null, "flat")));
  }
  show("VRDex sync", children, "overview", null);
}

function connect() {
  cancelPair?.();
  const nonce = Array.from(crypto.getRandomValues(new Uint8Array(16)), x => x.toString(16).padStart(2, "0")).join("");
  // Keep the opener until the account has confirmed this exact window and code.
  const child = window.open(host + "/account/library", "_blank");
  if (!child) return notice("Allow the sign-in window, then try again.");
  show("Confirm in VRDex", [
    node("p", "", "Sign in and check the account. Choose Connect only if VRDex shows this code."),
    node("strong", "sync-code", nonce.slice(0, 6).toUpperCase()),
    button("Cancel", () => { stop(); overview(); })
  ], "pair", null);
  const until = Date.now() + 180000;
  function stop() {
    window.clearInterval(timer);
    window.removeEventListener("message", receive);
    cancelPair = null;
  }
  function ping() {
    if (child.closed || Date.now() >= until) {
      stop();
      if (task.open && activePage === "pair") {
        overview();
        notice("Connection cancelled or expired.");
      }
      return;
    }
    child.postMessage({ type: "wardrobe.request", nonce }, host);
  }
  async function receive(event) {
    if (event.origin !== host || event.source !== child || event.data?.nonce !== nonce ||
        event.data.type !== "wardrobe.authorized" || !task.open || activePage !== "pair") return;
    stop();
    const { account, token } = event.data;
    let ok = false;
    try {
      const result = await request("sync/connect", { account, token });
      ok = true;
      update(result);
      if (activePage === "pair" && task.open) overview();
    } catch (error) {
      if (activePage === "pair" && task.open) overview();
      notice(error.message);
    } finally {
      child.postMessage({ type: "wardrobe.received", nonce, ok }, host);
    }
  }
  const timer = window.setInterval(ping, 850);
  cancelPair = stop;
  window.addEventListener("message", receive);
}

function display(field, value) {
  if (!value || !value.length) return node("span", "muted", "Empty");
  if (field === "thumbnail" || field === "cover") {
    const img = node("img");
    img.alt = "Saved picture";
    img.src = value;
    return img;
  }
  if (field === "fits") return node("div", "", value.map(f =>
    node("p", "", [f.base, f.revision, f.status, f.notes].filter(Boolean).join(" · "))));
  if (Array.isArray(value)) return node("div", "", value.map(k => state.byKey.get(k)?.entry.title || k).join(", "));
  return node("p", "", value);
}

async function compare(key) {
  try {
    const diff = await request("sync/difference", { key });
    if (!task.open || activePage !== "overview") return;
    const labels = { sourceUrl: "Store link", stockVersion: "Stock version", thumbnail: "Picture" };
    const columns = node("div", "sync-diff");
    for (const [choice, name] of [["local", "Local"], ["cloud", "VRDex"]]) {
      const col = node("div", "sync-option", node("h3", "", name));
      for (const field of diff.fields) {
        col.append(node("small", "", labels[field] || field[0].toUpperCase() + field.slice(1)), display(field, diff[choice][field]));
      }
      col.append(button("Keep " + name, () => command("resolve", {
        choice, key, revision: diff.revision, version: diff.version
      })));
      columns.append(col);
    }
    show(diff.title, [node("p", "", "Both copies changed. Choose which values to keep for the fields below."), columns]);
  } catch (error) {
    notice(error.message);
  }
}

async function check() {
  if (polling || document.hidden) return;
  polling = true;
  try {
    const next = await request("sync/status");
    const changed = latest && (latest.paused !== next.paused || latest.connected !== next.connected ||
      latest.conflicts.join("|") !== next.conflicts.join("|") || Boolean(latest.issue) !== Boolean(next.issue));
    update(next);
    if (task.open && activePage === "overview" && changed) overview();
    if (seen !== undefined && seen !== next.stamp) {
      if (drawer.open || task.open) return;
      await refresh();
      document.dispatchEvent(new Event("relist"));
    }
    seen = next.stamp;
  } catch {
    $("#location-note").textContent = "Editor offline";
  } finally {
    polling = false;
  }
}

export function setupSync() {
  if (state.demo) {
    panel.disabled = true;
    $("#location").textContent = "Demo library";
    $("#location-note").textContent = "Resets on exit";
    return;
  }
  panel.onclick = async () => {
    await check();
    if (latest) overview();
  };
  task.addEventListener("close", () => {
    cancelPair?.();
    activePage = null;
    void check();
  });
  document.addEventListener("visibilitychange", check);
  void check();
  window.setInterval(check, 4500);
}
