#!/usr/bin/env node
// Batch-highlight code blocks with highlight.js at build time, so published pages need no
// CDN, no client-side JavaScript, and render correctly in any viewer (same reason as
// katex_render.js).
// stdin:  JSON array of {code, lang, diff}  (code is plain text, not HTML)
// stdout: JSON array of HTML strings for the inside of <code>
const hljs = require("highlight.js");

// hljs leaves function calls and user-defined types uncolored in most grammars. Color them
// in the text it left alone (outside every <span>), so calls read the way an editor shows them.
// Types are CamelCase names without underscores (OptfolioInputs, PlantCategory), so variables
// such as K_gnd_plants or CHILCA stay plain.
const TOKEN = /\b([A-Z][a-z0-9]+(?:[A-Z][a-z0-9]*)*)\b(?!\()|([A-Za-z_][A-Za-z0-9_!]*)(?=\()/g;
const PLAIN = new Set(["text", "txt", "plaintext"]);

function colorPlainText(html) {
  let depth = 0;
  return html.split(/(<[^>]+>)/).map((part) => {
    if (part.startsWith("</span")) { depth--; return part; }
    if (part.startsWith("<span")) { depth++; return part; }
    if (part.startsWith("<") || depth > 0) return part;
    return part.replace(TOKEN, (m, type) => `<span class="${type ? "ty" : "fn"}">${m}</span>`);
  }).join("");
}

function highlight(code, lang) {
  if (lang && hljs.getLanguage(lang)) {
    return hljs.highlight(code, { language: lang, ignoreIllegals: true }).value;
  }
  return hljs.highlightAuto(code).value;
}

function render({ code, lang, diff }) {
  if (PLAIN.has(lang)) return highlight(code, lang);
  if (!diff) return colorPlainText(highlight(code, lang));

  // A unified diff prefixes every line with +, - or a space; a looser block prefixes only the
  // changed lines. Strip the markers, highlight the code as code, then mark each line.
  let lines = code.split("\n");
  const unified = lines.every((l) => l === "" || /^[+\- ]/.test(l));
  const marks = lines.map((l) => (/^[+-]/.test(l) ? l[0] : " "));
  lines = lines.map((l, i) => (marks[i] !== " " || (unified && l[0] === " ") ? l.slice(1) : l));

  // Highlighted spans never cross a newline for the short snippets these pages show; if one
  // did, its line would just lose its color, not break the page.
  const html = colorPlainText(highlight(lines.join("\n"), lang));
  return html.split("\n").map((l, i) => {
    const cls = marks[i] === "+" ? " add" : marks[i] === "-" ? " del" : "";
    return `<span class="ln${cls}">${l || " "}</span>`;
  }).join("");
}

let raw = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (c) => (raw += c));
process.stdin.on("end", () => {
  process.stdout.write(JSON.stringify(JSON.parse(raw).map(render)));
});
