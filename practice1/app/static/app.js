// The page of the monster API: start a job, follow it, play the result.
"use strict";

const $ = (id) => document.getElementById(id);
const player = $("player");
const HISTORY_SECONDS = 40;
const HINTS = {
  convert: "Re-encode the clip with one codec.",
  ladder: "Encode 1080p, 720p, 480p and 360p. The player changes quality with your connection.",
  "codec-wars": "Encode with VP8, VP9, H.265 and AV1 at one bitrate, then compare. Takes minutes.",
};
const DEFAULTS = { convert: [5, 2000], ladder: [20, 2000], "codec-wars": [5, 1500] };

let hls = null;
let historyTimer = 0;
let upload = null;

const mode = () => document.querySelector("[name=mode]:checked").value;
const codecName = (codec) => codec.toUpperCase().replace("H265", "H.265");

// --- The form ---------------------------------------------------------------

function showOptions() {
  $("hint").textContent = HINTS[mode()];
  $("codec-options").hidden = mode() !== "convert";
  $("encode-options").hidden = mode() === "ladder";
  $("measure-option").hidden = mode() !== "ladder";
  [$("duration").value, $("bitrate").value] = DEFAULTS[mode()];
}

function chooseFile(file) {
  upload = file || null;
  $("file-name").textContent = upload ? upload.name : "Big Buck Bunny";
  $("clear").hidden = !upload;
  $("start").value = upload ? 0 : 420;
}

function query() {
  const params = { start: $("start").value, duration: $("duration").value };
  if (mode() === "ladder") {
    params.measure = $("measure").checked;
  } else {
    params.height = $("height").value;
    params.bitrate_kbps = $("bitrate").value;
  }
  if (mode() === "convert") params.codec = $("codec").value;
  return new URLSearchParams(params);
}

// --- The job ----------------------------------------------------------------

async function readJson(response) {
  const data = await response.json().catch(() => ({}));
  if (response.ok) return data;
  // FastAPI sends a text, or a list when a parameter is wrong
  const detail = data.detail;
  throw new Error(Array.isArray(detail) ? detail[0].msg : detail || "The server did not answer.");
}

function showProgress(job) {
  $("step").textContent = job.step;
  $("progress").value = job.progress;
  $("percent").textContent = `${Math.round(job.progress)}%`;
}

async function runJob() {
  const body = new FormData();
  if (upload) body.append("file", upload);
  let job = await readJson(await fetch(`/jobs/${mode()}?${query()}`, {
    method: "POST", body: upload ? body : undefined,
  }));
  while (job.status !== "done") {
    if (job.status === "failed") throw new Error(job.error);
    showProgress(job);
    await new Promise((resolve) => setTimeout(resolve, 700));
    job = await readJson(await fetch(`/jobs/${job.id}`));
  }
  return job;
}

function showOnly(id) {
  for (const part of ["empty", "working", "error", "result"]) $(part).hidden = part !== id;
}

async function submit(event) {
  event.preventDefault();
  stopPlayer();
  showOnly("working");
  showProgress({ step: upload ? "Uploading" : "Starting", progress: 0 });
  $("submit").disabled = true;
  try {
    showResult(await runJob());
  } catch (error) {
    $("error").textContent = error.message;
    showOnly("error");
  } finally {
    $("submit").disabled = false;
  }
}

// --- The result -------------------------------------------------------------

function showResult(job) {
  showOnly("result");
  const url = (name) => `/jobs/${job.id}/files/${name}`;
  $("streaming").hidden = job.kind !== "ladder";
  if (job.kind === "ladder") {
    showTable(job.result.rungs, (r) => `${r.height}p`);
    playStream(url(job.result.playlist));
    return;
  }
  const results = job.result.results || [job.result];
  const rows = showTable(results, (r) => codecName(r.codec), (r) => url(r.file));
  const play = (index) => {
    rows.forEach((row, i) => row.classList.toggle("playing", i === index));
    playFile(url(results[index].file), codecName(results[index].codec));
  };
  if (results.length > 1) {
    rows.forEach((row, i) => row.lastChild.prepend(button("Play", () => play(i)), " "));
  }
  play(results.length - 1);
}

function button(text, action) {
  const element = document.createElement("button");
  element.type = "button";
  element.textContent = text;
  element.addEventListener("click", action);
  return element;
}

function showTable(results, name, fileUrl) {
  const columns = [
    ["", name],
    ["Size", (r) => `${(r.size_bytes / 1e6).toFixed(2)} MB`],
    ["Target", (r) => `${r.target_kbps} kb/s`],
    ["Real", (r) => `${r.actual_kbps} kb/s`],
    ["Encoding", (r) => `${r.encode_seconds.toFixed(1)} s`],
  ];
  if ("vmaf" in results[0]) columns.push(["VMAF", (r) => r.vmaf.toFixed(1)]);
  const table = document.createElement("table");
  const head = table.createTHead().insertRow();
  for (const [title] of columns) {
    const cell = document.createElement("th");
    cell.textContent = title;
    head.append(cell);
  }
  if (fileUrl) head.append(document.createElement("th"));
  const body = table.createTBody();
  const rows = results.map((result) => {
    const row = body.insertRow();
    for (const [, value] of columns) row.insertCell().textContent = value(result);
    if (fileUrl) {
      const link = document.createElement("a");
      link.href = fileUrl(result);
      link.download = result.file;
      link.textContent = "Download";
      row.insertCell().append(link);
    }
    return row;
  });
  $("details").replaceChildren(table);
  return rows;
}

