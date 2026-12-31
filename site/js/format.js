const locales = { de: "de-DE", en: "en-GB" };

export function formatter(language) {
  const locale = locales[language];
  const euro = new Intl.NumberFormat(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const whole = new Intl.NumberFormat(locale, { maximumFractionDigits: 0 });
  const short = new Intl.NumberFormat(locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const signed = new Intl.NumberFormat(locale, {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
    signDisplay: "exceptZero",
  });
  const date = new Intl.DateTimeFormat(locale, { dateStyle: "long", timeZone: "UTC" });
  return {
    euro: (value) =>
      language === "de" ? `${euro.format(value)}\u00a0€` : `€\u00a0${euro.format(value)}`,
    amount: (value) => euro.format(value),
    whole: (value) => whole.format(value),
    seconds: (value) => (value < 0.1 ? `< ${short.format(0.1)}` : short.format(value)),
    percent: (value) => `${short.format(value * 100)}\u00a0%`,
    deviation: (value) => `${signed.format(value)}\u00a0%`,
    date: (value) => {
      const parsed = new Date(value);
      return Number.isNaN(parsed.getTime()) ? String(value) : date.format(parsed);
    },
    period: (value) => {
      const match = /^(\d{4})-Q(\d)$/.exec(value);
      return match ? `Q${match[2]} ${match[1]}` : value;
    },
  };
}

export function parseAmount(text, language) {
  const compact = text.replace(/[\s\u00a0€]/g, "");
  if (compact === "") return null;
  const pattern =
    language === "de" ? /^-?(\d{1,3}(\.\d{3})+|\d+)(,\d+)?$/ : /^-?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?$/;
  if (!pattern.test(compact)) return text.trim();
  const plain =
    language === "de" ? compact.replaceAll(".", "").replace(",", ".") : compact.replaceAll(",", "");
  return Number(plain);
}
