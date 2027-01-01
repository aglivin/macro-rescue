import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { pickLanguage, texts, translator } from "../../site/js/i18n.js";

const read = (path) => readFile(new URL(`../../site/${path}`, import.meta.url), "utf8");

test("all languages have the same keys and placeholders", () => {
  const names = (text) => [...new Set(text.match(/\{\w+\}/g) ?? [])].sort();
  assert.deepEqual(Object.keys(texts), ["de", "en", "ru"]);
  for (const language of ["en", "ru"]) {
    assert.deepEqual(Object.keys(texts[language]), Object.keys(texts.de));
    for (const key of Object.keys(texts.de)) assert.deepEqual(names(texts[language][key]), names(texts.de[key]), `${language} ${key}`);
  }
});

test("German is the language when the address names no known one", () => {
  for (const language of ["de", "en", "ru"]) assert.equal(pickLanguage(`?lang=${language}`), language);
  for (const search of ["", "?lang=", "?lang=fr", "?lang=toString"]) assert.equal(pickLanguage(search), "de");
});

test("the page has a button for every language", async () => {
  const page = await read("index.html");
  assert.deepEqual([...page.matchAll(/data-lang="(\w+)"/g)].map((match) => match[1]), Object.keys(texts));
});

test("Russian counts use three forms", () => {
  const t = translator("ru");
  const expected = { 0: "0 замечаний.", 1: "1 замечание.", 2: "2 замечания.", 5: "5 замечаний.", 11: "11 замечаний.", 21: "21 замечание.", 112: "112 замечаний." };
  for (const [n, text] of Object.entries(expected)) assert.equal(t("c5_findings", { n }), text);
  assert.equal(t("c3_cells", { n: "1\u00a0344" }), "1\u00a0344 ячейки");
});

test("every Russian plural names a placeholder and three forms", () => {
  for (const [key, text] of Object.entries(texts.ru)) {
    for (const [, name, forms] of text.matchAll(/\{(\w+)\|([^}]*)\}/g)) {
      assert.ok(text.includes(`{${name}}`), key);
      assert.equal(forms.split("|").length, 3, key);
    }
  }
});

test("Russian texts are Russian and use one term each", () => {
  const same = ["flow_sharepoint", "flow_automate", "flow_teams", "number_1", "number_2", "number_3", "number_4", "number_5"];
  for (const [key, text] of Object.entries(texts.ru)) {
    if (!same.includes(key)) assert.match(text, /[а-яё]/i, key);
    assert.doesNotMatch(text, /[äöüß„“]|[Бб]ренд|[Нн]аходк|[Тт]рекинг| Ва[шм]/, key);
  }
});

test("the page says what did not run", async () => {
  const page = await read("index.html");
  for (const key of ["c3_libreoffice", "c5_prepared"]) assert.match(page, new RegExp(`data-t="${key}"`));
  for (const table of Object.values(texts)) {
    assert.match(table.c3_libreoffice, /LibreOffice.*Microsoft Excel/);
    assert.match(table.c5_prepared, /SharePoint, Power Automate .* Teams.*(Microsoft.365.[Tt]enant|тенант\S* Microsoft 365)/);
  }
});

test("German texts use one term each and the formal address", () => {
  for (const [key, text] of Object.entries(texts.de)) {
    assert.doesNotMatch(text, /Agenturreport|\bFeld(er|ern)?\b|Durchsicht|\b[Dd](u|ein|eine|einen)\b/, key);
  }
});

test("the note of the person exists in all languages", async () => {
  const rules = JSON.parse(await read("data/rules.json"));
  for (const rule of rules) {
    assert.equal(Boolean(rule.note_en), Boolean(rule.note), rule.id);
    assert.equal(Boolean(rule.note_ru), Boolean(rule.note), rule.id);
  }
  assert.match(await read("js/chapter-macro.js"), /note_\$\{language\}/);
});

test("the download has the same name as the report of the program", async () => {
  assert.match(await read("js/chapter-live.js"), /download: `Werbecontrolling_\$\{state\.period\}\.xlsx`/);
});
