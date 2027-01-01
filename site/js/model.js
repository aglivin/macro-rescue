export const STATUSES = ["ok", "pruefen", "fehlt", "leer"];
export const SEVERITIES = ["hoch", "mittel", "niedrig"];
export const KINDS = ["rule", "mistake", "question", "dead"];
const MEASURES = ["plan", "order", "agency", "tracking", "status"];

export function keyId(key) {
  return [key.period, key.brand, key.media, key.kw].join("|");
}

export function distinct(values) {
  return [...new Set(values)];
}

export function countBy(items, pick) {
  const counts = new Map();
  for (const item of items) counts.set(pick(item), (counts.get(pick(item)) ?? 0) + 1);
  return counts;
}

export function weeksOf(cells) {
  return distinct(cells.map((cell) => cell.key.kw)).sort((a, b) => a - b);
}

export function groupFindings(findings) {
  const groups = new Map();
  for (const finding of findings) {
    const id = keyId(finding.key);
    if (!groups.has(id)) groups.set(id, []);
    groups.get(id).push(finding);
  }
  return groups;
}

export function bySeverity(findings) {
  return [...findings].sort(
    (a, b) => SEVERITIES.indexOf(a.severity) - SEVERITIES.indexOf(b.severity),
  );
}

export function differences(period) {
  return period.cells - period.equal;
}

export function changedMeasures(before, after) {
  if (before === null || typeof before !== "object") {
    return before === after ? [] : [{ measure: null, before, after }];
  }
  return MEASURES.filter((name) => (before[name] ?? null) !== (after?.[name] ?? null)).map(
    (measure) => ({ measure, before: before[measure] ?? null, after: after?.[measure] ?? null }),
  );
}

export function isShared(fix) {
  return Array.isArray(fix.rules);
}

export function switched(active, rule, on, fixes) {
  const next = new Set(active);
  if (on) {
    next.add(rule);
    for (const base of fixes.find((fix) => fix.rule === rule).requires) next.add(base);
  } else {
    next.delete(rule);
    for (const fix of fixes) if (fix.requires?.includes(rule)) next.delete(fix.rule);
  }
  return next;
}

export function attribution(fixes) {
  return new Map(fixes.flatMap((fix) => fix.cells.map((cell) => [keyId(cell.key), cell.rules])));
}

export function correctedCells(changed, active) {
  return new Set([...changed].filter(([, rules]) => rules.every((rule) => active.has(rule))).map(([id]) => id));
}

export function quoteMatches(rule, modules) {
  const module = modules.find((item) => item.name === rule.module);
  if (!module) return false;
  const squash = (text) => text.replace(/\s+/g, " ").trim();
  const cited = module.lines.slice(rule.line_from - 1, rule.line_to).join("\n");
  return squash(rule.quote) !== "" && squash(cited).includes(squash(rule.quote));
}

export function findingId(finding) {
  return [finding.type, keyId(finding.key), finding.actual].join("|");
}

export function newFindings(result, baseline) {
  const known = new Set(baseline.map(findingId));
  return result.filter((finding) => !known.has(findingId(finding)));
}

export function modelGap(live, stored) {
  return live.length - stored.length;
}

const onlineOnly = (item) => item.key.media === "Online";
const latest = (periods) => Object.keys(periods).sort().at(-1);
const largest = (items, size) => [...items].sort((a, b) => size(b) - size(a))[0] ?? null;

export function storedExample(findings, cells) {
  const period = latest(findings);
  const byKey = new Map(cells[period].corrected.map((cell) => [keyId(cell.key), cell]));
  const pairs = findings[period]
    .filter((finding) => finding.type === "abweichung" && onlineOnly(finding))
    .map((finding) => ({ finding, cell: byKey.get(keyId(finding.key)) }))
    .filter(({ cell }) => cell.plan === cell.order);
  return largest(pairs, ({ finding }) => Math.abs(finding.actual - finding.expected));
}

export function demoChange(findings, cells) {
  const period = latest(cells);
  const known = new Set(findings[period].map((finding) => keyId(finding.key)));
  const equal = (cell) => cell.plan > 0 && cell.plan === cell.order && cell.order === cell.agency;
  const calm = cells[period].corrected.filter(
    (cell) => onlineOnly(cell) && cell.status === "ok" && equal(cell) && !known.has(keyId(cell.key)),
  );
  const cell = largest(calm, (item) => item.agency);
  return cell && { cell, before: cell.agency, after: Math.round(cell.agency * 1.5) };
}

export function demoRow(rows, { cell }) {
  const week = (row) => Number(String(row.kw).replace(/\D/g, ""));
  const found = rows.filter((row) => row.brand === cell.key.brand && row.media === cell.key.media && week(row) === cell.key.kw);
  return found.length === 1 ? found[0].row : null;
}

export function callLevels(calls) {
  const targets = new Set(calls.map((call) => call.to));
  const roots = distinct(calls.map((call) => call.from)).filter((name) => !targets.has(name));
  const levels = new Map(roots.map((name) => [name, 0]));
  let frontier = roots;
  while (frontier.length > 0) {
    const next = [];
    for (const call of calls) {
      if (!frontier.includes(call.from) || levels.has(call.to)) continue;
      levels.set(call.to, levels.get(call.from) + 1);
      next.push(call.to);
    }
    frontier = next;
  }
  for (const call of calls) {
    for (const name of [call.from, call.to]) if (!levels.has(name)) levels.set(name, 0);
  }
  return levels;
}

export function methodKind(method) {
  if (/llm|model/i.test(method)) return "llm";
  if (/ma[ck]ro|legacy/i.test(method)) return "macro";
  if (/dict|fuzzy/i.test(method)) return "dictionary";
  return null;
}

export function sum(values) {
  return values.reduce((total, value) => total + value, 0);
}
