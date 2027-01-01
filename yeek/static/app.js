"use strict";

const $ = (id) => document.getElementById(id);
const MAX_FILE = 200 * 2 ** 20; // the same limit as in server.py
const MODES = { fast: "Fast", quality: "Quality", max: "Max", hair: "Hair & fur" };
const ABOUT = {
  fast: "Quickest. Good for simple photos, or many at once.",
  quality: "Best for most photos.",
  max: "Finest detail in large photos. Slower, and needs about 5 GB of free memory.",
  hair: "Made for hair, fur and see-through things. Slower, and needs about 5 GB of free memory.",
  compare: "Makes all four for the photo on screen, so you can pick the best one. Slowest.",
};
// { key, name, mode, compare, results } and, once opened, { id, width, height }.
// A file that can't be opened has an error instead. results: { mode: { state, ... } }
const photos = [];
let current = null;
let newMode, compareNew; // used for photos added from now on
function setNewMode(mode) {
  compareNew = mode === "compare";
  if (!compareNew) newMode = mode;
  // Switched off: photos still waiting to be compared open normally.
  if (!compareNew) for (const photo of photos) photo.compare = false;
}
// Photos waiting to be compared start with Quality, which is quick and good.
const firstMode = () => compareNew ? DEFAULTS.mode : newMode;
newMode = DEFAULTS.mode;
setNewMode(settings.mode);
let comparing = false;
let keepComparing = false; // Compare was clicked in the top bar, so it stays on for the next photo too
let home = false; // back on the start page, with the photos still open
let background = "none"; // "none", "ffffff", "color" or "picture"
let pictureVersion = 0; // 0 until a background picture is chosen
let count = 0; // makes keys and finished cut-outs unique, so an old picture is never shown
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const still = () => calm.matches || !settings.motion;

// Talking to the program

async function api(method, path, body, name) {
  const headers = { "X-Yeek": "1" };
  if (name !== undefined) headers["X-File-Name"] = encodeURIComponent(name.toWellFormed());
  let response;
  try {
    response = await fetch(path, { method, body, headers });
  } catch {
    const running = await fetch("/api/hello").then((r) => r.ok, () => false);
    throw new Error(running ? "That didn't go through. Try again."
      : "Yeek.bg isn't running. Open Yeek.bg.bat again, then reload this page.");
  }
  const answer = await response.json();
  if (!response.ok) throw Object.assign(new Error(answer.error), { code: answer.code });
  return answer;
}

async function sendFile(path, file) {
  if (file.size > MAX_FILE) throw new Error(`${file.name} is too large. The limit is 200 MB.`);
  try {
    await file.slice(0, 1).arrayBuffer();
  } catch {
    throw new Error(`${file.name} can't be read. It may be a folder, or it may have been moved.`);
  }
  return api("POST", path, file, file.name);
}

const url = (photo, item) => `/api/photos/${photo.id}/${item}`;

// Cut-outs are made one at a time. The photo on screen goes first.

const waiting = []; // { photo, mode, before }; before is a weaker cut-out to keep if a retry fails
let working = false;

const fellBack = (result) => result?.state === "done" && result.used !== result.mode;
// Worth another go: it failed, or memory ran out and Fast stepped in. No subject stays no subject.
const canRetry = (result) => fellBack(result) || (result?.state === "failed" && result.code !== "no-subject");

// Makes a cut-out unless there is one. With retry, a failed or weaker one is made again.
function request(photo, mode, retry = false) {
  const known = photo.results[mode];
  if (known && !(retry && (known.state === "failed" || fellBack(known)))) return;
  photo.results[mode] = { state: "waiting", mode };
  waiting.push({ photo, mode, before: fellBack(known) ? known : null });
  work();
}

// Forget waiting cut-outs nobody will look at, such as after leaving Compare.
function dropUnwanted() {
  for (let i = waiting.length - 1; i >= 0; i--) {
    const { photo, mode, before } = waiting[i];
    if (mode === photo.mode || (comparing && photo === current)) continue;
    waiting.splice(i, 1);
    if (before) photo.results[mode] = before;
    else delete photo.results[mode];
  }
}

function retry(photo, mode) {
  request(photo, mode, true);
  render();
}

