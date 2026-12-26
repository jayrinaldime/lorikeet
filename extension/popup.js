const DEFAULT_PORT = 18765;

const badgeEl = document.getElementById("status-badge");
const messageEl = document.getElementById("message");
const tokenInput = document.getElementById("token-input");
const portInput = document.getElementById("port-input");
const autoScrollInput = document.getElementById("auto-scroll-input");
const voiceSelect = document.getElementById("voice-select");
const btnPreviewVoice = document.getElementById("btn-preview-voice");
const btnSelection = document.getElementById("btn-selection");
const btnPage = document.getElementById("btn-page");
const btnStop = document.getElementById("btn-stop");
const btnSave = document.getElementById("btn-save");

let statusTimer = null;
let savedVoice = "";

function setBadge(label, kind) {
  badgeEl.textContent = label;
  badgeEl.className = `badge badge-${kind}`;
}

function setMessage(text, isError = false) {
  messageEl.textContent = text;
  messageEl.className = isError ? "message error" : "message";
}

function setBusy(busy) {
  btnSelection.disabled = busy;
  btnPage.disabled = busy;
  btnSave.disabled = busy;
}

function updateStopUi(status) {
  const active = Boolean(status?.active);
  btnStop.hidden = !active;
  btnStop.disabled = !active;

  if (active) {
    const count = status.itemsSent ?? 0;
    setMessage(`Reading (${count} item${count === 1 ? "" : "s"})…`);
    return true;
  }
  if (status?.state === "stopped") {
    setMessage("Stopped.");
  } else if (status?.state === "finished") {
    setMessage(`Finished (${status.itemsSent ?? 0} items).`);
  }
  return false;
}

async function refreshSessionStatus() {
  try {
    const res = await chrome.runtime.sendMessage({ type: "getSessionStatus" });
    const active = updateStopUi(res);
    if (!active && statusTimer) {
      clearInterval(statusTimer);
      statusTimer = null;
    }
  } catch {
    if (statusTimer) {
      clearInterval(statusTimer);
      statusTimer = null;
    }
  }
}

function startStatusPolling() {
  if (statusTimer) return;
  statusTimer = setInterval(refreshSessionStatus, 600);
}

async function loadVoices() {
  const res = await chrome.runtime.sendMessage({ type: "getVoices" });
  if (!res?.ok || !res.data?.voices) {
    return;
  }
  const groups = res.data.voices;
  const defaultVoice = res.data.default_voice || "";
  voiceSelect.textContent = "";

  const defaultOpt = document.createElement("option");
  defaultOpt.value = "";
  defaultOpt.textContent = defaultVoice
    ? `Default (${defaultVoice})`
    : "Default (Lorikeet setting)";
  voiceSelect.appendChild(defaultOpt);

  let foundSaved = savedVoice === "";
  for (const [groupLabel, names] of Object.entries(groups)) {
    if (!Array.isArray(names) || names.length === 0) continue;
    const optgroup = document.createElement("optgroup");
    optgroup.label = groupLabel;
    for (const name of names) {
      const opt = document.createElement("option");
      opt.value = name;
      opt.textContent = name;
      if (name === savedVoice) {
        foundSaved = true;
      }
      optgroup.appendChild(opt);
    }
    voiceSelect.appendChild(optgroup);
  }
  voiceSelect.value = foundSaved ? savedVoice : "";
}

async function checkHealth() {
  setBadge("Checking…", "idle");
  const res = await chrome.runtime.sendMessage({ type: "checkHealth" });
  if (res?.ok) {
    setBadge("Connected", "ok");
    return;
  }
  if (res?.status === 401) {
    setBadge("Unauthorized", "err");
  } else {
    setBadge("Offline", "err");
  }
  if (res?.error) {
    setMessage(res.error, true);
  }
}

async function triggerRead(type) {
  setBusy(true);
  setMessage("Sending to Lorikeet…");
  try {
    const payload =
      type === "readPage"
        ? { type, autoScroll: Boolean(autoScrollInput.checked) }
        : { type };
    const res = await chrome.runtime.sendMessage(payload);
    if (!res?.ok) {
      setMessage(res?.error || "Request failed.", true);
      if (res?.status === 401) {
        setBadge("Unauthorized", "err");
      }
      return;
    }
    const status = res.data?.status;
    if (status === "muted") {
      setMessage("Lorikeet is muted — nothing spoken.");
    } else if (status === "streaming") {
      const count = res.data?.itemsSent ?? 0;
      btnStop.hidden = false;
      btnStop.disabled = false;
      setMessage(`Reading (${count} item${count === 1 ? "" : "s"})…`);
      startStatusPolling();
    } else if (status === "queued") {
      const chunks = res.data?.chunks ?? 0;
      setMessage(`Queued ${chunks} chunk${chunks === 1 ? "" : "s"}.`);
    } else {
      setMessage(status || "Sent.");
    }
  } finally {
    setBusy(false);
  }
}

btnSelection.addEventListener("click", () => triggerRead("readSelection"));
btnPage.addEventListener("click", () => triggerRead("readPage"));

btnStop.addEventListener("click", async () => {
  btnStop.disabled = true;
  const res = await chrome.runtime.sendMessage({ type: "stopReading" });
  if (statusTimer) {
    clearInterval(statusTimer);
    statusTimer = null;
  }
  btnStop.hidden = true;
  if (res?.ok) {
    setMessage("Stopped.");
  }
});

autoScrollInput.addEventListener("change", async () => {
  await chrome.storage.local.set({ autoScroll: Boolean(autoScrollInput.checked) });
});

voiceSelect.addEventListener("change", async () => {
  savedVoice = voiceSelect.value;
  await chrome.storage.local.set({ voice: savedVoice });
  setMessage(
    savedVoice
      ? `Browser voice set to ${savedVoice}.`
      : "Using Lorikeet default voice."
  );
});

btnPreviewVoice.addEventListener("click", async () => {
  btnPreviewVoice.disabled = true;
  try {
    const res = await chrome.runtime.sendMessage({
      type: "previewVoice",
      voice: voiceSelect.value,
    });
    if (!res?.ok) {
      setMessage(res?.error || "Preview failed.", true);
    }
  } finally {
    btnPreviewVoice.disabled = false;
  }
});

btnSave.addEventListener("click", async () => {
  const token = tokenInput.value.trim();
  const rawPort = Number(portInput.value);
  const port =
    Number.isInteger(rawPort) && rawPort >= 1 && rawPort <= 65535
      ? rawPort
      : DEFAULT_PORT;
  portInput.value = String(port);
  await chrome.storage.local.set({ token, port });
  setMessage("Saved settings.");
  await checkHealth();
  await loadVoices();
});

(async () => {
  const data = await chrome.storage.local.get([
    "token",
    "port",
    "autoScroll",
    "voice",
  ]);
  if (typeof data.token === "string") {
    tokenInput.value = data.token;
  }
  const rawPort = Number(data.port);
  portInput.value =
    Number.isInteger(rawPort) && rawPort >= 1 && rawPort <= 65535
      ? String(rawPort)
      : String(DEFAULT_PORT);
  autoScrollInput.checked = Boolean(data.autoScroll);
  savedVoice = typeof data.voice === "string" ? data.voice.trim() : "";
  await checkHealth();
  await loadVoices();
  await refreshSessionStatus();
  if (!btnStop.hidden) {
    startStatusPolling();
  }
})();