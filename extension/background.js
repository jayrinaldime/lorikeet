const DEFAULT_PORT = 18765;
const MENU_SELECTION = "lorikeet-read-selection";
const MENU_PAGE = "lorikeet-read-page";

const LOW_WATER_QUEUE_DEPTH = 2;
const MAX_IDLE_SCROLLS = 3;
const MAX_SCROLL_STEPS = 80;
const MAX_ITEMS = 300;
const POLL_INTERVAL_MS = 220;
const SCROLL_WAIT_MS = 1500;
const SCROLL_DEBOUNCE_MS = 250;

// Per-tab auto-scroll & live sentence-highlight sessions.
const sessions = new Map();

async function getConfig() {
  const data = await chrome.storage.local.get(["token", "port", "voice"]);
  const rawPort = Number(data.port);
  const port =
    Number.isInteger(rawPort) && rawPort >= 1 && rawPort <= 65535
      ? rawPort
      : DEFAULT_PORT;
  const token = typeof data.token === "string" ? data.token.trim() : "";
  const voice = typeof data.voice === "string" ? data.voice.trim() : "";
  return { token, port, voice };
}

function buildSpeakBody(base, voice) {
  return voice ? { ...base, voice } : base;
}

async function lorikeetRequest(path, { method = "GET", body = null } = {}) {
  const { token, port } = await getConfig();
  if (!token) {
    return { ok: false, status: 0, error: "Token not configured. Run: lorikeet token" };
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

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function ensureInjected(tabId) {
  await chrome.scripting.executeScript({
    target: { tabId },
    files: ["extract.js"],
  });
}

async function extractFromTab(tabId, mode) {
  await ensureInjected(tabId);
  const results = await chrome.scripting.executeScript({
    target: { tabId },
    func: (m) => globalThis.__lorikeetExtract(m),
    args: [mode],
  });
  const first = results && results[0];
  return first?.result;
}

async function applyHighlight(tabId, itemId, text) {
  try {
    await chrome.scripting.executeScript({
      target: { tabId },
      func: (id, t) => {
        if (typeof globalThis.__lorikeetHighlight === "function") {
          return globalThis.__lorikeetHighlight(id, t);
        }
        return null;
      },
      args: [itemId || null, text || null],
    });
  } catch {
    // Tab may have closed or navigated away.
  }
}

async function clearTabHighlight(tabId) {
  try {
    await chrome.scripting.executeScript({
      target: { tabId },
      func: () => {
        if (typeof globalThis.__lorikeetClearHighlight === "function") {
          globalThis.__lorikeetClearHighlight();
        }
      },
    });
  } catch {
    // Ignore errors when tab is gone.
  }
}

async function scrollTabAndWait(tabId) {
  const results = await chrome.scripting.executeScript({
    target: { tabId },
    func: (timeoutMs, debounceMs) =>
      globalThis.__lorikeetScrollAndWait(timeoutMs, debounceMs),
    args: [SCROLL_WAIT_MS, SCROLL_DEBOUNCE_MS],
  });
  return results && results[0]?.result
    ? results[0].result
    : { scrolled: false, mutated: false };
}

function getSessionStatus(tabId) {
  const s = sessions.get(tabId);
  if (!s) {
    return { active: false, state: "idle", itemsSent: 0 };
  }
  return {
    active: s.active,
    state: s.state,
    itemsSent: s.itemsSent,
    scrollSteps: s.scrollSteps,
  };
}

function stopSession(tabId, reason = "stopped") {
  const s = sessions.get(tabId);
  if (!s) {
    return { ok: true, state: "idle" };
  }
  s.cancelled = true;
  s.active = false;
  s.state = reason;
  clearTabHighlight(tabId);
  return { ok: true, state: reason, itemsSent: s.itemsSent };
}

async function runAutoScrollSession(tabId) {
  // Cancel any existing session on this tab cleanly.
  if (sessions.has(tabId)) {
    stopSession(tabId, "replaced");
  }

  const health = await lorikeetRequest("/health");
  if (!health.ok) {
    return health;
  }
  if (health.data?.muted) {
    return { ok: true, data: { status: "muted" } };
  }

  try {
    await ensureInjected(tabId);
  } catch (err) {
    return { ok: false, error: `Cannot read this page: ${err.message || err}` };
  }

  const session = {
    tabId,
    active: true,
    cancelled: false,
    state: "reading",
    seenIds: new Set(),
    stopEpoch: health.data?.stop_epoch ?? 0,
    idleScrolls: 0,
    scrollSteps: 0,
    itemsSent: 0,
    reachedEnd: false,
    lastHighlightKey: "",
  };
  sessions.set(tabId, session);

  const enqueueNewItems = async () => {
    const rawItems = await extractFromTab(tabId, "incremental");
    if (!Array.isArray(rawItems)) return 0;

    let added = 0;
    for (const item of rawItems) {
      if (session.cancelled) break;
      if (!item || typeof item.id !== "string" || typeof item.text !== "string") {
        continue;
      }
      if (session.seenIds.has(item.id)) continue;
      if (session.itemsSent >= MAX_ITEMS) {
        session.reachedEnd = true;
        break;
      }
      const text = item.text.trim();
      if (!text) continue;

      const { voice } = await getConfig();
      const resp = await lorikeetRequest("/speak", {
        method: "POST",
        body: buildSpeakBody(
          { text, source: "extension", item_id: item.id },
          voice
        ),
      });
      if (!resp.ok) {
        session.cancelled = true;
        session.active = false;
        session.state = "error";
        return added;
      }
      if (resp.data?.status === "muted") {
        session.cancelled = true;
        session.active = false;
        session.state = "stopped";
        return added;
      }
      session.seenIds.add(item.id);
      session.itemsSent += 1;
      added += 1;
    }
    return added;
  };

  // Seed initial batch immediately so audio starts without waiting.
  let initialAdded = 0;
  try {
    initialAdded = await enqueueNewItems();
  } catch (err) {
    session.active = false;
    session.cancelled = true;
    session.state = "error";
    return { ok: false, error: `Cannot read this page: ${err.message || err}` };
  }

  if (initialAdded === 0 && !session.cancelled) {
    session.active = false;
    session.state = "idle";
    sessions.delete(tabId);
    return { ok: false, error: "No readable text found." };
  }

  // Run the streaming, backpressure, and live sentence-highlight loop in the background.
  (async () => {
    try {
      while (!session.cancelled) {
        await sleep(POLL_INTERVAL_MS);
        if (session.cancelled) break;

        const h = await lorikeetRequest("/health");
        if (!h.ok) {
          session.state = "offline";
          break;
        }
        const st = h.data || {};
        if (st.muted || (typeof st.stop_epoch === "number" && st.stop_epoch !== session.stopEpoch)) {
          session.state = "stopped";
          break;
        }

        // Update live sentence-level highlight whenever the active chunk changes.
        const key = st.playing
          ? `${st.current_item_id || ""}::${st.current_chunk_index ?? ""}::${st.current_text || ""}`
          : "";
        if (key !== session.lastHighlightKey) {
          session.lastHighlightKey = key;
          if (st.playing && (st.current_item_id || st.current_text)) {
            await applyHighlight(tabId, st.current_item_id, st.current_text);
          } else {
            await clearTabHighlight(tabId);
          }
        }

        const queueDepth = typeof st.queue_depth === "number" ? st.queue_depth : 0;

        if (session.reachedEnd) {
          if (!st.playing && queueDepth === 0) {
            session.state = "finished";
            break;
          }
          continue;
        }

        // Backpressure: only scroll for more items when the queue drops below low-water.
        if (queueDepth <= LOW_WATER_QUEUE_DEPTH) {
          if (session.scrollSteps >= MAX_SCROLL_STEPS || session.itemsSent >= MAX_ITEMS) {
            session.reachedEnd = true;
            continue;
          }
          const addedBeforeScroll = await enqueueNewItems();
          if (session.cancelled) break;
          if (addedBeforeScroll > 0) {
            session.idleScrolls = 0;
            continue;
          }

          session.scrollSteps += 1;
          await scrollTabAndWait(tabId);
          if (session.cancelled) break;

          const addedAfterScroll = await enqueueNewItems();
          if (addedAfterScroll > 0) {
            session.idleScrolls = 0;
          } else {
            session.idleScrolls += 1;
            if (session.idleScrolls >= MAX_IDLE_SCROLLS) {
              session.reachedEnd = true;
            }
          }
        }
      }
    } catch {
      if (session.state === "reading") {
        session.state = "error";
      }
    } finally {
      session.active = false;
      await clearTabHighlight(tabId);
    }
  })();

  return {
    ok: true,
    data: {
      status: "streaming",
      itemsSent: session.itemsSent,
    },
  };
}

async function speakFromTab(tabId, mode, fallbackText = "") {
  let text = (fallbackText || "").trim();
  if (!text) {
    if (!tabId) {
      return { ok: false, error: "No active tab found." };
    }
    try {
      const extracted = await extractFromTab(tabId, mode);
      text = typeof extracted === "string" ? extracted : "";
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
  // Omit `force` so Lorikeet respects the global mute switch.
  const { voice } = await getConfig();
  return lorikeetRequest("/speak", {
    method: "POST",
    body: buildSpeakBody({ text, source: "extension" }, voice),
  });
}

chrome.tabs.onRemoved.addListener((tabId) => {
  if (sessions.has(tabId)) {
    stopSession(tabId, "closed");
    sessions.delete(tabId);
  }
});

chrome.tabs.onUpdated.addListener((tabId, changeInfo) => {
  if (sessions.has(tabId) && (changeInfo.url || changeInfo.status === "loading")) {
    stopSession(tabId, "navigated");
    sessions.delete(tabId);
  }
});

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({
      id: MENU_SELECTION,
      title: "Read selection with Lorikeet",
      contexts: ["selection"],
    });
    chrome.contextMenus.create({
      id: MENU_PAGE,
      title: "Read page with Lorikeet",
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
      sendResponse(await lorikeetRequest("/health"));
      return;
    }
    if (message?.type === "getVoices") {
      sendResponse(await lorikeetRequest("/voices"));
      return;
    }
    if (message?.type === "previewVoice") {
      const voice =
        typeof message.voice === "string" ? message.voice.trim() : "";
      sendResponse(
        await lorikeetRequest("/speak", {
          method: "POST",
          body: buildSpeakBody(
            { text: "This is how I sound.", source: "extension", force: true },
            voice
          ),
        })
      );
      return;
    }
    if (message?.type === "getSessionStatus") {
      const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
      sendResponse({ ok: true, ...getSessionStatus(tabs[0]?.id) });
      return;
    }
    if (message?.type === "stopReading") {
      const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
      sendResponse(stopSession(tabs[0]?.id, "stopped"));
      return;
    }
    if (message?.type === "readSelection") {
      const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
      sendResponse(await speakFromTab(tabs[0]?.id, "selection"));
      return;
    }
    if (message?.type === "readPage") {
      const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
      const tabId = tabs[0]?.id;
      if (message.autoScroll) {
        sendResponse(await runAutoScrollSession(tabId));
      } else {
        sendResponse(await speakFromTab(tabId, "page"));
      }
      return;
    }
    sendResponse({ ok: false, error: "Unknown message type." });
  })();
  return true;
});