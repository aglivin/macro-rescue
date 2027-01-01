import assert from "node:assert/strict";
import { test } from "node:test";
import { forwardTarget } from "../../site/js/navigation.js";

test("forward first finishes the way to the marked chapter", () => {
  assert.equal(forwardTarget({ current: 1, top: 280, more: true }), 1);
  assert.equal(forwardTarget({ current: 1, top: 8, more: true }), 2);
  assert.equal(forwardTarget({ current: 1, top: -300, more: true }), 2);
});

test("forward goes on when the page cannot scroll further", () => {
  assert.equal(forwardTarget({ current: 4, top: 280, more: false }), 5);
});
