const SVG = "http://www.w3.org/2000/svg";

function append(node, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function apply(node, props) {
  for (const [name, value] of Object.entries(props ?? {})) {
    if (value === null || value === undefined || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "vars") for (const [key, item] of Object.entries(value)) node.style.setProperty(key, item);
    else node.setAttribute(name, value === true ? "" : String(value));
  }
  return node;
}

export function h(tag, props, ...children) {
  return append(apply(document.createElement(tag), props), children);
}

export function s(tag, props, ...children) {
  return append(apply(document.createElementNS(SVG, tag), props), children);
}

export function icon(name, className = "") {
  return s("svg", { class: `icon ${className}`, "aria-hidden": "true" }, s("use", { href: `#i-${name}` }));
}

export function statusMark(status) {
  return h("span", { class: `mark mark-${status}` }, icon(status));
}

export function segmented(label, options, current, choose) {
  return h(
    "div",
    { class: "segmented", role: "group", "aria-label": label },
    options.map((option) =>
      h(
        "button",
        {
          type: "button",
          "data-focus": `${label}-${option.value}`,
          "aria-pressed": String(option.value === current),
          onclick: () => choose(option.value),
        },
        option.label,
        option.note !== undefined && h("span", { class: "count" }, option.note),
      ),
    ),
  );
}

export function redraw(root, children) {
  const focus = root.contains(document.activeElement) ? document.activeElement.dataset.focus : null;
  const scrolls = new Map(
    [...root.querySelectorAll("[data-scroll]")].map((node) => [
      node.dataset.scroll,
      [node.scrollLeft, node.scrollTop],
    ]),
  );
  root.replaceChildren(...[children].flat(Infinity).filter(Boolean));
  for (const node of root.querySelectorAll("[data-scroll]")) {
    const [left, top] = scrolls.get(node.dataset.scroll) ?? [0, 0];
    node.scrollLeft = left;
    node.scrollTop = top;
  }
  if (focus) root.querySelector(`[data-focus="${CSS.escape(focus)}"]`)?.focus({ preventScroll: true });
}
