import assert from "node:assert/strict";
import { test } from "node:test";
import { formatter, parseAmount } from "../../site/js/format.js";
import { texts, translator } from "../../site/js/i18n.js";

test("amounts are read the way the visitor writes them", () => {
  assert.equal(parseAmount("1.234,50", "de"), 1234.5);
  assert.equal(parseAmount("€ 1.234", "de"), 1234);
  assert.equal(parseAmount("1,234.50", "en"), 1234.5);
  assert.equal(parseAmount("-80", "de"), -80);
  assert.equal(parseAmount("k.A.", "de"), "k.A.");
  assert.equal(parseAmount("1.23.4", "de"), "1.23.4");
  assert.equal(parseAmount("  ", "de"), null);
  assert.equal(parseAmount("1 841,10 €", "ru"), 1841.1);
  assert.equal(parseAmount("1841.10", "ru"), 1841.1);
  assert.equal(parseAmount("1.841,10", "ru"), "1.841,10");
  assert.equal(parseAmount("1.841", "ru"), "1.841");
  assert.equal(parseAmount("k.A.", "ru"), "k.A.");
});

test("a formatted amount can be read again", () => {
  for (const language of ["de", "en", "ru"]) {
    assert.equal(parseAmount(formatter(language).amount(18200.5), language), 18200.5);
  }
});

test("all languages have the same keys and placeholders", () => {
  const holes = (text) => (text.match(/\{\w+\}/g) ?? []).sort();
  for (const language of ["en", "ru"]) {
    assert.deepEqual(Object.keys(texts[language]).sort(), Object.keys(texts.de).sort());
    for (const key of Object.keys(texts.de)) assert.deepEqual(holes(texts[language][key]), holes(texts.de[key]), key);
  }
});

test("placeholders are filled", () => {
  assert.equal(translator("de")("c4_row", { row: 7 }), "Zeile 7");
});

test("the euro sign comes first in English only", () => {
  assert.equal(formatter("de").euro(6800), "6.800,00\u00a0€");
  assert.equal(formatter("en").euro(6800), "€\u00a06,800.00");
  assert.equal(formatter("ru").euro(1841.1), "1\u00a0841,10\u00a0€");
});

test("quarters and dates follow the language", () => {
  assert.equal(formatter("de").period("2026-Q4"), "Q4 2026");
  assert.equal(formatter("en").period("2026-Q4"), "Q4 2026");
  assert.equal(formatter("ru").period("2026-Q4"), "4\u00a0кв. 2026");
  assert.match(formatter("ru").date("2026-12-31"), /^31 декабря 2026/);
});