async function work() {
  if (working) return;
  working = true;
  while (waiting.length) {
    const first = waiting.findIndex((job) => job.photo === current && job.mode === current.mode);
    const second = waiting.findIndex((job) => job.photo === current);
    const [{ photo, mode, before }] = waiting.splice(first >= 0 ? first : Math.max(second, 0), 1);
    const running = photo.results[mode] = { state: "running", mode, value: 0 };
    render();
    follow(photo, running);
    try {
      const answer = await api("POST", url(photo, `cutout?mode=${mode}`));
      photo.results[mode] = { state: "done", version: ++count, fresh: true, ...answer };
    } catch (error) {
      photo.results[mode] = before ? { ...before, note: `${error.message} This one was made with Fast.` }
        : { state: "failed", mode, error: error.message, code: error.code };
    }
    render();
  }
  working = false;
}

// Asks the program how far the running cut-out is, until it finishes.
async function follow(photo, running) {
  const start = performance.now();
  let begun = false;
  while (photo.results[running.mode] === running) {
    try {
      const { id, mode, stage, value } = await (await fetch("/api/progress")).json();
      if (id === photo.id && mode === running.mode) {
        begun = true;
        running.loading = stage === "loading";
        running.value = value ?? running.value;
        renderProgress();
      } else if (!begun && !running.loading && performance.now() - start > 400) {
        running.loading = true; // the program is still starting up
        renderProgress();
      }
    } catch {
      return; // the cut-out request itself reports the problem
    }
    await new Promise((next) => setTimeout(next, 90));
  }
}

// Adding and removing

async function addPhotos(files) {
  if (home) { // added from the start page: show the new photo, not the one from before
    home = false;
    select(null);
  }
  const added = [...files].map((file) => ({ file, photo: { key: ++count, name: file.name, mode: firstMode(), compare: compareNew, results: {} } }));
  photos.push(...added.map(({ photo }) => photo));
  render();
  await restored;
  for (const { file, photo } of added) {
    if (!photos.includes(photo)) continue; // removed before its turn
    try {
      const answer = await sendFile("/api/photos", file);
      if (!photos.includes(photo)) {
        api("DELETE", `/api/photos/${answer.id}`).catch(() => {});
        continue;
      }
      Object.assign(photo, answer);
      if (!current) show(photo);
      request(photo, photo.mode);
    } catch (error) {
      photo.error = error.message;
    }
    render();
  }
  if (!current) { // none of them opened: go back to the others
    show(photos.find((photo) => photo.id) ?? null);
    render();
  }
}

// After a reload, carry on with the photos the program still has open.
async function restore() {
  try {
    const { photos: found, running } = await api("GET", "/api/photos");
    const open = found.map(({ results, ...photo }) => {
      photo.key = ++count;
      photo.compare = compareNew;
      photo.results = {};
      for (const [mode, answer] of Object.entries(results)) photo.results[mode] = { state: "done", version: ++count, ...answer };
      photo.mode = running?.id === photo.id ? running.mode
        : results[firstMode()] ? firstMode() : Object.keys(results).at(-1) ?? firstMode();
      return photo;
    });
    photos.unshift(...open);
    const busy = open.find((photo) => photo.id === running?.id);
    current ??= busy ?? open[0] ?? null;
    if (busy) request(busy, busy.mode); // first, to pick up the job that is still running
    for (const photo of open) request(photo, photo.mode);
    if (current) show(current);
  } catch (error) {
    showProblem(error.message);
  }
  render();
}

function removePhoto(photo) {
  const index = photos.indexOf(photo);
  const selected = photo === current;
  photos.splice(index, 1);
  for (let i = waiting.length - 1; i >= 0; i--) if (waiting[i].photo === photo) waiting.splice(i, 1);
  if (current === photo) {
    const usable = photos.filter((other) => other.id);
    show(usable.find((other) => photos.indexOf(other) >= index) ?? usable.at(-1) ?? null);
  }
  if (photo.id) api("DELETE", `/api/photos/${photo.id}`).catch(() => {});
  render();
  // Focus moves to the photo now on screen, or stays at this place in the list without scrolling it.
  const next = selected ? current : photos[index] ?? photos[index - 1];
  const row = next && $("list").querySelector(`[data-key="${next.key}"]`);
  (row?.querySelector(selected ? ".item" : ".remove") ?? document.querySelector("#empty button")).focus({ preventScroll: !selected });
}

