import { fetchRetry } from "./fetch.js";
import { newFindings } from "./model.js";

const BASE = new URL("../py/", import.meta.url).href;

const EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

const LIMIT_MS = 90_000;

let worker = null;
let manifest = null;
let queue = Promise.resolve();

export async function loadManifest({ limit = LIMIT_MS } = {}) {
  if (manifest) return manifest;
  const controller = new AbortController();
  let timer;
  const expired = new Promise((_, reject) => {
    timer = setTimeout(() => {
      reject(new Error("timeout"));
      controller.abort();
    }, limit);
  });
  const load = async () => {
    const response = await fetchRetry(`${BASE}manifest.json`, { get: (url) => fetch(url, { signal: controller.signal }) });
    return response.json();
  };
  try {
    manifest = await Promise.race([load(), expired]);
  } finally {
    clearTimeout(timer);
  }
  return manifest;
}

function stop() {
  worker?.terminate();
  worker = null;
}

function execute({ period, change, rules, onStep, limit = LIMIT_MS }) {
  const own = (worker ??= new Worker(new URL("live-worker.js", import.meta.url), { type: "module" }));
  return new Promise((resolve, reject) => {
    let stage = "load";
    const fail = (failed, message) => {
      clearTimeout(timer);
      if (worker === own) stop();
      reject(Object.assign(new Error(message), { stage: failed }));
    };
    const timer = setTimeout(() => fail(stage, "timeout"), limit);
    worker.onerror = (event) => fail("load", event.message || "worker");
    worker.onmessage = ({ data }) => {
      if (data.type === "step") {
        if (data.id === "check" || data.id === "report") stage = "run";
        onStep(data);
      } else if (data.type === "error") fail(data.stage, data.message);
      else {
        clearTimeout(timer);
        resolve(data);
      }
    };
    worker.postMessage({ base: BASE, manifest, period, change, rules });
  });
}

export async function runLive({ previous, ...options }) {
  if (previous) URL.revokeObjectURL(previous.url);
  const turn = queue.then(() => execute(options));
  queue = turn.catch(() => {});
  const outcome = await turn;
  return {
    ...outcome,
    fresh: outcome.baseline ? newFindings(outcome.result.findings, outcome.baseline) : [],
    url: URL.createObjectURL(new Blob([outcome.report], { type: EXCEL })),
  };
}
