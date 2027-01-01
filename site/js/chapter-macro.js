import { h, redraw, s, segmented } from "./dom.js";
import { KINDS, callLevels, countBy, quoteMatches } from "./model.js";

const KEYWORDS = new Set(
  "Attribute As And Application Call Dim Double Each Else ElseIf End Error Exit For Function GoTo If In Integer Long Next Not On Option Or Public Range Resume Set String Sub Then To Worksheet Boolean Private Const Do Loop While Wend With Select Case Is Nothing True False ByVal ByRef Let New ReDim Step Until".split(" "),
);
const TOKENS = /("[^"]*")|('.*$)|(\b[A-Za-z_]\w*\b)/g;
const shortName = (name) => name.split(".").at(-1);

function highlight(line) {
  const parts = [];
  let last = 0;
  for (const match of line.matchAll(TOKENS)) {
    parts.push(line.slice(last, match.index));
    const [text, string, comment, word] = match;
    if (string) parts.push(h("span", { class: "vb-string" }, text));
    else if (comment) parts.push(h("span", { class: "vb-comment" }, text));
    else if (KEYWORDS.has(word)) parts.push(h("span", { class: "vb-keyword" }, text));
    else parts.push(text);
    last = match.index + text.length;
  }
  parts.push(line.slice(last));
  return parts;
}