function showProblem(message) {
  const item = document.createElement("li");
  const text = document.createElement("span");
  text.textContent = message;
  const close = document.createElement("button");
  close.type = "button";
  close.className = "link";
  close.textContent = "OK";
  close.addEventListener("click", () => item.remove());
  item.append(text, close);
  $("problems").append(item);
}

// Choosing

function select(photo) {
  current = photo;
  if (!photo) comparing = keepComparing = false;
  dropUnwanted();
  if (!photo) return;
  if (comparing) Object.keys(MODES).forEach((mode) => request(photo, mode));
  else request(photo, photo.mode);
}

// Opens a photo. One added while Compare was the default is compared until a cut-out is picked.
function show(photo) {
  comparing = Boolean(photo) && (photo.compare || keepComparing);
  select(photo);
}

function setMode(mode) {
  if (home || !current) setNewMode(mode); // on the start page this only sets the mode for new photos
  else if (mode === "compare") {
    comparing = keepComparing = true;
    select(current);
  } else return pick(mode);
  render();
}

// Shows one mode's cut-out for this photo, which also ends comparing it.
function pick(mode) {
  newMode = mode;
  current.mode = mode;
  current.compare = comparing = keepComparing = false;
  select(current);
  render();
}

function fill(element) {
  element.dataset.kind = background === "none" || background === "picture" ? background : "color";
  element.style.setProperty("--color", background === "color" ? $("color").value : `#${background}`);
  element.style.setProperty("--picture", `url("/api/background.jpg?v=${pictureVersion}")`);
}

// Drawing the page

// What to say about a photo in the list: its running job first, then a waiting one, then its result.
function status(photo) {
  if (photo.error) return { state: "failed", text: photo.error };
  if (!photo.id) return { state: "opening", text: "Opening", unsure: true };
  const all = Object.values(photo.results);
  const result = all.find((r) => r.state === "running") ?? all.find((r) => r.state === "waiting") ?? photo.results[photo.mode];
  const shown = photo === current && comparing;
  switch (result?.state) {
    case "running":
      return result.loading ? { state: "running", text: `Getting ${MODES[result.mode]} ready`, unsure: true }
        : { state: "running", value: result.value, text: shown ? `Cutting out with ${MODES[result.mode]}`
          // Started, but no longer wanted: it can't be stopped halfway.
          : result.mode !== photo.mode ? `Finishing ${MODES[result.mode]}` : "Cutting out" };
    case "failed":
      return { state: "failed", text: { "no-subject": "No subject found", memory: "Low memory", missing: "Not downloaded" }[result.code] ?? "Didn't work" };
    case "done":
      return { state: "done", text: fellBack(result) ? "Made with Fast instead" : settings.details ? `Done in ${result.seconds.toFixed(1)} s` : "Done", value: 1 };
    default:
      return { state: "waiting", text: "Waiting", value: 0 };
  }
}

function showStatus(element, text, percent, { text: words, value, unsure = false, state }) {
  element.dataset.state = state;
  element.classList.toggle("unsure", unsure);
  element.style.setProperty("--value", unsure ? 0 : value ?? 0);
  if (text.textContent !== words) text.textContent = words;
  percent.textContent = state === "running" && !unsure ? `${Math.round(value * 100)}%` : "";
}

function render() {
  if (!photos.length) home = false;
  const pictures = !home && photos.some((photo) => !photo.error);
  document.body.classList.toggle("open", !home && photos.length > 0);
  $("back").hidden = !home;
  $("empty").hidden = pictures;
  $("stage").hidden = !pictures;
  $("dock").hidden = home || !current;
  // The mode switch sits under the drop area at first, then moves to the top bar.
  const place = pictures ? $("top") : $("start");
  if ($("modes").parentElement !== place) place.append($("modes"));
  $("modes").hidden = pictures && !current;
  const chosenNew = compareNew ? "compare" : newMode;
  if ($("about").textContent !== ABOUT[chosenNew]) $("about").textContent = ABOUT[chosenNew];

  const chosen = home || !current ? chosenNew : comparing ? "compare" : current.mode;
  document.querySelectorAll("[data-mode]").forEach((button, index) => {
    const on = button.dataset.mode === chosen;
    button.setAttribute("aria-pressed", String(on));
    if (on) $("modes").style.setProperty("--index", index);
  });

  $("frame").hidden = home || !current || comparing;
  if ($("frame").hidden) $("frame").classList.remove("wipe"); // or it would play again when shown
  $("tiles").hidden = home || !current || !comparing;
  if (current && comparing) renderTiles();
  else if (current) renderPicture();
  renderDetails();
  renderMessage();
  renderDock();
  renderList();
  renderProgress();
}

