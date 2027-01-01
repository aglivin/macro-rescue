import assert from "node:assert/strict";
import { test } from "node:test";
import { loadManifest, runLive } from "../../site/js/live-client.js";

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

test("a late error of an ended worker leaves the new one alone", { timeout: 2000 }, async () => {
  answer = () => {};
  await assert.rejects(runLive(options), { message: "timeout" });
  const ended = workers.at(-1);
  answer = (worker) => {
    ended.onerror({ message: "late" });
    reply(worker, { type: "result", result: { findings: [] }, baseline: null, report: new Uint8Array(1) });
  };
  await runLive(options);
  assert.notEqual(workers.at(-1), ended);
  assert.equal(workers.at(-1).ended, false);
});

test("a manifest that never answers fails and can be asked again", { timeout: 2000 }, async () => {
  let signal;
  globalThis.fetch = (url, init) => {
    signal = init.signal;
    return new Promise(() => {});
  };
  await assert.rejects(loadManifest({ limit: 20 }), { message: "timeout" });
  assert.equal(signal.aborted, true);
  globalThis.fetch = async () => ({ ok: true, json: async () => ({ periods: {} }) });
  assert.deepEqual(await loadManifest({ limit: 20 }), { periods: {} });
});
