import { h, icon } from "./dom.js";

const MEDIA = ["TV", "Hörfunk", "Print", "Außenwerbung", "Kino", "Online"];

export function mediaName(media, t) {
  return MEDIA.includes(media) ? t(`media_${MEDIA.indexOf(media)}`) : media;
}

export function sortMedia(names) {
  const place = (name) => (MEDIA.includes(name) ? MEDIA.indexOf(name) : MEDIA.length);
  return [...names].sort((a, b) => place(a) - place(b));
}

export function measured(measure, value, media, { t, f }) {
  if (value === null || value === undefined) return t("no_value");
  if (measure === "tracking" && media === "Online") return t(value === 1 ? "creative" : "creatives", { n: f.whole(value) });
  return f.euro(value);
}

export function severity(finding, t) {
  return h("span", { class: `severity severity-${finding.severity}` }, t(`severity_${finding.severity}`));
}

export function sourceList(finding, t) {
  return h(
    "ul",
    { class: "sources" },
    finding.sources.map((source) =>
      h(
        "li",
        null,
        h(
          "span",
          { class: "source-place" },
          [source.file, source.sheet, t("c4_row", { row: source.row })].filter(Boolean).join(", "),
        ),
        h("span", { class: "source-text" }, h("mark", null, source.excerpt)),
      ),
    ),
  );
}

export function reportLink(url, period, t) {
  return h("a", { class: "download", href: url, download: `Werbecontrolling_${period}.xlsx` }, icon("sheet"), t("c5_download"));
}