function renderPicture() {
  const frame = $("frame");
  const result = current.results[current.mode];
  const source = result?.state === "done" ? url(current, `${current.mode}.png?v=${result.version}`) : "";
  if (frame.dataset.key !== String(current.key)) {
    frame.dataset.key = current.key;
    frame.style.setProperty("--ratio", current.width / current.height);
    $("before").src = url(current, "preview.jpg");
    if (!still()) frame.animate({ opacity: [0, 1], scale: [0.985, 1] }, { duration: 320, easing: "cubic-bezier(.25,.1,.3,1)" });
  }
  if ($("result").dataset.source !== source) {
    $("result").dataset.source = source;
    frame.classList.remove("ready", "wipe");
    if (source) $("result").src = source;
    else $("result").removeAttribute("src");
  }
  fill($("after"));
}

$("result").addEventListener("load", () => {
  const result = current?.results[current.mode];
  if (result?.state !== "done" || !$("result").dataset.source.endsWith(`?v=${result.version}`)) return;
  $("frame").classList.add("ready");
  if (result.fresh && !still()) $("frame").classList.add("wipe"); // the background is wiped away once, when new
  result.fresh = false;
});

$("frame").addEventListener("animationend", (event) => {
  if (event.animationName === "wipe") $("frame").classList.remove("wipe");
});

// Speed details, when they are switched on in Settings.
function renderDetails() {
  const result = current?.results[current.mode];
  const list = $("details");
  list.hidden = !settings.details || home || comparing || result?.state !== "done";
  if (list.hidden) return;
  const working = Math.max(result.seconds - result.loading, 0.1);
  const facts = {
    "Total time": `${result.seconds.toFixed(1)} s`,
    "Loading the model": result.loading ? `${result.loading.toFixed(1)} s` : "Already loaded",
    Speed: `${(current.width * current.height / 1e6 / working).toFixed(1)} megapixels/s`,
    "Memory used": result.gpu ? `${result.gpu.toFixed(1)} GB` : "Not measured",
    Photo: `${current.width} × ${current.height}`,
  };
  list.replaceChildren(...Object.entries(facts).map(([name, value]) => {
    const fact = document.createElement("div");
    const term = document.createElement("dt");
    const detail = document.createElement("dd");
    term.textContent = name;
    detail.textContent = value;
    fact.append(term, detail);
    return fact;
  }));
}

function renderMessage() {
  const result = home || comparing ? null : current?.results[current.mode];
  const text = home ? "" : comparing ? "Click the one you like best." : result?.state === "failed" ? result.error : fellBack(result) ? result.note : "";
  if ($("message-text").textContent !== text) $("message-text").textContent = text;
  $("again").hidden = !canRetry(result);
  $("use-quality").hidden = !(["memory", "missing"].includes(result?.code) && ["max", "hair"].includes(result.mode));
}

function renderDock() {
  document.querySelectorAll("[data-background]").forEach((swatch) => {
    const on = swatch.dataset.background === background;
    swatch.toggleAttribute("data-on", on);
    if (swatch.tagName === "BUTTON") swatch.setAttribute("aria-pressed", String(on));
  });
  document.querySelector(".color").style.setProperty("--chosen", $("color").value);
  if (pictureVersion) document.querySelector(".swatch .picture").style.background = `url("/api/background.jpg?v=${pictureVersion}") center / cover`;
  $("save").hidden = comparing;
  $("save").disabled = current?.results[current.mode]?.state !== "done";
}

