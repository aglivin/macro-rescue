import { h, icon } from "./dom.js";

const CHAPTERS = ["start", "problem", "makro", "beweis", "ergebnis", "ablauf"];
const FORWARD = ["ArrowRight", "PageDown"];
const BACK = ["ArrowLeft", "PageUp"];
const OWN_KEYS = "input, select, textarea, [data-arrows], [contenteditable]";

export function forwardTarget({ current, top, more }) {
  return top > 8 && more ? current : current + 1;
}

export function createNavigation(list) {
  const sections = CHAPTERS.map((id) => document.getElementById(id));
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  let current = 0;
  let pending = null;
  let timer = 0;

  function mark(index) {
    current = index;
    [...list.children].forEach((item, position) => {
      item.classList.toggle("passed", position <= index);
      const link = item.firstElementChild;
      if (position === index) link.setAttribute("aria-current", "step");
      else link.removeAttribute("aria-current");
    });
  }

  function settle() {
    pending = null;
    const middle = innerHeight * 0.45;
    const index = sections.findLastIndex((section) => section.getBoundingClientRect().top <= middle);
    mark(Math.max(0, index));
  }

  function go(index) {
    const target = Math.max(0, Math.min(sections.length - 1, index));
    pending = target;
    clearTimeout(timer);
    timer = setTimeout(settle, 1200);
    mark(target);
    sections[target].scrollIntoView({ behavior: calm.matches ? "auto" : "smooth", block: "start" });
    sections[target].focus({ preventScroll: true });
    const url = new URL(location.href);
    url.hash = CHAPTERS[target];
    history.replaceState(null, "", url);
  }

  let frame = 0;
  function follow() {
    if (pending !== null || frame) return;
    frame = requestAnimationFrame(() => {
      frame = 0;
      if (pending === null) settle();
    });
  }

  for (const event of ["scroll", "resize"]) addEventListener(event, follow, { passive: true });
  addEventListener("scrollend", settle, { passive: true });
  for (const event of ["wheel", "touchmove"]) {
    addEventListener(event, () => (pending = null), { passive: true });
  }

  addEventListener("keydown", (event) => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.defaultPrevented) return;
    if (event.target instanceof Element && event.target.closest(OWN_KEYS)) return;
    if (scrollsInside(event.key)) return;
    if (FORWARD.includes(event.key)) go(ahead());
    else if (BACK.includes(event.key)) go((pending ?? current) - 1);
    else return;
    event.preventDefault();
  });

  function ahead() {
    if (pending !== null) return pending + 1;
    const more = scrollY + innerHeight < document.documentElement.scrollHeight - 2;
    return forwardTarget({ current, top: sections[current].getBoundingClientRect().top, more });
  }

  function scrollsInside(key) {
    if ((pending ?? current) !== 0) return false;
    const { top, bottom } = sections[0].getBoundingClientRect();
    return (key === "PageDown" && bottom > innerHeight + 8) || (key === "PageUp" && top < -8);
  }

  function render(t) {
    list.replaceChildren(
      ...CHAPTERS.map((id, index) =>
        h(
          "li",
          null,
          h(
            "a",
            {
              href: `#${id}`,
              "aria-label": `${index || ""} ${t(`nav_${id}`)}`.trim(),
              onclick: (event) => {
                event.preventDefault();
                go(index);
              },
            },
            index === 0 ? icon("home", "step-home") : h("span", { class: "step-number" }, index),
            h("span", { class: "step-name" }, t(`nav_${id}`)),
          ),
        ),
      ),
    );
    mark(current);
  }

  function restore() {
    const index = CHAPTERS.indexOf(location.hash.slice(1));
    if (index > 0) sections[index].scrollIntoView({ behavior: "auto", block: "start" });
    settle();
  }

  return { render, restore };
}
