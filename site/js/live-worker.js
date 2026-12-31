const VERSION = "314.0.8";
const CDN = `https://cdn.jsdelivr.net/pyodide/v${VERSION}/full/`;
const INTEGRITY = {
  "pyodide.mjs": "sha384-VR+eYp8LZKGhhQ7Nql3TONJIMizM0VRxz87k6V7IyuQHElicjy7ULmkOuB2LFR3b",
  "pyodide.asm.mjs": "sha384-zZV4ZBUhsbFzcmaHqwfipWI/BS8YH7Duesu1Rrtyx1HRqFAyz+Mt/HRiMtNyWdwU",
  "pyodide.asm.wasm": "sha384-L3e25SSwmf8Q0I8qcgGD/PNkK1wyivO8lWFSko3xXQZ8uLNcYkZXJlX8LU3oVH/o",
  "python_stdlib.zip": "sha384-ShW1Tjb4ytDLumQGuwRa/PTLxHcN6agBzp2wIRZSJNK8tEt2QMRDnG69N58KhHqM",
  "pyodide-lock.json": "sha384-o8SQQvpVlZnOl04+3dFTJipKxul9GbViVusA379wlOrfHSgxbzt0yPiqCTxOiYES",
};
const HOME = "/home/pyodide";
const plainFetch = self.fetch.bind(self);

self.fetch = (input, init = {}) => {
  const url = typeof input === "string" ? input : (input.url ?? String(input));
  const integrity = url.startsWith(CDN) ? INTEGRITY[url.slice(CDN.length)] : undefined;
  return plainFetch(input, integrity ? { ...init, integrity } : init);
};

let runtime = null;

async function step(id, work) {
  postMessage({ type: "step", id, state: "running" });
  const start = performance.now();
  const value = await work();
  postMessage({ type: "step", id, state: "done", seconds: (performance.now() - start) / 1000 });
  return value;
}

async function get(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url}: ${response.status}`);
  return response;
}

async function verifiedModule(name) {
  const source = await (await get(CDN + name)).blob();
  const url = URL.createObjectURL(new Blob([source], { type: "text/javascript" }));
  try {
    return await import(url);
  } finally {
    URL.revokeObjectURL(url);
  }
}

async function startPython() {
  const [loader, core, lock] = await Promise.all([
    verifiedModule("pyodide.mjs"),
    verifiedModule("pyodide.asm.mjs"),
    get(`${CDN}pyodide-lock.json`).then((response) => response.text()),
  ]);
  return loader.loadPyodide({
    indexURL: CDN,
    packageBaseUrl: CDN,
    lockFileContents: lock,
    createPyodideModule: core.default,
  });
}

async function save(python, url, path) {
  const bytes = new Uint8Array(await (await get(url)).arrayBuffer());
  python.FS.mkdirTree(path.slice(0, path.lastIndexOf("/")));
  python.FS.writeFile(path, bytes);
}

async function installProgram(python, base, manifest) {
  await python.loadPackage("pyyaml", { messageCallback: () => {} });
  await Promise.all(
    manifest.vendor.map(async (path) =>
      python.unpackArchive(await (await get(base + path)).arrayBuffer(), "zip", { extractDir: `${HOME}/lib` }),
    ),
  );
  await Promise.all(manifest.package.map((path) => save(python, `${base}package/${path}`, `${HOME}/lib/${path}`)));
  await save(python, new URL("../live/runner.py", import.meta.url).href, `${HOME}/lib/runner.py`);
  python.runPython(`import sys; sys.path.insert(0, "${HOME}/lib")`);
  return python.pyimport("runner");
}

async function run({ base, manifest, period, change, rules }) {
  let stage = "load";
  try {
    if (!runtime) {
      const python = await step("python", startPython);
      const runner = await step("packages", () => installProgram(python, base, manifest));
      runtime = { python, runner };
    } else {
      for (const id of ["python", "packages"]) postMessage({ type: "step", id, state: "ready" });
    }
    const { python, runner } = runtime;
    const folder = `${HOME}/input/${period}`;
    await step("files", () =>
      Promise.all(manifest.periods[period].files.map((name) => save(python, `${base}data/${period}/${name}`, `${folder}/${name}`))),
    );
    stage = "run";
    const { result, baseline } = await step("check", () => {
      if (!change) return { result: runner.check(folder), baseline: null };
      const before = runner.check(folder);
      const changed = runner.change_amount(folder, `${HOME}/changed`, change.row, change.amount);
      const value = { result: runner.check(changed), baseline: JSON.parse(runner.as_json(before)).findings };
      before.destroy();
      return value;
    });
    const report = await step("report", () => {
      const list = python.toPy(rules);
      const path = runner.report(result, list, `${HOME}/output/report.xlsx`);
      list.destroy();
      return python.FS.readFile(path);
    });
    const value = JSON.parse(runner.as_json(result));
    result.destroy();
    postMessage({ type: "result", result: value, baseline, report }, [report.buffer]);
  } catch (error) {
    postMessage({ type: "error", stage, message: String(error?.message ?? error) });
  }
}

addEventListener("message", (event) => run(event.data));
