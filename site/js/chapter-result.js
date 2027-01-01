import { h, icon, redraw, segmented, statusMark } from "./dom.js";
import { measured, mediaName, severity, sortMedia, sourceList } from "./findings.js";
import { SEVERITIES, STATUSES, bySeverity, countBy, distinct, groupFindings, keyId, methodKind, weeksOf } from "./model.js";

const STEP = { ArrowLeft: [0, -1], ArrowRight: [0, 1], ArrowUp: [-1, 0], ArrowDown: [1, 0] };

export function createResult(root) {
  const state = { tab: "findings", period: null, media: null, cell: null };

  function pickCell(data) {
    const [first] = bySeverity(data.findings[state.period].filter((finding) => finding.key.media === state.media));
    const cell = first?.key ?? data.cells[state.period].corrected.find((item) => item.key.media === state.media)?.key;
    state.cell = cell ? keyId(cell) : null;
  }

  function pickMedia(data) {
    const counts = countBy(data.findings[state.period], (finding) => finding.key.media);
    const media = sortMedia(distinct(data.cells[state.period].corrected.map((cell) => cell.key.media)));
    if (!media.includes(state.media)) {
      state.media = media.reduce((best, item) => ((counts.get(item) ?? 0) > (counts.get(best) ?? 0) ? item : best));
    }
    pickCell(data);
  }

  function filters({ t, f, data }) {
    const counts = countBy(data.findings[state.period], (finding) => finding.key.media);
    const media = sortMedia(distinct(data.cells[state.period].corrected.map((cell) => cell.key.media)));
    return h(
      "div",
      { class: "filters" },
      segmented(
        t("c4_quarter"),
        Object.keys(data.cells).map((value) => ({ value, label: f.period(value) })),
        state.period,
        (period) => {
          state.period = period;
          pickMedia(data);
          state.render();
        },
      ),
      segmented(
        t("c4_media"),
        media.map((value) => ({ value, label: mediaName(value, t), note: counts.get(value) ?? 0 })),
        state.media,
        (value) => {
          state.media = value;
          pickCell(data);
          state.render();
        },
      ),
    );
  }

  function move(event) {
    const step = STEP[event.key];
    if (!step) return;
    event.preventDefault();
    const [row, column] = event.currentTarget.dataset.at.split("-").map(Number);
    root.querySelector(`[data-at="${row + step[0]}-${column + step[1]}"]`)?.focus();
  }

  function matrix({ t, f, data }) {
    const all = data.cells[state.period].corrected;
    const weeks = weeksOf(all);
    const brands = distinct(all.map((cell) => cell.key.brand));
    const cells = new Map(all.map((cell) => [keyId(cell.key), cell]));
    const groups = groupFindings(data.findings[state.period]);
    return h(
      "div",
      { class: "matrix-scroll", "data-scroll": "matrix" },
      h(
        "table",
        { class: "matrix" },
        h("caption", { class: "visually-hidden" }, t("c4_matrix", { media: mediaName(state.media, t), period: f.period(state.period) })),
        h(
          "thead",
          null,
          h("tr", null, h("th", { scope: "col" }, t("c4_brand")), weeks.map((week) => h("th", { scope: "col" }, h("span", { class: "week-word" }, t("c4_kw")), " ", week))),
        ),
        h(
          "tbody",
          null,
          brands.map((brand, row) =>
            h(
              "tr",
              null,
              h("th", { scope: "row" }, brand),
              weeks.map((kw, column) => {
                const id = keyId({ period: state.period, brand, media: state.media, kw });
                const status = cells.get(id)?.status ?? "leer";
                const count = groups.get(id)?.length ?? 0;
                const active = id === state.cell;
                return h(
                  "td",
                  null,
                  h(
                    "button",
                    {
                      type: "button",
                      class: `cell cell-${status} ${count ? "cell-finding" : ""}`,
                      "data-at": `${row}-${column}`,
                      "data-arrows": true,
                      "data-focus": id,
                      tabindex: active || (!state.cell && row + column === 0) ? "0" : "-1",
                      "aria-pressed": String(active),
                      "aria-label": `${brand}, ${t("c4_kw")} ${kw}: ${t(`status_${status}`)}`,
                      onkeydown: move,
                      onclick: () => {
                        state.cell = id;
                        state.render();
                      },
                    },
                    icon(status),
                  ),
                );
              }),
            ),
          ),
        ),
      ),
    );
  }

  function legend({ t, data }) {
    const findings = data.findings[state.period];
    const counts = countBy(findings, (finding) => finding.severity);
    return h(
      "div",
      { class: "legend" },
      STATUSES.map((status) => h("span", { class: "with-mark" }, statusMark(status), t(`status_${status}`))),
      h(
        "span",
        { class: "legend-summary" },
        t("c4_summary", { n: findings.length }),
        ": ",
        SEVERITIES.map((level) => t(`severity_count_${level}`, { n: counts.get(level) ?? 0 })).join(", "),
      ),
    );
  }

  function amounts(finding, { t, f }) {
    const show = (value) => (value === null ? t("no_value") : f.euro(value));
    return h(
      "dl",
      { class: "amounts" },
      h("div", null, h("dt", null, t("c4_expected")), h("dd", null, show(finding.expected))),
      h("div", null, h("dt", null, t("c4_actual")), h("dd", null, show(finding.actual))),
      finding.deviation_pct !== null &&
        h("div", null, h("dt", null, t("c4_deviation")), h("dd", null, f.deviation(finding.deviation_pct))),
    );
  }

  function cellAmounts(cell, { t, f }) {
    const measures = ["plan", "order", "agency", "tracking"].filter((name) => cell?.[name] != null);
    return h(
      "dl",
      { class: "amounts" },
      measures.map((name) => h("div", null, h("dt", null, t(`measure_${name}`)), h("dd", null, measured(name, cell[name], cell.key.media, { t, f })))),
    );
  }

  function details(ctx) {
    const { t, data, language } = ctx;
    if (!state.cell) return h("aside", { class: "details" });
    const [, brand, media, kw] = state.cell.split("|");
    const cell = data.cells[state.period].corrected.find((item) => keyId(item.key) === state.cell);
    const findings = bySeverity(groupFindings(data.findings[state.period]).get(state.cell) ?? []);
    const status = cell?.status ?? "leer";
    return h(
      "aside",
      { class: "details", "aria-live": "polite", "data-scroll": "details" },
      h("h3", null, `${brand}, ${mediaName(media, t)}, ${t("c4_kw")} ${kw}`),
      h("p", { class: "with-mark" }, statusMark(status), t(`status_${status}`)),
      findings.length === 0 && [h("p", null, t("c4_no_findings")), cellAmounts(cell, ctx)],
      findings.map((finding) =>
        h(
          "article",
          { class: "finding" },
          h("h4", null, t(`type_${finding.type}`), severity(finding, t)),
          h("p", null, finding[`text_${language}`]),
          amounts(finding, ctx),
          h("p", { class: "sources-title" }, t("c4_sources")),
          sourceList(finding, t),
        ),
      ),
    );
  }

  function answer(brand, truth, t, open = false) {
    if (open) return h("span", { class: "answer with-mark" }, statusMark("pruefen"), h("span", null, t("c4_open"), h("small", null, t("c4_open_note"))));
    const right = (brand || null) === (truth || null);
    return h(
      "span",
      { class: `answer with-mark ${right ? "answer-right" : "answer-wrong"}` },
      statusMark(right ? "ok" : "fehlt"),
      h("span", null, brand || t("c4_none"), h("small", null, t(right ? "c4_correct" : "c4_wrong"))),
    );
  }

  function sourceText(source, t) {
    if (typeof source === "string") return source;
    return [source.file, source.sheet, t("c4_row", { row: source.row })].filter(Boolean).join(", ");
  }

  function why(item, t, language) {
    const evidence = ["llm", "review"].includes(item.method);
    const translated = language === "ru" && item.reason_ru;
    return [
      t(`reason_${item.method}`),
      evidence && h("small", { lang: translated ? "ru" : "de" }, translated || item.reason),
    ];
  }

  function settled(evaluation) {
    const open = (method) => evaluation.find((row) => row.method === method).to_review;
    const all = open("dictionary_fuzzy");
    return { n: all - open("with_llm"), all };
  }

  function brands({ t, f, data, language }) {
    const { examples, evaluation } = data.brands;
    return h(
      "div",
      { class: "brands" },
      h(
        "div",
        { class: "table-scroll", "data-scroll": "examples" },
        h(
          "table",
          { class: "plain" },
          h("caption", null, t("c4_examples")),
          h("thead", null, h("tr", null, ["c4_text", "c4_macro", "c4_new", "c4_why"].map((key) => h("th", { scope: "col" }, t(key))))),
          h(
            "tbody",
            null,
            examples.map((item) =>
              h(
                "tr",
                null,
                h("th", { scope: "row" }, item.text, h("small", null, sourceText(item.source, t))),
                h("td", { "data-label": t("c4_macro") }, answer(item.macro, item.truth, t)),
                h("td", { "data-label": t("c4_new") }, answer(item.with_llm, item.truth, t, item.method === "review")),
                h("td", { "data-label": t("c4_why"), class: "reason" }, why(item, t, language)),
              ),
            ),
          ),
        ),
      ),
      h(
        "div",
        { class: "table-scroll evaluation", "data-scroll": "evaluation" },
        h(
          "table",
          { class: "plain" },
          h("caption", null, t("c4_evaluation", { period: f.period(data.brands.period) })),
          h(
            "thead",
            null,
            h("tr", null, h("td", null), evaluation.map((row) => h("th", { scope: "col" }, methodKind(row.method) ? t(`method_${methodKind(row.method)}`) : row.method))),
          ),
          h(
            "tbody",
            null,
            ["precision", "recall", "false_hits", "missed", "to_review"].map((measure) =>
              h(
                "tr",
                null,
                h("th", { scope: "row" }, t(`c4_${measure}`)),
                evaluation.map((row) => {
                  const share = measure === "precision" || measure === "recall";
                  return h(
                    "td",
                    { class: "number" },
                    share ? f.percent(row[measure]) : f.whole(row[measure]),
                    share && h("span", { class: "meter", "aria-hidden": "true" }, h("i", { vars: { "--value": row[measure] } })),
                  );
                }),
              ),
            ),
          ),
        ),
        h("p", { class: "note" }, t("c4_eval_gain", settled(evaluation))),
        h("p", { class: "note" }, t("c4_eval_note")),
      ),
    );
  }

  function showSelected() {
    const box = root.querySelector(".matrix-scroll");
    const cell = box?.querySelector('[aria-pressed="true"]');
    if (!cell) return;
    const frame = box.getBoundingClientRect();
    const place = cell.getBoundingClientRect();
    if (place.right > frame.right) box.scrollLeft += place.right - frame.right + 8;
  }

  return function render(ctx) {
    const { t, data } = ctx;
    if (!state.period) {
      state.period = Object.keys(data.cells).at(-1);
      pickMedia(data);
    }
    state.render = () => render(ctx);
    const tabs = segmented(
      t("c4_title"),
      ["findings", "brands"].map((value) => ({ value, label: t(`c4_tab_${value}`) })),
      state.tab,
      (tab) => {
        state.tab = tab;
        state.render();
      },
    );
    tabs.classList.add("view-tabs");
    redraw(
      root,
      state.tab === "brands"
        ? [tabs, brands(ctx)]
        : [tabs, h("div", { class: "result" }, h("div", { class: "result-main" }, filters(ctx), matrix(ctx), legend(ctx)), details(ctx))],
    );
    showSelected();
  };
}
