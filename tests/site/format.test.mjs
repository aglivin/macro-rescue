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
});

test("a formatted amount can be read again", () => {
  for (const language of ["de", "en"]) {
    assert.equal(parseAmount(formatter(language).amount(18200.5), language), 18200.5);
  }
});

test("both languages have the same keys and placeholders", () => {
  assert.deepEqual(Object.keys(texts.de).sort(), Object.keys(texts.en).sort());
  const holes = (text) => (text.match(/\{\w+\}/g) ?? []).sort();
  for (const key of Object.keys(texts.de)) assert.deepEqual(holes(texts.de[key]), holes(texts.en[key]), key);
});

test("placeholders are filled", () => {
  assert.equal(translator("de")("c4_row", { row: 7 }), "Zeile 7");
});

test("the euro sign follows the number in German only", () => {
  assert.equal(formatter("de").euro(6800), "6.800,00\u00a0€");
  assert.equal(formatter("en").euro(6800), "€\u00a06,800.00");
});
