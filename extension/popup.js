const DEFAULT_PORT = 18765;

const badgeEl = document.getElementById("status-badge");
const messageEl = document.getElementById("message");
const tokenInput = document.getElementById("token-input");
const portInput = document.getElementById("port-input");
const btnSelection = document.getElementById("btn-selection");
const btnPage = document.getElementById("btn-page");
const btnSave = document.getElementById("btn-save");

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
  setMessage("Sending to Kokoro…");
  try {
    const res = await chrome.runtime.sendMessage({ type });
    if (!res?.ok) {
      setMessage(res?.error || "Request failed.", true);
      if (res?.status === 401) {
        setBadge("Unauthorized", "err");
      }
      return;
    }
    const status = res.data?.status;
    if (status === "muted") {
      setMessage("Kokoro is muted — nothing spoken.");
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
});

(async () => {
  const data = await chrome.storage.local.get(["token", "port"]);
  if (typeof data.token === "string") {
    tokenInput.value = data.token;
  }
  const rawPort = Number(data.port);
  portInput.value =
    Number.isInteger(rawPort) && rawPort >= 1 && rawPort <= 65535
      ? String(rawPort)
      : String(DEFAULT_PORT);
  await checkHealth();
})();
