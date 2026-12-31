import assert from "node:assert/strict";
import { test } from "node:test";
import { TRIES, fetchRetry } from "../../site/js/fetch.js";

const calm = async () => {};

function server(...answers) {
  const calls = [];
  const get = async (url) => {
    calls.push(url);
    const answer = answers.length > 1 ? answers.shift() : answers[0];
    if (answer instanceof Error) throw answer;
    return { ok: answer < 400, status: answer };
  };
  return { calls, get };
}

test("a reset connection is tried again", async () => {
  const { calls, get } = server(new TypeError("reset"), 503, 200);
  assert.equal((await fetchRetry("data/run.json", { get, wait: calm })).status, 200);
  assert.equal(calls.length, 3);
});

test("a dead server ends with the file name in the message", async () => {
  const { calls, get } = server(new TypeError("Failed to fetch"));
  await assert.rejects(fetchRetry("data/run.json", { get, wait: calm }), /run\.json: Failed to fetch/);
  assert.equal(calls.length, TRIES);
});

test("a missing file is not asked for twice", async () => {
  const { calls, get } = server(404);
  await assert.rejects(fetchRetry("data/run.json", { get, wait: calm }), /run\.json: 404/);
  assert.equal(calls.length, 1);
});

test("the wait grows with every try", async () => {
  const waits = [];
  const { get } = server(new TypeError("reset"));
  await assert.rejects(fetchRetry("a.json", { get, wait: async (ms) => waits.push(ms) }));
  assert.equal(waits.length, TRIES - 1);
  assert.deepEqual(waits, [...waits].sort((a, b) => a - b));
});
