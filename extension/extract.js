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

  function normalizeText(raw) {
    return (raw || "")
      .replace(/\r\n/g, "\n")
      .replace(/[ \t\f\v]+/g, " ")
      .replace(/\n[ \t]+/g, "\n")
      .replace(/\n{3,}/g, "\n\n")
      .trim();
  }

  function cleanCloneText(el) {
    const clone = el.cloneNode(true);
    for (const selector of NOISE_SELECTORS) {
      clone.querySelectorAll(selector).forEach((node) => node.remove());
    }
    return normalizeText(clone.innerText || clone.textContent || "");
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

  globalThis.__kokoroExtract = function (mode) {
    if (mode === "selection") {
      return extractSelectionText();
    }
    return extractArticleText();
  };
})();
