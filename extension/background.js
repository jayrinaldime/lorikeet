const DEFAULT_PORT = 18765;
const MENU_SELECTION = "kokoro-read-selection";
const MENU_PAGE = "kokoro-read-page";

async function getConfig() {
  const data = await chrome.storage.local.get(["token", "port"]);
  const rawPort = Number(data.port);
  const port =
    Number.isInteger(rawPort) && rawPort >= 1 && rawPort <= 65535
      ? rawPort
      : DEFAULT_PORT;
  const token = typeof data.token === "string" ? data.token.trim() : "";
  return { token, port };
}

async function kokoroRequest(path, { method = "GET", body = null } = {}) {
  const { token, port } = await getConfig();
  if (!token) {
    return { ok: false, status: 0, error: "Token not configured. Run: kokoro token" };
  }
  const url = `http://127.0.0.1:${port}${path}`;
  const headers = { Authorization: `Bearer ${token}` };
  const opts = { method, headers };
  if (body !== null) {
    headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  try {
    const res = await fetch(url, opts);
    let json = {};
    try {
      json = await res.json();
    } catch {
      json = {};
    }
    if (!res.ok) {
      return {
        ok: false,
        status: res.status,
        error: json.error || `HTTP ${res.status}`,
      };
    }
    return { ok: true, status: res.status, data: json };
  } catch (err) {
    return {
      ok: false,
      status: 0,
      error: `Cannot reach 127.0.0.1:${port} (${err.message || err})`,
    };
  }
}

async function extractFromTab(tabId, mode) {
  await chrome.scripting.executeScript({
    target: { tabId },
    files: ["extract.js"],
  });
  const results = await chrome.scripting.executeScript({
    target: { tabId },
    func: (m) => globalThis.__kokoroExtract(m),
    args: [mode],
  });
  const first = results && results[0];
  return typeof first?.result === "string" ? first.result : "";
}

async function speakFromTab(tabId, mode, fallbackText = "") {
  let text = (fallbackText || "").trim();
  if (!text) {
    if (!tabId) {
      return { ok: false, error: "No active tab found." };
    }
    try {
      text = await extractFromTab(tabId, mode);
    } catch (err) {
      return { ok: false, error: `Cannot read this page: ${err.message || err}` };
    }
  }
  if (!text) {
    return {
      ok: false,
      error: mode === "selection" ? "No text selected." : "No readable text found.",
    };
  }
  // Omit `force` so Kokoro respects the global mute switch.
  return kokoroRequest("/speak", {
    method: "POST",
    body: { text, source: "extension" },
  });
}

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({
      id: MENU_SELECTION,
      title: "Read selection with Kokoro",
      contexts: ["selection"],
    });
    chrome.contextMenus.create({
      id: MENU_PAGE,
      title: "Read page with Kokoro",
      contexts: ["page", "selection"],
    });
  });
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (info.menuItemId === MENU_SELECTION) {
    await speakFromTab(tab?.id, "selection", info.selectionText || "");
  } else if (info.menuItemId === MENU_PAGE) {
    await speakFromTab(tab?.id, "page");
  }
});

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  (async () => {
    if (message?.type === "checkHealth") {
      sendResponse(await kokoroRequest("/health"));
      return;
    }
    if (message?.type === "readSelection" || message?.type === "readPage") {
      const mode = message.type === "readSelection" ? "selection" : "page";
      const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
      const tabId = tabs[0]?.id;
      sendResponse(await speakFromTab(tabId, mode));
      return;
    }
    sendResponse({ ok: false, error: "Unknown message type." });
  })();
  return true;
});