export function createMacro(root) {
  const state = { rule: null, module: null, kind: "all" };

  function code({ t, data }) {
    const { modules } = data.legacy;
    const module = modules.find((item) => item.name === state.module);
    const rule = data.rules.find((item) => item.id === state.rule);
    const marked = (number) =>
      rule?.module === module.name && number >= rule.line_from && number <= rule.line_to;
    return h(
      "div",
      { class: "code-panel" },
      h(
        "div",
        { class: "code-tabs", role: "group", "aria-label": t("c2_modules") },
        modules.map((item) =>
          h(
            "button",
            {
              type: "button",
              "data-focus": `module-${item.name}`,
              "aria-pressed": String(item === module),
              onclick: () => {
                state.module = item.name;
                state.render();
              },
            },
            item.name,
            item.dead && h("small", null, t("c2_dead_module")),
          ),
        ),
      ),
      h(
        "ol",
        {
          class: `code ${module.dead ? "code-dead" : ""}`,
          "data-scroll": `code-${module.name}`,
          tabindex: "0",
          "data-arrows": true,
          role: "region",
          "aria-label": module.name,
        },
        module.lines.map((line, index) =>
          h(
            "li",
            { class: marked(index + 1) ? "marked" : null },
            h("span", { class: "line-number" }, index + 1),
            h("code", null, highlight(line)),
          ),
        ),
      ),
    );
  }

  function graph({ t, data }) {
    const { calls } = data.legacy;
    if (calls.length === 0) return null;
    const levels = callLevels(calls);
    const columns = [];
    for (const [name, level] of levels) (columns[level] ??= []).push(name);
    const width = 132;
    const gap = 46;
    const rowHeight = 25;
    const rows = Math.max(...columns.map((column) => column.length));
    const height = rows * rowHeight + 4;
    const place = new Map();
    columns.forEach((column, level) =>
      column.forEach((name, index) => {
        const offset = ((rows - column.length) * rowHeight) / 2;
        place.set(name, { x: level * (width + gap) + 1, y: offset + index * rowHeight + 2 });
      }),
    );
    const total = columns.length * (width + gap) - gap + 2;
    const middle = (rowHeight - 5) / 2;
    return h(
      "figure",
      { class: "calls" },
      h("figcaption", null, t("c2_calls")),
      h(
        "div",
        { class: "calls-scroll" },
        s(
          "svg",
          { viewBox: `0 0 ${total} ${height}`, width: total, height, role: "img", "aria-label": calls.map((call) => `${shortName(call.from)} > ${shortName(call.to)}`).join(", ") },
          calls.map((call) => {
            const from = place.get(call.from);
            const to = place.get(call.to);
            const x1 = from.x + width;
            const y1 = from.y + middle;
            const y2 = to.y + middle;
            return s("path", {
              class: "call-edge",
              d: `M${x1} ${y1}C${x1 + gap / 2} ${y1} ${to.x - gap / 2} ${y2} ${to.x} ${y2}`,
            });
          }),
          [...place].map(([name, { x, y }]) =>
            s(
              "g",
              { class: "call-node" },
              s("rect", { x, y, width, height: rowHeight - 5, rx: 3 }),
              s("text", { x: x + 8, y: y + middle + 4 }, shortName(name)),
            ),
          ),
        ),
      ),
    );
  }

  function card(rule, { t, data, language }) {
    const open = rule.id === state.rule;
    const lines = t(rule.line_from === rule.line_to ? "c2_line" : "c2_lines", { from: rule.line_from, to: rule.line_to });
    return h(
      "li",
      { class: `rule kind-${rule.kind} ${open ? "rule-open" : ""}` },
      h(
        "button",
        {
          type: "button",
          "data-focus": `rule-${rule.id}`,
          "aria-expanded": String(open),
          onclick: () => choose(rule),
        },
        h("span", { class: "rule-title" }, rule[`title_${language}`]),
        h("span", { class: "rule-kind" }, t(`kind_${rule.kind}`)),
        h("span", { class: "rule-place" }, `${rule.id}, ${rule.module}, ${lines}`),
      ),
      open &&
        h(
          "div",
          { class: "rule-body" },
          h("p", null, rule[`what_${language}`]),
          h(
            "dl",
            { class: "rule-review" },
            h("div", null, h("dt", null, t("c2_model")), h("dd", null, rule.model_kind ? `${rule[`model_title_${language}`]} (${t(`kind_${rule.model_kind}`)})` : t("c2_model_none"))),
            h("div", null, h("dt", null, t("c2_person")), h("dd", null, `${t(`kind_${rule.kind}`)}, ${t(`decision_${rule.decision}`)}`)),
          ),
          rule.note && h("p", { class: "note" }, language === "de" ? rule.note : rule[`note_${language}`]),
          h(
            "p",
            { class: "rule-foot" },
            h("span", null, t(quoteMatches(rule, data.legacy.modules) ? "c2_verified" : "c2_unverified")),
          ),
        ),
    );
  }

  function rules(ctx) {
    const { t, data } = ctx;
    const counts = countBy(data.rules, (rule) => rule.kind);
    const proposed = data.rules.filter((rule) => rule.model_kind);
    const options = [
      { value: "all", label: t("c2_all"), note: data.rules.length },
      ...KINDS.filter((kind) => counts.has(kind)).map((kind) => ({ value: kind, label: t(`kind_${kind}`), note: counts.get(kind) })),
    ];
    return h(
      "div",
      { class: "rules" },
      segmented(t("c2_rules"), options, state.kind, (kind) => {
        state.kind = kind;
        state.render();
      }),
      h("p", { class: "note" }, t("c2_share", { found: proposed.length, all: data.rules.length, right: proposed.filter((rule) => rule.model_kind === rule.kind).length, added: data.rules.length - proposed.length })),
      h(
        "ul",
        { class: "rule-list", "data-scroll": "rules" },
        data.rules.filter((rule) => state.kind === "all" || rule.kind === state.kind).map((rule) => card(rule, ctx)),
      ),
    );
  }

  function reveal() {
    const list = root.querySelector(".code");
    const line = list.querySelector(".marked");
    if (!line) return;
    const top = line.offsetTop - list.clientHeight / 3;
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    list.scrollTo({ top, behavior: calm ? "auto" : "smooth" });
  }

  function choose(rule) {
    state.rule = rule.id;
    state.module = rule.module;
    state.render();
    reveal();
  }

  return function render(ctx) {
    const first = state.rule === null;
    if (first) {
      const start = ctx.data.rules.find((rule) => rule.kind === "mistake") ?? ctx.data.rules[0];
      state.rule = start.id;
      state.module = start.module;
    }
    state.render = () => render(ctx);
    redraw(root, [h("div", { class: "code-column" }, code(ctx), graph(ctx)), rules(ctx)]);
    if (first) reveal();
  };
}
