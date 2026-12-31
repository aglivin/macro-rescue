import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { texts } from "../../site/js/i18n.js";

const read = (path) => readFile(new URL(`../../site/${path}`, import.meta.url), "utf8");

test("both languages have the same keys and placeholders", () => {
  assert.deepEqual(Object.keys(texts.de), Object.keys(texts.en));
  const names = (text) => [...new Set(text.match(/\{\w+\}/g) ?? [])].sort();
  for (const key of Object.keys(texts.de)) assert.deepEqual(names(texts.de[key]), names(texts.en[key]), key);
});

test("the page says what did not run", async () => {
  const page = await read("index.html");
  for (const key of ["c3_libreoffice", "c5_prepared"]) assert.match(page, new RegExp(`data-t="${key}"`));
  for (const table of Object.values(texts)) {
    assert.match(table.c3_libreoffice, /LibreOffice.*Microsoft Excel/);
    assert.match(table.c5_prepared, /SharePoint, Power Automate .* Teams.*Microsoft.365.[Tt]enant/);
  }
});

test("German texts use one term each and the formal address", () => {
  for (const [key, text] of Object.entries(texts.de)) {
    assert.doesNotMatch(text, /Agenturreport|\bFeld(er|ern)?\b|Durchsicht|\b[Dd](u|ein|eine|einen)\b/, key);
  }
});

test("the note of the person exists in both languages", async () => {
  const rules = JSON.parse(await read("data/rules.json"));
  for (const rule of rules) assert.equal(Boolean(rule.note_en), Boolean(rule.note), rule.id);
  assert.match(await read("js/chapter-macro.js"), /note_en/);
});

test("the download has the same name as the report of the program", async () => {
  assert.match(await read("js/chapter-live.js"), /download: `Werbecontrolling_\$\{state\.period\}\.xlsx`/);
});
