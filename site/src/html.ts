export type Html = { readonly markup: string };

type Value = Html | string | number | readonly Value[];

const entities: Record<string, string> = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
};

function render(value: Value): string {
  if (Array.isArray(value)) {
    return value.map(render).join("");
  }
  if (typeof value === "string" || typeof value === "number") {
    return String(value).replace(/[&<>"']/g, (character) => entities[character]);
  }
  if (value && typeof (value as Html).markup === "string") {
    return (value as Html).markup;
  }
  // The build runs without a type checker, so a missing content field stops it here.
  throw new TypeError(`Cannot render ${String(value)} into the page`);
}

/** Builds markup from a template literal. Every interpolated string is escaped. */
export function html(strings: TemplateStringsArray, ...values: Value[]): Html {
  return {
    markup: strings.reduce(
      (markup, part, index) => markup + render(values[index - 1]) + part,
    ),
  };
}
