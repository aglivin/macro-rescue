import { h, redraw, statusMark } from "./dom.js";
import { mediaName } from "./findings.js";
import { attributionMatches, changedCells, changedMeasures, differences, keyId, sum } from "./model.js";

const squareSize = (count) => `${Math.max(8, Math.min(20, Math.sqrt(85000 / count) - 2)).toFixed(1)}px`;

export function createProof(root) {
  const state = { on: new Set() };

  function squares(period, { t, data }, highlighted) {
    const pair = data.cells[period.period];
    const located = highlighted && pair?.legacy.length === period.cells;
    const changed = located ? changedCells(pair) : new Map();
    const different = differences(period);
    const active = (index) => located && state.on.has(changed.get(keyId(pair.legacy[index].key)));
    return h(
      "div",
      { class: "squares", vars: { "--square": squareSize(period.cells) }, role: "img", "aria-label": `${t("c3_compared", { n: period.cells })}, ${t("c3_different")}: ${different}` },
      Array.from({ length: period.cells }, (_, index) =>
        h("i", { class: index >= period.cells - different ? "square-diff" : active(index) ? "square-fixed" : null }),
      ),
    );
  }

  function quarter(period, ctx, highlighted) {
    const { t, f } = ctx;
    const different = differences(period);
    const key = different === 0 ? "c3_diff_zero" : different === 1 ? "c3_diff_one" : "c3_diff_many";
    return h(
      "div",
      { class: `quarter ${different ? "quarter-diff" : ""}` },
      h("h4", null, f.period(period.period)),
      h("p", { class: "verdict" }, h("strong", null, t(key, { n: f.whole(different) })), h("span", null, t("c3_compared", { n: f.whole(period.cells) }))),
      squares(period, ctx, highlighted),
    );
  }

  function same(ctx) {
    const { t, data } = ctx;
    const highlighted = attributionMatches(data.cells, data.comparison.fixes);
    const any = data.comparison.periods.some((period) => differences(period) > 0);
    return h(
      "div",
      { class: "same" },
      h("h3", null, t("c3_same")),
      data.comparison.periods.map((period) => quarter(period, ctx, highlighted)),
      h(
        "p",
        { class: "legend" },
        h("span", null, t("c3_square")),
        h("span", { class: "key" }, h("i", null), t("c3_equal")),
        any && h("span", { class: "key" }, h("i", { class: "square-diff" }), t("c3_different")),
        highlighted && h("span", { class: "key" }, h("i", { class: "square-fixed" }), t("c3_corrected")),
      ),
    );
  }

  function value(measure, raw, { t, f }) {
    if (raw === null || raw === undefined) return t("no_value");
    if (measure === "status") return h("span", { class: "with-mark" }, statusMark(raw), t(`status_${raw}`));
    if (typeof raw === "number") return f.euro(raw);
    return String(raw);
  }

  function example(fix, on, ctx) {
    const { t, f } = ctx;
    const { key, before, after } = fix.example;
    const place = [key.brand, mediaName(key.media, t), `${t("c4_kw")} ${key.kw}`, f.period(key.period)].join(", ");
    return h(
      "div",
      { class: "example" },
      h("p", { class: "example-place" }, place),
      h(
        "dl",
        null,
        changedMeasures(before, after).map((change) =>
          h(
            "div",
            null,
            h("dt", null, change.measure ? t(`measure_${change.measure}`) : t("c3_before")),
            h(
              "dd",
              null,
              h(on ? "s" : "span", { class: "before" }, value(change.measure, change.before, ctx)),
              on && h("mark", null, value(change.measure, change.after, ctx)),
            ),
          ),
        ),
      ),
    );
  }

  function fixRow(fix, ctx) {
    const { t, f, data, language } = ctx;
    const on = state.on.has(fix.rule);
    const rule = data.rules.find((item) => item.id === fix.rule);
    const id = `fix-${fix.rule}`;
    return h(
      "li",
      { class: `fix ${on ? "fix-on" : ""}` },
      h("input", {
        type: "checkbox",
        role: "switch",
        class: "switch",
        id,
        "data-focus": id,
        checked: on,
        onchange: (event) => {
          if (event.currentTarget.checked) state.on.add(fix.rule);
          else state.on.delete(fix.rule);
          state.render();
        },
      }),
      h(
        "div",
        { class: "fix-text" },
        h("label", { for: id }, t(`fix_${fix.rule}`)),
        h("p", null, rule?.[`what_${language}`]),
      ),
      h(
        "p",
        { class: "fix-count" },
        h("strong", null, t("c3_cells", { n: f.whole(fix.cells_changed) })),
        h("span", null, t("c3_status_changed", { n: f.whole(fix.status_changed) })),
      ),
      example(fix, on, ctx),
    );
  }

  function fixes(ctx) {
    const { t, f, data } = ctx;
    const { fixes: list, total_changed: total } = data.comparison;
    const done = sum(list.filter((fix) => state.on.has(fix.rule)).map((fix) => fix.cells_changed));
    const all = state.on.size === list.length;
    const complete = sum(list.map((fix) => fix.cells_changed)) === total;
    return h(
      "div",
      { class: "fixes" },
      h(
        "div",
        { class: "fixes-head" },
        h("h3", null, t("c3_fixes")),
        h(
          "button",
          {
            type: "button",
            class: "quiet",
            "data-focus": "all",
            onclick: () => {
              state.on = new Set(all ? [] : list.map((fix) => fix.rule));
              state.render();
            },
          },
          t(all ? "c3_all_off" : "c3_all_on"),
        ),
      ),
      h(
        "div",
        { class: "attribution", "aria-hidden": "true" },
        list.map((fix) => h("i", { class: state.on.has(fix.rule) ? "on" : null, vars: { "--share": fix.cells_changed } })),
      ),
      h(
        "p",
        { class: "attribution-text", "aria-live": "polite" },
        h("strong", null, t("c3_progress", { n: f.whole(done), total: f.whole(total) })),
        complete && h("span", null, t("c3_sum_ok")),
      ),
      h("ul", { class: "fix-list" }, list.map((fix) => fixRow(fix, ctx))),
    );
  }

  return function render(ctx) {
    state.render = () => render(ctx);
    redraw(root, [same(ctx), fixes(ctx)]);
  };
}