function renderTiles() {
  const tiles = $("tiles");
  tiles.classList.toggle("wide", current.width > current.height); // two rows, so wide photos show larger
  if (!tiles.children.length) {
    for (const [mode, label] of Object.entries(MODES)) {
      const tile = document.createElement("div");
      tile.className = "tile";
      tile.innerHTML = '<button type="button"><span class="picture-area"></span><span class="caption"></span><span class="facts"></span></button><button type="button" class="main small" hidden>Retry</button>';
      tile.querySelector(".caption").textContent = `Use ${label}`;
      tile.firstElementChild.addEventListener("click", () => {
        pick(mode);
        $("save").focus();
      });
      tile.lastElementChild.setAttribute("aria-label", `Retry ${label}`);
      tile.lastElementChild.addEventListener("click", () => retry(current, mode));
      tiles.append(tile);
    }
  }
  Object.entries(MODES).forEach(([mode, label], index) => {
    const tile = tiles.children[index];
    const area = tile.querySelector(".picture-area");
    const result = current.results[mode];
    const done = result?.state === "done";
    tile.style.setProperty("--ratio", current.width / current.height);
    tile.firstElementChild.disabled = !done;
    tile.lastElementChild.hidden = !canRetry(result);
    tile.classList.toggle("can-retry", canRetry(result));
    tile.querySelector(".caption").textContent = fellBack(result) ? `Use ${label} (made with Fast)` : done ? `Use ${label}` : label;
    tile.querySelector(".facts").textContent = !settings.details ? ""
      : done ? `${result.seconds.toFixed(1)} s${result.gpu ? `, ${result.gpu.toFixed(1)} GB` : ""}` : "\u00a0";
    if (done) fill(area);
    else delete area.dataset.kind;
    const key = `${current.key} ${done || result?.state === "failed" ? result.state : "busy"} ${result?.version}`;
    if (area.dataset.key === key) return;
    area.dataset.key = key;
    if (done) {
      const image = document.createElement("img");
      image.alt = "";
      image.src = url(current, `${mode}.png?v=${result.version}`);
      area.replaceChildren(image);
    } else if (result?.state === "failed") {
      area.replaceChildren(make("why", result.error));
    } else {
      const bar = make("bar", "");
      bar.append(document.createElement("i"));
      area.replaceChildren(bar);
    }
  });
}

function make(kind, text) {
  const element = document.createElement("span");
  element.className = kind;
  element.textContent = text;
  return element;
}

function renderList() {
  const list = $("list");
  const items = new Map([...list.children].map((item) => [item.dataset.key, item]));
  for (const photo of photos) {
    let item = items.get(String(photo.key));
    items.delete(String(photo.key));
    if (!item) {
      item = document.createElement("li");
      item.dataset.key = photo.key;
      item.innerHTML = `<button type="button" class="item"><span class="thumb"></span><span class="text"><span class="name"></span>
        <span class="row"><span></span><span></span></span><span class="bar"><i></i></span></span></button>
        <button type="button" class="main small retry" hidden>Retry</button>
        <button type="button" class="remove"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button>`;
      const [open, again, remove] = item.children;
      open.title = item.querySelector(".name").textContent = photo.name;
      open.addEventListener("click", () => {
        if (!photo.id || photo === current) return;
        show(photo);
        render();
      });
      again.setAttribute("aria-label", `Retry ${photo.name}`);
      again.addEventListener("click", () => retry(photo, photo.mode));
      remove.setAttribute("aria-label", `Remove ${photo.name}`);
      remove.addEventListener("click", () => removePhoto(photo));
      // New photos go at the end; photos restored after a reload go first.
      list.insertBefore(item, list.children[photos.indexOf(photo)] ?? null);
    }
    const [open, again] = item.children;
    // Not while another mode of the same photo is still being made.
    const failed = canRetry(photo.results[photo.mode]) && ["failed", "done"].includes(status(photo).state);
    again.hidden = !failed;
    item.classList.toggle("can-retry", failed);
    const thumb = item.querySelector(".thumb");
    if (photo.id && !thumb.firstChild) {
      const image = document.createElement("img");
      image.alt = "";
      image.src = url(photo, "thumb.jpg");
      thumb.append(image);
    }
    open.setAttribute("aria-current", String(photo === current));
    open.setAttribute("aria-disabled", String(!photo.id));
  }
  for (const item of items.values()) leave(item);

  const left = photos.filter((photo) => !["done", "failed"].includes(status(photo).state)).length;
  const summary = left && photos.length > 1 ? `${photos.length - left} of ${photos.length} done` : photos.length > 1 ? `${photos.length} photos` : "";
  if ($("summary").textContent !== summary) $("summary").textContent = summary;
  $("retry-all").hidden = list.querySelectorAll(".can-retry").length < 2;
}

