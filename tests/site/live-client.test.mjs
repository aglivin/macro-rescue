import assert from "node:assert/strict";
import { test } from "node:test";
import { runLive } from "../../site/js/live-client.js";

const workers = [];
let answer = () => {};

globalThis.Worker = class {
  constructor() {
    this.ended = false;
    workers.push(this);
  }
  postMessage() {
    answer(this);
  }
  terminate() {
    this.ended = true;
  }
};

const reply = (worker, data) => queueMicrotask(() => worker.onmessage({ data }));
const options = { period: "2026-Q4", change: null, rules: [], onStep: () => {}, limit: 20 };

test("a silent run fails, ends its worker and frees the queue", { timeout: 2000 }, async () => {
  answer = () => {};
  const silent = runLive(options);
  const waiting = silent.catch(() => {
    answer = (worker) => reply(worker, { type: "result", result: { findings: [] }, baseline: null, report: new Uint8Array(1) });
  });
  const next = waiting.then(() => runLive(options));
  await assert.rejects(silent, { stage: "load" });
  assert.deepEqual((await next).fresh, []);
  assert.equal(workers.length, 2);
  assert.equal(workers[0].ended, true);
  assert.equal(workers[1].ended, false);
});

test("a run that hangs in the check says so", { timeout: 2000 }, async () => {
  answer = (worker) => reply(worker, { type: "step", id: "check", state: "running" });
  workers.at(-1)?.terminate();
  await assert.rejects(runLive(options), { stage: "run" });
});
