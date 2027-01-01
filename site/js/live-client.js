import { fetchRetry } from "./fetch.js";
import { newFindings } from "./model.js";

const BASE = new URL("../py/", import.meta.url).href;

const EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

let worker = null;
let manifest = null;
let queue = Promise.resolve();

export async function loadManifest() {
  if (manifest) return manifest;
  const response = await fetchRetry(`${BASE}manifest.json`);
  manifest = await response.json();
  return manifest;
}

function stop() {
  worker?.terminate();
  worker = null;
}

function execute({ period, change, rules, onStep }) {
  worker ??= new Worker(new URL("live-worker.js", import.meta.url), { type: "module" });
  return new Promise((resolve, reject) => {
    const fail = (stage, message) => {
      stop();
      reject(Object.assign(new Error(message), { stage }));
    };
    worker.onerror = (event) => fail("load", event.message || "worker");
    worker.onmessage = ({ data }) => {
      if (data.type === "step") onStep(data);
      else if (data.type === "error") fail(data.stage, data.message);
      else resolve(data);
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
