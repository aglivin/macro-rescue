import { modelGap } from "../../site/js/model.js";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import * as model from "../../site/js/model.js";

const read = async (name) =>
  JSON.parse(await readFile(new URL(`../../site/data/${name}.json`, import.meta.url), "utf8"));
const key = (kw, brand = "Tarkona") => ({ period: "2026-Q4", brand, media: "TV", kw });

test("differences are computed from the counts", () => {
  assert.equal(model.differences({ cells: 10, equal: 10 }), 0);
  assert.equal(model.differences({ cells: 10, equal: 7 }), 3);
});

test("changed measures ignore equal values", () => {
  const before = { plan: 1, order: 2, agency: null, status: "ok" };
  const after = { plan: 1, order: null, agency: null, status: "pruefen" };
  assert.deepEqual(model.changedMeasures(before, after).map((item) => item.measure), ["order", "status"]);
  assert.deepEqual(model.changedMeasures("ok", "fehlt"), [{ measure: null, before: "ok", after: "fehlt" }]);
});

test("new findings are found by type, cell and amount", () => {
  const old = { type: "abweichung", key: key(41), actual: 10 };
  const same = { ...old, id: "other" };
  const moved = { ...old, actual: 99 };
  assert.deepEqual(model.newFindings([same, moved], [old]), [moved]);
});

test("a quote must stand on the cited lines", () => {
  const modules = [{ name: "Modul1", lines: ["a = 1", "  b = 2", "c = 3"] }];
  const rule = { module: "Modul1", line_from: 2, line_to: 2, quote: "b = 2" };
  assert.equal(model.quoteMatches(rule, modules), true);
  assert.equal(model.quoteMatches({ ...rule, line_from: 3, line_to: 3 }, modules), false);
  assert.equal(model.quoteMatches({ ...rule, module: "Modul9" }, modules), false);
});

test("a cell with two causes counts once both fixes are on", () => {
  const fixes = [
    { rule: "R01", cells: [{ key: key(41), rules: ["R01"] }] },
    { rule: "overlap", cells: [{ key: key(42), rules: ["R01", "R11"] }] },
  ];
  const changed = model.attribution(fixes);
  assert.deepEqual([...model.correctedCells(changed, new Set(["R01"]))], [model.keyId(key(41))]);
  assert.equal(model.correctedCells(changed, new Set(["R01", "R11"])).size, 2);
});

test("a method brings its base along and falls with it", () => {
  const fixes = [
    { rule: "R03", requires: [] },
    { rule: "M01", requires: ["R03"] },
  ];
  const on = model.switched(new Set(), "M01", true, fixes);
  assert.deepEqual([...on].sort(), ["M01", "R03"]);
  assert.deepEqual([...model.switched(on, "M01", false, fixes)], ["R03"]);
  assert.equal(model.switched(on, "R03", false, fixes).size, 0);
});

test("call levels end for circular calls", () => {
  const calls = [{ from: "A", to: "B" }, { from: "B", to: "C" }, { from: "C", to: "B" }];
  assert.deepEqual([...model.callLevels(calls)], [["A", 0], ["B", 1], ["C", 2]]);
  assert.equal(model.callLevels([{ from: "X", to: "X" }]).get("X"), 0);
});

test("the site data fits together", async () => {
  const [legacy, rules, comparison, cells, findings, brands] = await Promise.all(
    ["legacy", "rules", "comparison", "cells", "findings", "brands"].map(read),
  );
  for (const rule of rules) assert.ok(model.quoteMatches(rule, legacy.modules), rule.id);
  const single = comparison.fixes.filter((fix) => !model.isShared(fix)).map((fix) => fix.rule);
  const changed = model.attribution(comparison.fixes);
  assert.equal(changed.size, comparison.total_changed);
  assert.equal(model.correctedCells(changed, new Set(single)).size, comparison.total_changed);
  const known = new Set(Object.values(cells).flatMap((pair) => pair.legacy.map((cell) => model.keyId(cell.key))));
  for (const id of changed.keys()) assert.ok(known.has(id), id);
  assert.equal(model.sum(comparison.fixes.map((fix) => fix.cells_changed)), comparison.total_changed);
  assert.deepEqual(Object.keys(cells), Object.keys(findings));
  assert.deepEqual(comparison.periods.map((period) => period.period), Object.keys(cells));
  for (const list of Object.values(findings)) {
    for (const finding of list) assert.ok(finding.sources.length > 0, finding.id);
  }
  for (const row of brands.evaluation) assert.ok(model.methodKind(row.method), row.method);
});

test("the gap of a run without the model is counted against the stored result", () => {
  const stored = Array(50).fill({});
  assert.equal(modelGap(Array(51).fill({}), stored), 1);
  assert.equal(modelGap(Array(50).fill({}), stored), 0);
});
