const BASE = new URL("../py/", import.meta.url).href;

let worker = null;
let manifest = null;

export async function loadManifest() {
  if (manifest) return manifest;
  const response = await fetch(`${BASE}manifest.json`);
  if (!response.ok) throw new Error(`manifest.json: ${response.status}`);
  manifest = await response.json();
  return manifest;
}

function stop() {
  worker?.terminate();
  worker = null;
}

export function runLive({ period, change, rules, onStep }) {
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
