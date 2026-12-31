import { h, icon, redraw } from "./dom.js";
import { distinct, weeksOf } from "./model.js";

const letter = (index) =>
  index < 26 ? String.fromCharCode(65 + index) : `A${String.fromCharCode(39 + index)}`;

export function createProblem(root) {
  const state = { hidden: false, cell: null };

  function facts({ t, f, data }) {
    const { sheets, modules } = data.legacy;
    const hidden = sheets.filter((sheet) => sheet.visibility !== "visible").length;
    const very = sheets.filter((sheet) => sheet.visibility === "veryHidden").length;
    const lines = modules.reduce((total, module) => total + module.lines.length, 0);
    const mistakes = data.rules.filter((rule) => rule.kind === "mistake").length;
    const items = [
      [t("c1_fact_color"), t("c1_fact_color_text")],
      [t("c1_fact_hidden", { hidden }), t(very ? "c1_fact_hidden_text" : "c1_fact_hidden_plain", { very })],
      [
        t("c1_fact_code", { lines: f.whole(lines) }),
        t("c1_fact_code_text", { rules: data.rules.length, mistakes }),
      ],
    ];
    return h(
      "ul",
      { class: "facts" },
      items.map(([title, text], index) =>
        h(
          "li",
          null,
          h("h3", null, title),
          h("p", null, text),
          index === 1 &&
            h(
              "button",
              {
                type: "button",
                class: "quiet",
                "data-focus": "hidden",
                "aria-pressed": String(state.hidden),
                onclick: () => {
                  state.hidden = !state.hidden;
                  state.render();
                },
              },
              icon("lock"),
              t(state.hidden ? "c1_hide_hidden" : "c1_show_hidden"),
            ),
        ),
      ),
    );
  }

  function grid({ t, f, data }) {
    const period = Object.keys(data.cells).at(-1);
    const cells = data.cells[period].legacy.filter((cell) => cell.status !== "leer");
    const weeks = weeksOf(cells);
    const rows = distinct(cells.map((cell) => `${cell.key.brand}|${cell.key.media}`));
    const lookup = new Map(cells.map((cell) => [`${cell.key.brand}|${cell.key.media}|${cell.key.kw}`, cell]));
    const columns = weeks.length + 2;
    const rowNumber = (number) => h("th", { scope: "row", class: "xl-head" }, number);
    const table = h(
      "table",
      { class: "xl-grid" },
      h(
        "thead",
        null,
        h(
          "tr",
          null,
          h("th", { class: "xl-head xl-corner" }),
          Array.from({ length: columns }, (_, index) => h("th", { scope: "col", class: "xl-head" }, letter(index))),
        ),
      ),
      h(
        "tbody",
        null,
        h(
          "tr",
          null,
          rowNumber(1),
          h("td", { colspan: columns - 3, class: "xl-title" }, t("c1_sheet_title", { period: f.period(period) })),
          h("td", { colspan: 3, class: "xl-macro" }, h("span", null, t("c1_button"))),
        ),
        h(
          "tr",
          { class: "xl-labels" },
          rowNumber(2),
          h("td", null, t("c1_brand")),
          h("td", null, t("c1_media")),
          weeks.map((week) => h("td", null, `KW${week}`)),
        ),
        rows.map((row, index) => {
          const [brand, media] = row.split("|");
          return h(
            "tr",
            null,
            rowNumber(index + 3),
            h("td", null, brand),
            h("td", null, media),
            weeks.map((week, column) => {
              const cell = lookup.get(`${row}|${week}`);
              if (!cell) return h("td", null);
              const name = `${letter(column + 2)}${index + 3}`;
              const value = f.whole(cell.agency ?? 0);
              return h(
                "td",
                {
                  class: `xl-number xl-${cell.status} ${state.cell?.name === name ? "xl-active" : ""}`,
                  onclick: () => {
                    state.cell = { name, value };
                    state.render();
                  },
                },
                value,
              );
            }),
          );
        }),
      ),
    );
    return h("div", { class: "xl-scroll", "data-scroll": "excel", tabindex: "0", "data-arrows": true, role: "region", "aria-label": t("c1_window") }, table);
  }

  function tabs({ t, data }) {
    const { sheets } = data.legacy;
    const visible = sheets.filter((sheet) => sheet.visibility === "visible");
    const active = visible.find((sheet) => /kontroll|ergebnis|auswertung/i.test(sheet.name)) ?? visible[0];
    return h(
      "ul",
      { class: "xl-tabs" },
      sheets
        .filter((sheet) => state.hidden || sheet.visibility === "visible")
        .map((sheet) => {
          const secret = sheet.visibility !== "visible";
          return h(
            "li",
            { class: `${sheet === active ? "xl-tab-active" : ""} ${secret ? "xl-tab-hidden" : ""}` },
            secret && icon("lock"),
            sheet.name,
            secret &&
              h("small", null, t(sheet.visibility === "veryHidden" ? "c1_very_hidden" : "c1_is_hidden")),
          );
        }),
    );
  }

  return function render(ctx) {
    state.render = () => render(ctx);
    redraw(root, [
      h(
        "div",
        { class: "excel" },
        h("div", { class: "xl-titlebar" }, h("span", { class: "xl-logo", "aria-hidden": "true" }, "X"), ctx.data.legacy.file),
        h(
          "div",
          { class: "xl-formula" },
          h("span", { class: "xl-name" }, state.cell?.name ?? "A1"),
          h("span", { class: "xl-fx", "aria-hidden": "true" }, "fx"),
          h("span", null, state.cell?.value ?? ctx.t("c1_sheet_title", { period: ctx.f.period(Object.keys(ctx.data.cells).at(-1)) })),
        ),
        grid(ctx),
        tabs(ctx),
      ),
      facts(ctx),
    ]);
  };
}
