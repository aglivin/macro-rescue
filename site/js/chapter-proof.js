import { h, redraw, statusMark } from "./dom.js";
import { measured, mediaName } from "./findings.js";
import { attribution, changedMeasures, correctedCells, differences, isShared, keyId, switched } from "./model.js";

const squareSize = (count) => `${Math.max(8, Math.min(20, Math.sqrt(85000 / count) - 2)).toFixed(1)}px`;

const firstSentence = (text) => text.split(/(?<=\.)\s/)[0];

export function createProof(root) {
  const state = { on: new Set() };

  function squares(period, { t, data }, corrected) {
    const { legacy } = data.cells[period.period];
    const different = differences(period);
    const active = (index) => corrected.has(keyId(legacy[index].key));
    return h(
      "div",
      { class: "squares", vars: { "--square": squareSize(period.cells) }, role: "img", "aria-label": `${t("c3_compared", { n: period.cells })}, ${t("c3_different")}: ${different}` },
      Array.from({ length: period.cells }, (_, index) =>
        h("i", { class: index >= period.cells - different ? "square-diff" : active(index) ? "square-fixed" : null }),
      ),
    );
  }

  function quarter(period, ctx, corrected) {
    const { t, f } = ctx;
    const different = differences(period);
    const key = different === 0 ? "c3_diff_zero" : different === 1 ? "c3_diff_one" : "c3_diff_many";
    return h(
      "div",
      { class: `quarter ${different ? "quarter-diff" : ""}` },
      h("h4", null, f.period(period.period)),
      h("p", { class: "verdict" }, h("strong", null, t(key, { n: f.whole(different) })), h("span", null, t("c3_compared", { n: f.whole(period.cells) }))),
      squares(period, ctx, corrected),
    );
  }

  function same(ctx, corrected) {
    const { t, data } = ctx;
    const any = data.comparison.periods.some((period) => differences(period) > 0);
    return h(
      "div",
      { class: "same" },
      h("h3", null, t("c3_same")),
      data.comparison.periods.map((period) => quarter(period, ctx, corrected)),
      h(
        "p",
        { class: "legend" },
        h("span", null, t("c3_square")),
        h("span", { class: "key" }, h("i", null), t("c3_equal")),
        any && h("span", { class: "key" }, h("i", { class: "square-diff" }), t("c3_different")),
        h("span", { class: "key" }, h("i", { class: "square-fixed" }), t("c3_corrected")),
      ),
    );
  }

  function value(measure, raw, media, ctx) {
    if (measure !== "status") return measured(measure, raw, media, ctx);
    return h("span", { class: "with-mark" }, statusMark(raw), ctx.t(`status_${raw}`));
  }

  function example(fix, on, ctx) {
    const { t } = ctx;
    const { key, before, after } = fix.example;
    const place = [key.brand, mediaName(key.media, t), `${t("c4_kw")} ${key.kw}`].join(", ");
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
              h(on ? "s" : "span", { class: "before" }, value(change.measure, change.before, key.media, ctx)),
              on && h("mark", null, value(change.measure, change.after, key.media, ctx)),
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
          state.on = switched(state.on, fix.rule, event.currentTarget.checked, data.comparison.fixes);
          state.render();
        },
      }),
      h(
        "div",
        { class: "fix-text" },
        h("label", { for: id }, fix[`title_${language}`]),
      ),
      h(
        "p",
        { class: "fix-count" },
        h("strong", null, t("c3_cells", { n: f.whole(fix.cells_changed) })),
        h("span", null, t("c3_status_changed", { n: f.whole(fix.status_changed) })),
      ),
      h("p", { class: "fix-what" }, fix.kind === "method" ? t("c3_method_text") : firstSentence(rule[`what_${language}`])),
      example(fix, on, ctx),
    );
  }

  function sharedRow(fix, { t, f, language }) {
    return h(
      "li",
      { class: "fix fix-shared" },
      h("p", { class: "fix-text" }, fix[`title_${language}`]),
      h("p", { class: "fix-count" }, h("strong", null, t("c3_cells", { n: f.whole(fix.cells_changed) }))),
    );
  }

  function group(kind, members, ctx) {
    const count = members.length;
    if (count === 0) return null;
    const { t } = ctx;
    const title = kind !== "shared" && t(`c3_group_${kind}${count === 1 ? "_one" : ""}`, { n: t(`number_${count}`) });
    return h(
      "section",
      { class: "fix-group" },
      title && h("h4", null, title),
      h("ul", null, members.map((fix) => (kind === "shared" ? sharedRow(fix, ctx) : fixRow(fix, ctx)))),
    );
  }

  function fixes(ctx, changed, corrected) {
    const { t, f, data } = ctx;
    const { fixes: list, total_changed: total } = data.comparison;
    const single = list.filter((fix) => !isShared(fix));
    const all = state.on.size === single.length;
    const isOn = (fix) => (fix.rules ?? [fix.rule]).every((rule) => state.on.has(rule));
    return h(
      "div",
      { class: "fixes" },
      h(
        "div",
        { class: "fixes-head" },
        h("h3", null, t("c3_changes")),
        h(
          "button",
          {
            type: "button",
            class: "quiet",
            "data-focus": "all",
            onclick: () => {
              state.on = new Set(all ? [] : single.map((fix) => fix.rule));
              state.render();
            },
          },
          t(all ? "c3_all_off" : "c3_all_on"),
        ),
      ),
      h(
        "div",
        { class: "attribution", "aria-hidden": "true" },
        list.map((fix) => h("i", { class: isOn(fix) ? "on" : null, vars: { "--share": fix.cells_changed } })),
      ),
      h(
        "p",
        { class: "attribution-text", "aria-live": "polite" },
        h("strong", null, t("c3_progress", { n: f.whole(corrected.size), total: f.whole(total) })),
        changed.size === total && h("span", null, t("c3_sum_ok")),
      ),
      h(
        "div",
        { class: "fix-list", "data-scroll": "fixes" },
        ["mistake", "method", "shared"].map((kind) => group(kind, list.filter((fix) => fix.kind === kind), ctx)),
      ),
    );
  }

  return function render(ctx) {
    state.render = () => render(ctx);
    const changed = attribution(ctx.data.comparison.fixes);
    const corrected = correctedCells(changed, state.on);
    redraw(root, [same(ctx, corrected), fixes(ctx, changed, corrected)]);
  };
}
