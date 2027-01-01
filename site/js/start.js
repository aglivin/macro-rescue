import { h, icon, redraw, statusMark } from "./dom.js";
import { mediaName, reportLink } from "./findings.js";
import { loadManifest, runLive } from "./live-client.js";
import { demoChange, demoRow, storedExample } from "./model.js";

const STEPS = [
  ["files", "folder", ["off"]],
  ["check", "check", ["live", "off"]],
  ["team", "sheet", ["live", "off"]],
];
const PHASES = [
  ["load", "packages"],
  ["compare", "check"],
  ["report", "report"],
];
const ROLES = [
  ["automate", "flow"],
  ["check", "check"],
  ["copilot", "chat"],
  ["team", "person"],
];

const PREPARED_ROLES = ["automate", "copilot"];

export function createStart(root, status) {
  const state = { running: false, done: new Set(), outcome: null, failure: null };

  function steps({ t, data }) {
    const files = Object.keys(Object.values(data.run.rows_read).at(-1)).length;
    return h(
      "div",
      null,
      h("h2", { class: "visually-hidden" }, t("s_steps")),
      h(
        "ol",
        { class: "flow flow-three" },
        STEPS.map(([name, symbol, parts]) =>
          h(
            "li",
            { class: parts.includes("live") ? "flow-here" : null },
            h("span", { class: "flow-icon" }, icon(symbol)),
            h("h3", null, t(`s_${name}`, { n: files })),
            h("p", null, t(`s_${name}_text`)),
            h("ul", { class: "parts" }, parts.map((part) => h("li", { class: `part-${part}` }, t(`s_${name}_${part}`)))),
          ),
        ),
      ),
      h("p", { class: "note prepared" }, t("s_prepared")),
    );
  }

  function amounts(cell, before, { t, f }) {
    const matches = cell.order === cell.agency;
    const asked = before !== null;
    const entry = (name, changed) =>
      h(
        "div",
        { class: name === "agency" && !matches ? "amount-marked" : null },
        h("dt", null, t(`s_${name}`)),
        h("dd", null, h("span", null, f.money(cell[name])), changed && h("small", null, t("s_was", { value: f.money(before) }))),
      );
    const sign = (equal) => h("div", { class: "sign", "aria-hidden": "true" }, state.running && asked && !equal ? "?" : equal ? "=" : "≠");
    return [
      h("dl", { class: "triple" }, entry("plan"), sign(cell.plan === cell.order), entry("order"), sign(matches), entry("agency", asked)),
      !asked && h("p", { class: "with-mark match" }, statusMark(matches ? "ok" : "pruefen"), t(matches ? "s_match" : "s_mismatch")),
    ];
  }

  function place({ brand, media, kw, period }, { t, f }) {
    return h("p", { class: "note" }, t("s_place", { brand, kw, media: mediaName(media, t), period: f.period(period) }));
  }

  function answers(entries, t) {
    return h("dl", { class: "answers" }, entries.map(([title, text]) => h("div", null, h("dt", null, t(title)), h("dd", null, text))));
  }

  function example(ctx) {
    const { t, data, language } = ctx;
    const stored = storedExample(data.findings, data.cells);
    return (
      stored &&
      h(
        "section",
        { class: "sample", "aria-labelledby": "h-example" },
        h("h2", { id: "h-example" }, t("s_example")),
        place(stored.cell.key, ctx),
        amounts(stored.cell, null, ctx),
        answers([["s_says", stored.finding[`text_${language}`]], ["s_next", t("s_next_text")]], t),
      )
    );
  }

  function progress({ t }) {
    const current = PHASES.findIndex(([, last]) => !state.done.has(last));
    return h(
      "ol",
      { class: "run-steps" },
      PHASES.map(([name], index) => {
        const done = current < 0 || index < current;
        return h(
          "li",
          { class: done ? "run-done" : index === current ? "run-running" : null },
          h("span", { class: "run-mark" }, done && icon("ok")),
          t(`s_phase_${name}`),
        );
      }),
    );
  }

  function answer(values, { t, language }) {
    const [finding] = state.outcome.fresh;
    return [
      h("p", { class: `verdict-line ${finding ? "verdict-found" : ""}` }, t(finding ? "s_found" : "c5_new_none")),
      answers(
        [
          ["s_changed", t("s_changed_text", values)],
          ["s_says", finding?.[`text_${language}`] ?? t("c5_new_none")],
          ["s_next", t("s_next_text")],
        ],
        t,
      ),
    ];
  }

  function trial(ctx) {
    const { t, f, data } = ctx;
    const change = demoChange(data.findings, data.cells);
    if (!change) return null;
    const { cell, before, after } = change;
    const values = { before: f.money(before), after: f.money(after) };
    const { running, outcome } = state;
    const changed = running || outcome;
    return h(
      "section",
      { class: "trial", "aria-labelledby": "h-trial" },
      h("h2", { id: "h-trial" }, t("s_try")),
      place(cell.key, ctx),
      amounts(changed ? { ...cell, agency: after } : cell, changed ? before : null, ctx),
      !changed && h("p", null, t("s_try_text", values)),
      state.failure &&
        h(
          "div",
          { class: "notice" },
          h("p", null, t("s_failed")),
          h("details", null, h("summary", null, t("c5_details")), h("code", null, state.failure)),
        ),
      running && progress(ctx),
      outcome && answer(values, ctx),
      h(
        "div",
        { class: "trial-actions" },
        h(
          "button",
          { type: "button", class: outcome ? "quiet" : "primary", "data-focus": "start-run", "aria-disabled": running && "true", onclick: () => start(change, data) },
          t(running ? "s_running" : outcome ? "s_again" : "s_run"),
        ),
        outcome && reportLink(outcome.url, cell.key.period, t),
        !outcome && h("span", { class: "note" }, t("s_first")),
      ),
      outcome && h("p", { class: "note" }, t("c5_no_llm")),
    );
  }

  function comparison({ t, f, data }) {
    const { cells, macro_wrong: old, corrected_wrong: left, on_review_list: listed } = data.quality;
    const of = (n) => t("s_of", { n: f.whole(n), all: f.whole(cells) });
    const rows = [
      ["s_wrong", of(old), of(left)],
      ["s_reason", t("s_reason_old"), t("s_reason_new")],
      ["s_rules", t("s_rules_old"), t("s_rules_new")],
    ];
    return h(
      "section",
      { "aria-labelledby": "h-compare" },
      h("h2", { id: "h-compare" }, t("s_compare")),
      h(
        "table",
        { class: "plain" },
        h("thead", null, h("tr", null, h("td", null), ["s_old", "s_new"].map((key) => h("th", { scope: "col" }, t(key))))),
        h(
          "tbody",
          null,
          rows.map(([title, before, now]) =>
            h("tr", null, h("th", { scope: "row" }, t(title)), h("td", { "data-label": t("s_old") }, before), h("td", { "data-label": t("s_new") }, now)),
          ),
        ),
      ),
      h("p", { class: "note" }, t("s_compare_note", { left: f.whole(left), listed: f.whole(listed) })),
    );
  }

  function roles({ t }) {
    return h(
      "section",
      { "aria-labelledby": "h-roles" },
      h("h2", { id: "h-roles" }, t("s_roles")),
      h(
        "ul",
        { class: "roles" },
        ROLES.map(([name, symbol]) =>
          h(
            "li",
            null,
            icon(symbol),
            h("h3", null, t(name === "automate" ? "flow_automate" : `s_role_${name}`)),
            h("p", null, t(`s_role_${name}_text`)),
            PREPARED_ROLES.includes(name) && h("ul", { class: "parts" }, h("li", { class: "part-off" }, t("s_mark_prepared"))),
          ),
        ),
      ),
    );
  }

  function announce({ t, language }) {
    const finding = state.outcome?.fresh[0];
    const text = state.failure ? t("s_failed") : state.running ? t("s_running") : finding ? `${t("s_found")}. ${finding[`text_${language}`]}` : state.outcome ? t("c5_new_none") : "";
    if (status.textContent !== text) status.textContent = text;
  }

  async function start(change, { rules }) {
    if (state.running) return;
    const previous = state.outcome;
    Object.assign(state, { running: true, done: new Set(), outcome: null, failure: null });
    state.render();
    try {
      const { period } = change.cell.key;
      const manifest = await loadManifest();
      const row = demoRow(manifest.periods[period].report_rows, change);
      if (row === null) throw new Error(`${period}: row`);
      state.outcome = await runLive({
        previous,
        period,
        change: { row, amount: change.after },
        rules,
        onStep: (entry) => {
          if (entry.state !== "running") state.done.add(entry.id);
          state.render();
        },
      });
    } catch (error) {
      state.failure = error.message;
    }
    state.running = false;
    state.render();
  }

  return function render(ctx) {
    state.render = () => render(ctx);
    redraw(root, [
      steps(ctx),
      h("div", { class: "pair" }, example(ctx), trial(ctx)),
      h("div", { class: "pair pair-more" }, comparison(ctx), roles(ctx)),
      h("p", null, h("a", { href: "#problem" }, ctx.t("s_detail"))),
    ]);
    announce(ctx);
  };
}
