export const TRIES = 4;
const FIRST_WAIT = 200;
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export async function fetchRetry(url, { get = (target) => fetch(target), wait = pause } = {}) {
  const name = String(url).split("/").at(-1);
  for (let attempt = 1; ; attempt += 1) {
    let problem;
    try {
      const response = await get(url);
      if (response.ok) return response;
      problem = Object.assign(new Error(`${name}: ${response.status}`), { final: response.status < 500 });
    } catch (error) {
      problem = new Error(`${name}: ${error.message}`);
    }
    if (problem.final || attempt === TRIES) throw problem;
    await wait(FIRST_WAIT * 2 ** (attempt - 1));
  }
}
