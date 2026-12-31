import { h, icon, redraw } from "./dom.js";

const RESULT_SHEET = "Abgleich";
const MIN_COLUMNS = 14;
const MIN_ROWS = 32;
const letter = (index) => String.fromCharCode(65 + index);

export function createProblem(root) {
  const state = { hidden: false, sheet: null, cell: null };

  function facts({ t, f, data }) {
    const { sheets, modules } = data.legacy;
    const hidden = sheets.filter((sheet) => sheet.visibility !== "visible").length;
    const very = sheets.filter((sheet) => sheet.visibility === "veryHidden").length;
    const lines = modules.reduce((total, module) => total + module.lines.length, 0);
    const mistakes = data.rules.filter((rule) => rule.kind === "mistake").length;
    const single = hidden === 1 && very === 1;
    const { quality } = data;
    const counts = { macro_wrong: f.whole(quality.macro_wrong), cells: f.whole(quality.cells) };
    const items = [
      [t("c1_fact_wrong", counts), t("c1_fact_wrong_text"), t("quality_definition")],
      single
        ? [t("c1_fact_hidden_one"), t("c1_fact_hidden_one_text")]
        : [t("c1_fact_hidden", { hidden }), t(very ? "c1_fact_hidden_text" : "c1_fact_hidden_plain", { very })],
      [
        t("c1_fact_code", { lines: f.whole(lines) }),
        t("c1_fact_code_text", { rules: data.rules.length, mistakes }),
      ],
    ];
    return h(
      "ul",
      { class: "facts" },
      items.map(([title, text, definition], index) =>
        h(
          "li",
          null,
          h("h3", null, title),
          h("p", null, text),
          definition && h("p", { class: "definition" }, definition),
          index === 1 &&
            h(
              "button",
              {
                type: "button",
                class: "quiet",
                "data-focus": "hidden",
                "aria-pressed": String(state.hidden),
                onclick: () => toggleHidden(sheets),
              },
              icon("lock"),
              t(state.hidden ? "c1_hide_hidden" : "c1_show_hidden"),
            ),
        ),
      ),
    );
  }

  function open(name) {
    state.sheet = name;
    state.cell = null;
    state.render();
  }

  function toggleHidden(sheets) {
    state.hidden = !state.hidden;
    open(state.hidden ? sheets.find((sheet) => sheet.visibility !== "visible").name : RESULT_SHEET);
  }

  function cellNode(cell, name, next, button) {
    const text = cell?.text ?? "";
    return h(
      "td",
      {
        class: [
          cell?.number && "xl-number",
          cell?.bold && "xl-bold",
          cell?.fill && "xl-filled",
          text && next?.text && "xl-clip",
          state.cell?.name === name && "xl-active",
        ]
          .filter(Boolean)
          .join(" "),
        vars: { "--fill": cell?.fill ?? "transparent", "--colour": cell?.colour ?? "inherit", "--size": cell?.size ? `${cell.size}px` : "inherit" },
        onclick: () => {
          state.cell = { name, text };
          state.render();
        },
      },
      h("span", null, text),
      button && h("span", { class: "xl-button" }, button.caption),
    );
  }

  function grid(sheet, { t, f, data }) {
    const columns = Math.max(MIN_COLUMNS, sheet.widths.length);
    const rows = Math.max(MIN_ROWS, sheet.rows.length);
    const buttons = data.legacy.buttons.filter((button) => button.sheet === sheet.name);
    const left = sheet.row_count - sheet.rows.length;
    const table = h(
      "table",
      { class: `xl-grid ${sheet.grid ? "" : "xl-plain"}` },
      h(
        "colgroup",
        null,
        h("col", { vars: { "--width": "40px" } }),
        Array.from({ length: columns }, (_, column) => h("col", { vars: { "--width": `${Math.round((sheet.widths[column] ?? 10) * 7 + 5)}px` } })),
      ),
      h(
        "thead",
        null,
        h(
          "tr",
          null,
          h("th", { class: "xl-head" }),
          Array.from({ length: columns }, (_, column) => h("th", { scope: "col", class: "xl-head" }, letter(column))),
        ),
      ),
      h(
        "tbody",
        null,
        Array.from({ length: rows }, (_, row) =>
          h(
            "tr",
            null,
            h("th", { scope: "row", class: "xl-head" }, row + 1),
            Array.from({ length: columns }, (_, column) =>
              cellNode(
                sheet.rows[row]?.[column],
                `${letter(column)}${row + 1}`,
                sheet.rows[row]?.[column + 1],
                buttons.find((button) => button.row === row + 1 && button.column === column + 1),
              ),
            ),
          ),
        ),
      ),
    );
    return h(
      "div",
      { class: "xl-scroll", "data-scroll": `excel-${sheet.name}`, tabindex: "0", "data-arrows": true, role: "region", "aria-label": t("c1_window", { sheet: sheet.name }) },
      table,
      left > 0 && h("p", { class: "xl-more" }, t("c1_more_rows", { n: f.whole(left) })),
    );
  }

  function tabs(active, { t, data }) {
    return h(
      "ul",
      { class: "xl-tabs", "data-scroll": "excel-tabs" },
      data.legacy.sheets
        .filter((sheet) => state.hidden || sheet.visibility === "visible")
        .map((sheet) => {
          const secret = sheet.visibility !== "visible";
          return h(
            "li",
            { class: `${sheet === active ? "xl-tab-active" : ""} ${secret ? "xl-tab-hidden" : ""}`, vars: { "--tab": sheet.tab ?? "transparent" } },
            h(
              "button",
              { type: "button", "data-focus": `sheet-${sheet.name}`, "aria-pressed": String(sheet === active), onclick: () => open(sheet.name) },
              secret && icon("lock"),
              sheet.name,
              secret && h("small", null, t(sheet.visibility === "veryHidden" ? "c1_very_hidden" : "c1_is_hidden")),
            ),
          );
        }),
    );
  }

  return function render(ctx) {
    const { file, sheets } = ctx.data.legacy;
    state.render = () => render(ctx);
    state.sheet ??= RESULT_SHEET;
    const sheet = sheets.find((item) => item.name === state.sheet) ?? sheets[0];
    redraw(root, [
      h(
        "div",
        { class: "excel" },
        h("div", { class: "xl-titlebar" }, h("span", { class: "xl-logo", "aria-hidden": "true" }, "X"), file),
        h(
          "div",
          { class: "xl-formula" },
          h("span", { class: "xl-name" }, state.cell?.name ?? "A1"),
          h("span", { class: "xl-fx", "aria-hidden": "true" }, "fx"),
          h("span", { class: "xl-value" }, state.cell?.text ?? sheet.rows[0]?.[0]?.text ?? ""),
        ),
        grid(sheet, ctx),
        tabs(sheet, ctx),
      ),
      facts(ctx),
    ]);
  };
}