// Folds a removed photo away.
function leave(item) {
  if (item.inert) return;
  item.inert = true;
  if (still()) return item.remove();
  item.style.overflow = "hidden";
  item.animate({ height: [`${item.offsetHeight}px`, "0px"], opacity: [1, 0] }, { duration: 240, easing: "cubic-bezier(.4,0,.6,1)" })
    .finished.finally(() => item.remove());
}

function renderProgress() {
  for (const photo of photos) {
    const item = $("list").querySelector(`[data-key="${photo.key}"]`);
    showStatus(item, ...item.querySelector(".row").children, status(photo));
  }

  // The panel on the picture, for the photo and mode on screen.
  const result = current?.results[current.mode];
  const busy = !current || result?.state === "running" || result?.state === "waiting";
  $("working").hidden = comparing || $("stage").hidden || !busy;
  if (!$("working").hidden) {
    const now = !current ? { state: "opening", text: "Opening", unsure: true }
      : result.state === "waiting" ? { state: "waiting", text: "Waiting for the current cut-out", value: 0 }
        : result.loading ? { state: "running", text: `Getting ${MODES[result.mode]} ready`, unsure: true }
          : { state: "running", text: `Cutting out with ${MODES[result.mode]}`, value: result.value };
    showStatus($("working"), $("working-text"), $("working-percent"), now);
  }

  if (current && comparing) {
    Object.keys(MODES).forEach((mode, index) => {
      const one = current.results[mode];
      const tile = $("tiles").children[index];
      tile.classList.toggle("unsure", Boolean(one?.state === "running" && one.loading));
      tile.style.setProperty("--value", one?.value ?? 0);
    });
  }
}

// Buttons

document.querySelectorAll("[data-mode]").forEach((button) =>
  button.addEventListener("click", () => setMode(button.dataset.mode)));
$("again").addEventListener("click", () => retry(current, current.mode));
$("retry-all").addEventListener("click", () => {
  for (const photo of photos) if (canRetry(photo.results[photo.mode])) request(photo, photo.mode, true);
  render();
});
$("use-quality").addEventListener("click", () => setMode("quality"));

document.querySelectorAll("button[data-background]").forEach((button) =>
  button.addEventListener("click", () => {
    // Clicking "Image" again lets you choose a different one.
    if (button.dataset.background === "picture" && (!pictureVersion || background === "picture")) {
      $("background-file").click();
      return;
    }
    background = button.dataset.background;
    render();
  }));
for (const event of ["click", "input"]) {
  $("color").addEventListener(event, () => {
    background = "color";
    render();
  });
}
$("background-file").addEventListener("change", async (event) => {
  const [file] = event.target.files;
  event.target.value = "";
  if (!file) return;
  try {
    await sendFile("/api/background", file);
    pictureVersion = Date.now();
    background = "picture";
  } catch (error) {
    showProblem(error.message);
  }
  render();
});

document.querySelectorAll("[data-add]").forEach((button) =>
  button.addEventListener("click", () => $("photo-files").click()));
$("photo-files").addEventListener("change", (event) => {
  const files = [...event.target.files];
  event.target.value = "";
  addPhotos(files);
});

$("slider").addEventListener("input", (event) => {
  $("frame").classList.remove("wipe");
  $("frame").style.setProperty("--split", `${event.target.value}%`);
});

$("save").addEventListener("click", () => {
  const choice = background === "color" ? $("color").value.slice(1) : background;
  const link = document.createElement("a");
  link.href = url(current, `save?mode=${current.mode}&background=${choice}`);
  link.download = "";
  link.click();
});

// The name in the corner goes to the start page; photos stay open and keep working.

$("home").addEventListener("click", () => {
  home = photos.length > 0;
  render();
});
$("back").addEventListener("click", () => {
  home = false;
  render();
  $("home").focus(); // the button just clicked is gone
});

// Settings

