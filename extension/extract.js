(() => {
  const NOISE_SELECTORS = [
    "nav",
    "header",
    "footer",
    "aside",
    "script",
    "style",
    "noscript",
    "svg",
    "canvas",
    "iframe",
    "form",
    "button",
    "input",
    "select",
    "textarea",
    "[role='navigation']",
    "[role='banner']",
    "[role='contentinfo']",
    "[role='complementary']",
    "[aria-hidden='true']",
    ".nav",
    ".navbar",
    ".sidebar",
    ".footer",
    ".header",
    ".menu",
    ".breadcrumb",
    ".breadcrumbs",
    ".cookie",
    ".cookie-banner",
    ".ads",
    ".ad",
    ".advertisement",
  ];

  const REDDIT_NOISE_SELECTORS = [
    ...NOISE_SELECTORS,
    "shreddit-comment-action-row",
    "shreddit-post-overflow-menu",
    "shreddit-distinguished-post-tags",
    "[slot='actionRow']",
    "[slot='credit-bar']",
    "[slot='commentMeta']",
    "[slot='next-reply']",
    "[slot='more-comments-permalink']",
    "faceplate-timeago",
    "faceplate-tracker",
  ];

  const HIGHLIGHT_NAME = "lorikeet-speaking";
  const STYLE_ID = "lorikeet-highlight-style";
  const FALLBACK_CLASS = "lorikeet-speaking-block";
  const ID_ATTR = "data-lorikeet-id";

  function normalizeText(raw) {
    return (raw || "")
      .replace(/\r\n/g, "\n")
      .replace(/[ \t\f\v]+/g, " ")
      .replace(/\n[ \t]+/g, "\n")
      .replace(/\n{3,}/g, "\n\n")
      .trim();
  }

  function normalizeFlat(raw) {
    return (raw || "").replace(/\s+/g, " ").trim();
  }

  function cleanCloneText(el, selectors = NOISE_SELECTORS) {
    const clone = el.cloneNode(true);
    for (const selector of selectors) {
      clone.querySelectorAll(selector).forEach((node) => node.remove());
    }
    return normalizeText(clone.innerText || clone.textContent || "");
  }

  function hashString(str) {
    let h = 2166136261;
    for (let i = 0; i < str.length; i += 1) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return (h >>> 0).toString(36);
  }

  function extractArticleText() {
    const candidates = [
      document.querySelector("article"),
      document.querySelector("[role='main']"),
      document.querySelector("main"),
    ].filter(Boolean);

    for (const el of candidates) {
      const text = cleanCloneText(el);
      if (text.length >= 40) {
        return text;
      }
    }

    if (document.body) {
      return cleanCloneText(document.body);
    }
    return "";
  }

  function extractSelectionText() {
    const sel = window.getSelection ? window.getSelection() : null;
    return normalizeText(sel ? sel.toString() : "");
  }

  function extractRedditBlocks() {
    const items = [];
    const seenLocal = new Set();

    const posts = document.querySelectorAll("shreddit-post");
    posts.forEach((post, idx) => {
      const id =
        post.getAttribute("id") ||
        post.getAttribute("thingid") ||
        post.getAttribute("permalink") ||
        `post-${idx}`;
      if (seenLocal.has(id)) return;
      const titleEl = post.querySelector("[slot='title'], h1");
      const bodyEl = post.querySelector(
        "[slot='text-body'], [id$='-post-rtjson-content'], .md"
      );
      const title = titleEl ? cleanCloneText(titleEl, REDDIT_NOISE_SELECTORS) : "";
      const body = bodyEl ? cleanCloneText(bodyEl, REDDIT_NOISE_SELECTORS) : "";
      const text = normalizeText([title, body].filter(Boolean).join("\n\n"));
      if (text.length < 2) return;
      post.setAttribute(ID_ATTR, id);
      seenLocal.add(id);
      items.push({ id, text });
    });

    const comments = document.querySelectorAll("shreddit-comment");
    comments.forEach((comment, idx) => {
      const id =
        comment.getAttribute("thingid") ||
        comment.getAttribute("id") ||
        `comment-${idx}`;
      if (seenLocal.has(id)) return;
      const bodyEl =
        comment.querySelector("[slot='comment']") ||
        comment.querySelector("[id$='-comment-rtjson-content']") ||
        comment.querySelector(".md");
      if (!bodyEl) return;
      const text = cleanCloneText(bodyEl, REDDIT_NOISE_SELECTORS);
      if (text.length < 2) return;
      bodyEl.setAttribute(ID_ATTR, id);
      seenLocal.add(id);
      items.push({ id, text });
    });

    return items;
  }

  function extractGenericBlocks() {
    const root =
      document.querySelector("article") ||
      document.querySelector("[role='main']") ||
      document.querySelector("main") ||
      document.body;
    if (!root) return [];

    const candidates = root.querySelectorAll("h1, h2, h3, h4, p, blockquote, li");
    const items = [];
    const seenLocal = new Set();

    for (const el of candidates) {
      if (el.closest(NOISE_SELECTORS.join(","))) continue;
      // Skip list items that contain nested paragraphs already captured.
      if (el.tagName === "LI" && el.querySelector("p")) continue;
      const text = cleanCloneText(el, NOISE_SELECTORS);
      if (text.length < 15) continue;
      const id = `blk-${hashString(normalizeFlat(text).toLowerCase())}`;
      if (seenLocal.has(id)) continue;
      el.setAttribute(ID_ATTR, id);
      seenLocal.add(id);
      items.push({ id, text });
    }

    return items;
  }

  function extractIncrementalBlocks() {
    if (
      document.querySelector("shreddit-post") ||
      document.querySelector("shreddit-comment")
    ) {
      return extractRedditBlocks();
    }
    return extractGenericBlocks();
  }

  function ensureHighlightStyle() {
    if (document.getElementById(STYLE_ID)) return;
    const style = document.createElement("style");
    style.id = STYLE_ID;
    style.textContent = `
      ::highlight(${HIGHLIGHT_NAME}) {
        background-color: rgba(250, 204, 21, 0.42);
        color: inherit;
      }
      .${FALLBACK_CLASS} {
        outline: 2px solid rgba(250, 204, 21, 0.85) !important;
        outline-offset: 2px !important;
        border-radius: 4px;
      }
    `;
    (document.head || document.documentElement).appendChild(style);
  }

  function clearHighlight() {
    if (globalThis.CSS && globalThis.CSS.highlights) {
      globalThis.CSS.highlights.delete(HIGHLIGHT_NAME);
    }
    document
      .querySelectorAll(`.${FALLBACK_CLASS}`)
      .forEach((el) => el.classList.remove(FALLBACK_CLASS));
  }

  function buildNormalizedIndex(root) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        if (!node.nodeValue || !node.nodeValue.trim()) {
          return NodeFilter.FILTER_REJECT;
        }
        const parent = node.parentElement;
        if (!parent) return NodeFilter.FILTER_REJECT;
        const tag = parent.tagName;
        if (
          tag === "SCRIPT" ||
          tag === "STYLE" ||
          tag === "NOSCRIPT" ||
          tag === "BUTTON" ||
          tag === "SVG"
        ) {
          return NodeFilter.FILTER_REJECT;
        }
        return NodeFilter.FILTER_ACCEPT;
      },
    });

    const parts = [];
    const map = []; // each entry: { node, offset }
    let prevSpace = true;

    let current;
    while ((current = walker.nextNode())) {
      const value = current.nodeValue;
      for (let i = 0; i < value.length; i += 1) {
        const ch = value[i];
        if (/\s/.test(ch)) {
          if (!prevSpace) {
            parts.push(" ");
            map.push({ node: current, offset: i });
            prevSpace = true;
          }
        } else {
          parts.push(ch);
          map.push({ node: current, offset: i });
          prevSpace = false;
        }
      }
      if (!prevSpace) {
        parts.push(" ");
        map.push({ node: current, offset: value.length });
        prevSpace = true;
      }
    }

    while (parts.length && parts[parts.length - 1] === " ") {
      parts.pop();
      map.pop();
    }

    return { text: parts.join(""), map };
  }

  function findSentenceSpan(haystack, needle) {
    const cleanNeedle = normalizeFlat(needle);
    if (!cleanNeedle) return null;

    const lowerHay = haystack.toLowerCase();
    const lowerNeedle = cleanNeedle.toLowerCase();

    let idx = lowerHay.indexOf(lowerNeedle);
    if (idx !== -1) {
      return { start: idx, end: idx + lowerNeedle.length };
    }

    // Fallback: match leading prefix if trailing punctuation/markdown differed.
    if (lowerNeedle.length > 24) {
      const prefix = lowerNeedle.slice(0, Math.min(36, lowerNeedle.length));
      idx = lowerHay.indexOf(prefix);
      if (idx !== -1) {
        return {
          start: idx,
          end: Math.min(haystack.length, idx + lowerNeedle.length),
        };
      }
    }

    return null;
  }

  function scrollRangeIfNeeded(range) {
    const rect = range.getBoundingClientRect();
    if (!rect || (rect.width === 0 && rect.height === 0)) return;
    const vh = window.innerHeight || document.documentElement.clientHeight;
    if (rect.top < 48 || rect.bottom > vh - 48) {
      const targetTop = Math.max(0, window.scrollY + rect.top - vh * 0.28);
      window.scrollTo({ top: targetTop, behavior: "smooth" });
    }
  }

  function highlightSentence(itemId, sentenceText) {
    clearHighlight();
    if (!itemId && !sentenceText) return { ok: true, mode: "cleared" };

    ensureHighlightStyle();

    let container = null;
    if (itemId) {
      const escaped =
        globalThis.CSS && typeof globalThis.CSS.escape === "function"
          ? globalThis.CSS.escape(itemId)
          : itemId.replace(/["\\]/g, "\\$&");
      container = document.querySelector(`[${ID_ATTR}="${escaped}"]`);
    }
    const root = container || document.body;
    if (!root) return { ok: false, mode: "none" };

    if (
      sentenceText &&
      globalThis.CSS &&
      globalThis.CSS.highlights &&
      typeof globalThis.Highlight === "function"
    ) {
      const index = buildNormalizedIndex(root);
      const span = findSentenceSpan(index.text, sentenceText);
      if (span && span.start < index.map.length && span.end > span.start) {
        const startPos = index.map[span.start];
        const endEntry = index.map[Math.min(span.end - 1, index.map.length - 1)];
        try {
          const range = document.createRange();
          range.setStart(startPos.node, startPos.offset);
          const endLen = endEntry.node.nodeValue
            ? endEntry.node.nodeValue.length
            : 0;
          range.setEnd(endEntry.node, Math.min(endEntry.offset + 1, endLen));
          globalThis.CSS.highlights.set(
            HIGHLIGHT_NAME,
            new globalThis.Highlight(range)
          );
          scrollRangeIfNeeded(range);
          return { ok: true, mode: "sentence" };
        } catch {
          // Fall through to block fallback if range construction fails.
        }
      }
    }

    if (container) {
      container.classList.add(FALLBACK_CLASS);
      const rect = container.getBoundingClientRect();
      const vh = window.innerHeight || document.documentElement.clientHeight;
      if (rect.top < 48 || rect.bottom > vh - 48) {
        container.scrollIntoView({ behavior: "smooth", block: "center" });
      }
      return { ok: true, mode: "block" };
    }

    return { ok: false, mode: "miss" };
  }

  function scrollAndWait(timeoutMs = 1500, debounceMs = 250) {
    return new Promise((resolve) => {
      const prevY = window.scrollY;
      const vh = window.innerHeight || document.documentElement.clientHeight || 800;
      const maxY = Math.max(
        0,
        (document.documentElement.scrollHeight || 0) - vh
      );
      const nextY = Math.min(maxY, prevY + Math.round(vh * 0.85));
      window.scrollTo({ top: nextY, behavior: "instant" });
      const scrolled = window.scrollY !== prevY || nextY !== prevY;

      let mutated = false;
      let done = false;
      let debounceTimer = null;
      let maxTimer = null;

      const finish = () => {
        if (done) return;
        done = true;
        observer.disconnect();
        if (debounceTimer) clearTimeout(debounceTimer);
        if (maxTimer) clearTimeout(maxTimer);
        resolve({ scrolled, mutated, scrollY: window.scrollY, maxY });
      };

      const observer = new MutationObserver(() => {
        mutated = true;
        if (debounceTimer) clearTimeout(debounceTimer);
        debounceTimer = setTimeout(finish, debounceMs);
      });

      if (document.body) {
        observer.observe(document.body, { childList: true, subtree: true });
      }
      maxTimer = setTimeout(finish, timeoutMs);
    });
  }

  globalThis.__lorikeetExtract = function (mode) {
    if (mode === "selection") {
      return extractSelectionText();
    }
    if (mode === "incremental") {
      return extractIncrementalBlocks();
    }
    return extractArticleText();
  };

  globalThis.__lorikeetHighlight = highlightSentence;
  globalThis.__lorikeetClearHighlight = clearHighlight;
  globalThis.__lorikeetScrollAndWait = scrollAndWait;
})();