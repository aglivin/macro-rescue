import { h } from "./dom.js";
import { fetchRetry } from "./fetch.js";
import { formatter } from "./format.js";
import { pickLanguage, translator } from "./i18n.js";
import { createNavigation } from "./navigation.js";
import { createLive } from "./chapter-live.js";
import { createMacro } from "./chapter-macro.js";
import { createProblem } from "./chapter-problem.js";
import { createProof } from "./chapter-proof.js";
import { createResult } from "./chapter-result.js";
import { createStart } from "./start.js";

const FILES = ["legacy", "rules", "comparison", "cells", "findings", "brands", "quality", "run"];
const byId = (id) => document.getElementById(id);

let language = pickLanguage(location.search);
let data = null;
let chapters = [];
const navigation = createNavigation(byId("steps"));

async function load(name) {
  const response = await fetchRetry(`data/${name}.json`);
  return [name, await response.json()];
}

function renderFooter(t, f) {
  const { run } = data;
  const values = { model: run.model, date: f.date(run.recorded_on), calls: f.whole(run.llm_calls) };
  byId("footer-run").replaceChildren(t("footer_run", values));
}

function render() {
  const t = translator(language);
  const f = formatter(language);
  document.documentElement.lang = language;
  document.title = `macro-rescue: ${t("s_title")}`;
  const counts = data ? Object.fromEntries(Object.entries(data.quality).filter(([, value]) => Number.isFinite(value)).map(([name, value]) => [name, f.whole(value)])) : null;
  for (const node of document.querySelectorAll("[data-t]")) node.textContent = t(node.dataset.t);
  for (const node of document.querySelectorAll("[data-quality]")) node.textContent = counts ? t(node.dataset.quality, counts) : "";
  for (const node of document.querySelectorAll("[data-t-label]")) {
    node.setAttribute("aria-label", t(node.dataset.tLabel));
  }
  for (const button of document.querySelectorAll("[data-lang]")) {
    button.setAttribute("aria-pressed", String(button.dataset.lang === language));
  }
  navigation.render(t);
  if (!data) return;
  for (const chapter of chapters) chapter({ t, f, data, language });
  renderFooter(t, f);
}

function setLanguage(next) {
  language = next;
  const url = new URL(location.href);
  url.searchParams.set("lang", next);
  history.replaceState(null, "", url);
  render();
}

function toggleTheme() {
  const root = document.documentElement;
  const system = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  const next = (root.dataset.theme ?? system) === "dark" ? "light" : "dark";
  root.dataset.theme = next;
  try {
    localStorage.setItem("macro-rescue-theme", next);
  } catch {
    return;
  }
}

for (const button of document.querySelectorAll("[data-lang]")) {
  button.addEventListener("click", () => setLanguage(button.dataset.lang));
}
byId("theme").addEventListener("click", toggleTheme);
render();

try {
  data = Object.fromEntries(await Promise.all(FILES.map(load)));
  chapters = [
    createStart(byId("s-start"), byId("start-status")),
    createProblem(byId("s-problem")),
    createMacro(byId("s-makro")),
    createProof(byId("s-beweis")),
    createResult(byId("s-ergebnis")),
    createLive(byId("s-ablauf")),
  ];
  render();
  navigation.restore();
} catch (error) {
  const notice = byId("load-error");
  notice.hidden = false;
  notice.replaceChildren(translator(language)("load_error"), " ", h("small", null, error.message));
}