// --- The player -------------------------------------------------------------

function stopPlayer() {
  clearInterval(historyTimer);
  if (hls) hls.destroy();
  hls = null;
  player.onerror = null;
  player.removeAttribute("src");
  player.load();
  $("player-note").hidden = true;
}

function note(text) {
  $("player-note").textContent = text;
  $("player-note").hidden = false;
}

function playFile(url, codec) {
  stopPlayer();
  player.onerror = () => {
    if (player.hasAttribute("src")) {
      note(`This browser cannot play ${codec}. Download the file and open it with VLC.`);
    }
  };
  player.src = url;
  player.play().catch(() => {});  // Some browsers wait for a click
}

function playStream(url) {
  stopPlayer();
  $("qualities").replaceChildren();
  if (!Hls.isSupported()) {  // iPhone: the browser plays HLS alone
    $("streaming").hidden = true;
    player.src = url;
    return;
  }
  // Small buffers: with the default 30 s, a short clip is downloaded at once
  // and there is nothing left to adapt.
  hls = new Hls({ maxBufferLength: 6, maxMaxBufferLength: 6, backBufferLength: 0 });
  hls.on(Hls.Events.MANIFEST_PARSED, showQualities);
  hls.on(Hls.Events.ERROR, (_, data) => {
    if (data.fatal) note("The stream stopped. Start the job again.");
  });
  hls.loadSource(url);
  hls.attachMedia(player);
}

function showQualities() {
  const choices = [[-1, "Auto"], ...hls.levels.map((level, i) => [i, `${level.height}p`]).reverse()];
  $("qualities").replaceChildren(...choices.map(([level, text]) => {
    const element = button(text, () => {
      hls.nextLevel = level;
      markQuality(level);
    });
    element.dataset.level = level;
    return element;
  }));
  markQuality(-1);
  recordHistory();
  player.play().catch(() => {});
}

function markQuality(level) {
  for (const element of $("qualities").children) {
    element.setAttribute("aria-pressed", element.dataset.level === String(level));
  }
}

function recordHistory() {
  const samples = [];
  historyTimer = setInterval(() => {
    // The size of the picture on the screen, not the one being downloaded
    const height = player.videoHeight;
    if (!height || player.paused) return;
    const now = performance.now() / 1000;
    samples.push([now, height]);
    while (samples[0][0] < now - HISTORY_SECONDS) samples.shift();
    const speed = hls.bandwidthEstimate / 1e6;
    $("now").textContent = `Playing ${height}p. Estimated connection: ${speed.toFixed(1)} Mb/s.`;
    drawHistory(samples, now);
  }, 250);
}

function drawHistory(samples, now) {
  const svg = $("history");
  const width = svg.clientWidth;
  const heights = [...new Set(hls.levels.map((level) => level.height))].sort((a, b) => b - a);
  const y = (height) => 14 + heights.indexOf(height) * (90 / Math.max(heights.length - 1, 1));
  const x = (time) => width - ((now - time) / HISTORY_SECONDS) * (width - 56);
  const make = (tag, attributes, text = "") => {
    const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
    element.textContent = text;
    return element;
  };
  const known = samples.filter(([, height]) => heights.includes(height));
  const path = known.map(([time, height], i) => (
    i ? `H${x(time)}V${y(height)}` : `M${x(time)} ${y(height)}`
  )).join("");
  svg.replaceChildren(
    ...heights.flatMap((height) => [
      make("text", { x: 0, y: y(height) + 4 }, `${height}p`),
      make("line", { x1: 48, x2: width, y1: y(height), y2: y(height) }),
    ]),
    make("path", { d: path }),
  );
}

// --- Events -----------------------------------------------------------------

$("form").addEventListener("submit", submit);
$("file").addEventListener("change", () => chooseFile($("file").files[0]));
$("clear").addEventListener("click", () => { $("file").value = ""; chooseFile(null); });
for (const radio of document.querySelectorAll("[name=mode]")) {
  radio.addEventListener("change", showOptions);
}
for (const type of ["dragover", "dragleave", "drop"]) {
  $("drop").addEventListener(type, (event) => {
    event.preventDefault();
    $("drop").classList.toggle("over", type === "dragover");
    if (type === "drop" && event.dataTransfer.files[0]) chooseFile(event.dataTransfer.files[0]);
  });
}
showOptions();