const dialog = $("settings");
const choices = dialog.querySelector("form").elements;
function showSettings() {
  for (const key in settings) {
    if (typeof settings[key] === "boolean") choices[key].checked = settings[key];
    else choices[key].value = settings[key];
  }
}
$("open-settings").addEventListener("click", () => {
  showSettings();
  dialog.showModal();
});
dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); }); // outside the window
dialog.addEventListener("change", ({ target }) => {
  changeSetting(target.name, target.type === "checkbox" ? target.checked : target.value);
  if (target.name === "mode") setNewMode(settings.mode);
  if (target.name === "monitor") watch();
  render();
});
$("reset").addEventListener("click", () => {
  for (const key in DEFAULTS) changeSetting(key, DEFAULTS[key]);
  setNewMode(settings.mode);
  watch();
  showSettings();
  render();
});

// The live monitor, when it is switched on in Settings

const SECONDS = 60; // how far back the small graphs go
const past = {}; // meter: percentages, oldest first
let watching = 0; // counts starts, so an older loop stops when a new one begins
async function watch() {
  const mine = ++watching;
  $("monitor").hidden = !settings.monitor;
  for (const meter of document.querySelectorAll("[data-meter]")) past[meter.dataset.meter] = [];
  while (settings.monitor && mine === watching) {
    if (!document.hidden) {
      const usage = await fetch("/api/usage").then((answer) => answer.ok ? answer.json() : null).catch(() => null);
      if (mine === watching) renderMonitor(usage);
    }
    await new Promise((next) => setTimeout(next, 1000));
  }
}

function renderMonitor(usage) {
  const memory = (of) => of && { percent: of.used / of.total * 100, text: `${of.used.toFixed(1)} of ${of.total.toFixed(1)} GB` };
  const load = (percent) => ({ percent, text: `${percent}%` });
  const now = usage ? { cpu: load(usage.cpu), ram: memory(usage.ram), gpu: usage.gpu && load(usage.gpu.load), vram: memory(usage.gpu) } : {};
  for (const meter of document.querySelectorAll("[data-meter]")) {
    const name = meter.dataset.meter;
    const value = now[name];
    if (usage) meter.hidden = !value; // such as no NVIDIA card
    meter.querySelector("b").textContent = value?.text ?? "No answer";
    if (!value) continue;
    const line = past[name];
    line.push(value.percent);
    if (line.length > SECONDS) line.shift();
    const first = SECONDS - line.length;
    const points = line.map((percent, i) => `${first + i},${(24 - percent * 0.23).toFixed(1)}`);
    meter.querySelector("polygon").setAttribute("points", [`${first},24`, ...points, `${SECONDS - 1},24`].join(" "));
  }
}

// The example on the start page follows the mouse
$("example").addEventListener("pointermove", (event) => {
  const box = $("example").getBoundingClientRect();
  $("example").style.setProperty("--split", `${Math.min(92, Math.max(8, (event.clientX - box.left) / box.width * 100))}%`);
});

// Ctrl+O opens photos, Ctrl+V pastes them

addEventListener("keydown", (event) => {
  if (!(event.ctrlKey || event.metaKey) || event.shiftKey || event.altKey || event.key.toLowerCase() !== "o") return;
  event.preventDefault();
  if (!event.repeat) $("photo-files").click();
});
addEventListener("paste", (event) => {
  const files = [...event.clipboardData.files];
  if (!files.length) return;
  event.preventDefault();
  addPhotos(files);
});

// Dropping files anywhere on the page

// Pictures already on the page can't be dragged, or dropping one would add it again.
addEventListener("dragstart", (event) => event.preventDefault());

let depth = 0;
const hasFiles = (event) => event.dataTransfer?.types.includes("Files");
const showDrop = (on) => $("drop").classList.toggle("on", on);
addEventListener("dragenter", (event) => { if (hasFiles(event)) { depth += 1; showDrop(true); } });
addEventListener("dragleave", (event) => { if (hasFiles(event) && --depth <= 0) { depth = 0; showDrop(false); } });
addEventListener("dragover", (event) => { if (hasFiles(event)) event.preventDefault(); });
addEventListener("drop", (event) => {
  if (!hasFiles(event)) return;
  event.preventDefault();
  depth = 0;
  showDrop(false);
  addPhotos(event.dataTransfer.files);
});

const restored = restore();
render();
watch();
