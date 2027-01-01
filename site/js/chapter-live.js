import { h, icon, redraw, segmented } from "./dom.js";
import { mediaName, severity, sourceList } from "./findings.js";
import { parseAmount } from "./format.js";
import { loadManifest, runLive } from "./live-client.js";
import { bySeverity, modelGap, newFindings, sum } from "./model.js";

const FLOW = [
  ["sharepoint", "folder"],
  ["automate", "flow"],
  ["check", "check"],
  ["excel", "sheet"],
  ["teams", "chat"],
];
const LIVE_STEPS = ["python", "packages", "files", "check", "report"];
const EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

export function createLive(root) {
  const state = {
    manifest: null,
    period: null,
    breaking: false,
    row: null,
    amount: "",
    invalid: false,
    running: false,
    steps: null,
    outcome: null,
    failure: null,
  };

  function flowState(name) {
    const id = { check: "check", excel: "report" }[name];
    return id ? state.steps?.[id]?.state : null;
  }

  function flow({ t }) {
    return h(
      "ol",
      { class: "flow", "aria-label": t("flow_label") },
      FLOW.map(([name, symbol]) => {
        const here = name === "check" || name === "excel";
        const progress = flowState(name);
        return h(
          "li",
          { class: `${here ? "flow-here" : ""} ${progress ? `flow-${progress}` : ""}` },
          h("span", { class: "flow-icon" }, icon(symbol)),
          h("h3", null, t(`flow_${name}`)),
          h("p", null, t(`flow_${name}_text`)),
          h("small", null, t(here ? "flow_here" : "flow_prepared")),
        );
      }),
    );
  }

  const rows = () => state.manifest?.periods[state.period]?.report_rows ?? [];
  const selected = () => rows().find((item) => item.row === state.row) ?? rows()[0];

  function resetRow(f) {
    const item = selected();
    state.row = item?.row ?? null;
    state.amount = item ? (typeof item.net === "number" ? f.amount(item.net) : String(item.net ?? "")) : "";
    state.invalid = false;
  }

  function breakForm({ t, f, language }) {
    const item = selected();
    const original = typeof item?.net === "number" ? f.euro(item.net) : (item?.net ?? t("no_value"));
    return h(
      "div",
      { class: "break-form" },
      h("p", { class: "note" }, t("c5_break_hint")),
      h("label", { for: "break-row" }, t("c5_row")),
      h(
        "select",
        {
          id: "break-row",
          "data-focus": "break-row",
          disabled: state.running,
          onchange: (event) => {
            state.row = Number(event.currentTarget.value);
            resetRow(f);
            state.render();
          },
        },
        rows().map((entry) =>
          h(
            "option",
            { value: entry.row, selected: entry.row === item?.row },
            `${entry.row}: ${entry.brand}, ${mediaName(entry.media, t)}, ${t("c4_kw")} ${String(entry.kw).replace(/\D/g, "")}`,
          ),
        ),
      ),
      h("label", { for: "break-amount" }, t("c5_amount")),
      h("input", {
        id: "break-amount",
        type: "text",
        inputmode: "text",
        autocomplete: "off",
        "data-focus": "break-amount",
        disabled: state.running,
        "aria-describedby": "break-original",
        "aria-invalid": state.invalid ? "true" : null,
        value: state.amount,
        oninput: (event) => {
          state.amount = event.currentTarget.value;
          state.invalid = false;
        },
      }),
      h(
        "p",
        { class: state.invalid ? "field-error" : "note", id: "break-original" },
        state.invalid ? t("c5_amount_missing") : t("c5_original", { value: original }),
      ),
    );
  }

  function controls(ctx) {
    const { t, f, data } = ctx;
    const ready = state.manifest !== null;
    const periods = ready ? Object.keys(state.manifest.periods) : Object.keys(data.findings);
    return h(
      "form",
      {
        class: "try",
        onsubmit: (event) => {
          event.preventDefault();
          start(ctx);
        },
      },
      h("h3", null, t("c5_try")),
      segmented(
        t("c5_quarter"),
        periods.map((value) => ({ value, label: f.period(value) })),
        state.period,
        (period) => {
          if (state.running) return;
          state.period = period;
          state.outcome = null;
          state.steps = null;
          state.row = null;
          resetRow(f);
          state.render();
        },
      ),
      h(
        "div",
        { class: "break-toggle" },
        h("input", {
          type: "checkbox",
          role: "switch",
          class: "switch",
          id: "break",
          "data-focus": "break",
          checked: state.breaking,
          disabled: !ready || state.running,
          onchange: (event) => {
            state.breaking = event.currentTarget.checked;
            state.render();
          },
        }),
        h("label", { for: "break" }, t("c5_break")),
      ),
      state.breaking && breakForm(ctx),
      h(
        "button",
        { type: "submit", class: "primary", "data-focus": "run", disabled: !ready || state.running },
        t(state.running ? "c5_running" : "c5_run"),
      ),
      h("p", { class: "note" }, t("c5_first_time")),
    );
  }

  function steps({ t, f }) {
    return h(
      "ol",
      { class: "run-steps", "aria-live": "polite" },
      LIVE_STEPS.map((id) => {
        const entry = state.steps[id];
        const done = entry?.state === "done" || entry?.state === "ready";
        return h(
          "li",
          { class: entry ? `run-${entry.state}` : null },
          h("span", { class: "run-mark" }, done ? icon("ok") : null),
          t(`c5_step_${id}`),
          h(
            "span",
            { class: "run-time" },
            entry?.state === "ready" ? t("c5_ready") : entry?.state === "done" ? t("c5_seconds", { n: f.seconds(entry.seconds) }) : "",
          ),
        );
      }),
    );
  }

  function findingItem(finding, fresh, { t, f, language }) {
    const { brand, media, kw } = finding.key;
    return h(
      "li",
      { class: fresh ? "fresh" : null },
      h(
        "p",
        { class: "finding-line" },
        h("strong", null, fresh && h("mark", null, t("c5_new")), t(`type_${finding.type}`)),
        h("span", null, `${brand}, ${mediaName(media, t)}, ${t("c4_kw")} ${kw}`),
        h("span", { class: "finding-amount" }, finding.deviation_pct === null ? "" : f.deviation(finding.deviation_pct)),
        severity(finding, t),
      ),
      fresh && [h("p", null, finding[`text_${language}`]), sourceList(finding, t)],
    );
  }

  function failure({ t }) {
    if (!state.failure) return null;
    return h(
      "div",
      { class: "notice", role: "alert" },
      h("p", null, t(state.failure.key)),
      h("details", null, h("summary", null, t("c5_details")), h("code", null, state.failure.message)),
    );
  }

  function output(ctx) {
    const { t, f, data } = ctx;
    const live = state.outcome;
    const findings = live ? live.result.findings : (data.findings[state.period] ?? []);
    const fresh = new Set(live?.baseline ? newFindings(findings, live.baseline) : []);
    const ordered = [...fresh, ...bySeverity(findings.filter((finding) => !fresh.has(finding)))];
    const rowsRead = live ? live.result.rows_read : data.run.rows_read[state.period];
    const seconds = live ? live.result.seconds : data.run.seconds[state.period];
    const skipped = live ? live.result.skipped.length : data.run.skipped[state.period];
    const total = t(live ? "c5_total" : "c5_total_stored", {
      rows: f.whole(sum(Object.values(rowsRead))),
      cells: live ? f.whole(live.result.cells.length) : "",
      seconds: f.seconds(seconds),
    });
    const unchanged = live?.baseline ?? findings;
    const gap = live ? modelGap(unchanged, data.findings[state.period] ?? []) : 0;
    const count = live?.baseline
      ? t("c5_findings_changed", { n: findings.length, baseline: unchanged.length })
      : t(findings.length === 1 ? "c5_findings_one" : "c5_findings", { n: findings.length });
    return h(
      "div",
      { class: "output" },
      failure(ctx),
      state.steps && steps(ctx),
      !state.running &&
        h(
          "div",
          { class: "output-result" },
          h(
            "div",
            { class: "output-head" },
            h("h3", null, t(live ? "c5_live" : "c5_stored", { period: f.period(state.period) })),
            live && h("a", { class: "download", href: live.url, download: `Werbecontrolling_${state.period}.xlsx` }, icon("sheet"), t("c5_download")),
          ),
          live?.baseline &&
            h("p", { class: `verdict-line ${fresh.size ? "verdict-found" : ""}`, role: "status" }, t(fresh.size ? "c5_new_one" : "c5_new_none")),
          h("p", { class: "output-total" }, h("strong", null, count), " ", h("span", null, total), " ", h("span", null, t(skipped === 1 ? "c5_skipped_one" : "c5_skipped", { n: f.whole(skipped) }))),
          gap > 0 && h("p", { class: "note" }, t("c5_model_gap", { stored: unchanged.length - gap })),
          h("ul", { class: "finding-list", "data-scroll": "findings", tabindex: "0", "data-arrows": true }, ordered.map((finding) => findingItem(finding, fresh.has(finding), ctx))),
          live && h("p", { class: "note" }, t("c5_no_llm")),
        ),
    );
  }

  async function start({ data, language }) {
    if (state.running || !state.manifest) return;
    const amount = state.breaking ? parseAmount(state.amount, language) : null;
    if (state.breaking && amount === null) {
      state.invalid = true;
      state.render();
      root.querySelector("#break-amount").focus();
      return;
    }
    if (state.outcome) URL.revokeObjectURL(state.outcome.url);
    Object.assign(state, { running: true, steps: {}, outcome: null, failure: null });
    state.render();
    try {
      const outcome = await runLive({
        period: state.period,
        change: state.breaking ? { row: state.row, amount } : null,
        rules: data.rules,
        onStep: (entry) => {
          state.steps[entry.id] = entry;
          state.render();
        },
      });
      const url = URL.createObjectURL(new Blob([outcome.report], { type: EXCEL }));
      state.outcome = { ...outcome, url };
    } catch (error) {
      state.steps = null;
      state.failure = { key: error.stage === "run" ? "c5_failed_run" : "c5_failed_load", message: error.message };
    }
    state.running = false;
    state.render();
  }

  async function prepare(ctx) {
    try {
      state.manifest = await loadManifest();
      const periods = Object.keys(state.manifest.periods);
      if (!periods.includes(state.period)) state.period = periods.at(-1);
      resetRow(ctx.f);
    } catch (error) {
      state.failure = { key: "c5_not_built", message: error.message };
    }
    state.render();
  }

  return function render(ctx) {
    const first = state.period === null;
    const switched = state.language !== undefined && state.language !== ctx.language;
    state.language = ctx.language;
    if (first) state.period = Object.keys(ctx.data.findings).at(-1);
    if (switched && !state.running) resetRow(ctx.f);
    state.render = () => render(ctx);
    redraw(root, [flow(ctx), h("div", { class: "live" }, controls(ctx), output(ctx))]);
    if (first) prepare(ctx);
  };
}
