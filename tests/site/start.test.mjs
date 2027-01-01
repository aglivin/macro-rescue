import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { texts } from "../../site/js/i18n.js";
import { demoChange, demoRow, storedExample } from "../../site/js/model.js";

const read = (path) => readFile(new URL(`../../site/${path}`, import.meta.url), "utf8");
const [findings, cells] = (await Promise.all(["data/findings.json", "data/cells.json"].map(read))).map(JSON.parse);

const cell = (kw, amount, change = {}) => ({
  key: { period: "2026-Q4", brand: "Tarkona", media: "Online", kw },
  plan: amount,
  order: amount,
  agency: amount,
  status: "ok",
  ...change,
});

test("the one-click change takes the largest advertising where everything matches", () => {
  const corrected = [
    cell(41, 100),
    cell(42, 300),
    cell(43, 900, { agency: 800 }),
    cell(44, 900, { status: "pruefen" }),
    cell(45, 900),
    cell(46, 900, { key: { ...cell(46, 900).key, media: "TV" } }),
  ];
  const known = { "2026-Q4": [{ key: cell(45).key }] };
  const change = demoChange(known, { "2026-Q3": { corrected: [cell(40, 999)] }, "2026-Q4": { corrected } });
  assert.deepEqual([change.cell.key.kw, change.before, change.after], [42, 300, 450]);
  assert.equal(demoChange({ "2026-Q4": [] }, { "2026-Q4": { corrected: [] } }), null);
});

test("the changed row is used only when it is the only one", () => {
  const row = { row: 7, brand: "Tarkona", media: "Online", kw: "KW 42" };
  const change = { cell: cell(42, 300) };
  assert.equal(demoRow([row, { ...row, row: 8, kw: 43 }], change), 7);
  assert.equal(demoRow([row, { ...row, row: 8 }], change), null);
});

test("the stored example has three amounts and fits its finding", () => {
  const { finding, cell: stored } = storedExample(findings, cells);
  assert.equal(stored.order, finding.expected);
  assert.equal(stored.agency, finding.actual);
  assert.equal(stored.plan, stored.order);
  assert.equal(finding.type, "abweichung");
});

test("the overview uses no technical words", () => {
  for (const table of Object.values(texts)) {
    for (const [key, text] of Object.entries(table)) {
      if (key.startsWith("s_")) assert.doesNotMatch(text, /VBA|Python|Makro|macro|макрос|Zelle|\bcell|ячейк|golden|Premium/i, key);
    }
  }
});

test("the overview stands first and the chapters keep their addresses", async () => {
  const page = await read("index.html");
  const ids = [...page.matchAll(/<section class="chapter" id="(\w+)"/g)].map((match) => match[1]);
  assert.deepEqual(ids, ["start", "problem", "makro", "beweis", "ergebnis", "ablauf"]);
  assert.equal(page.match(/<h1 /g).length, 1);
});
