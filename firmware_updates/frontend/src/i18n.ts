// Words, numbers and times in the viewer's language.
//
// The page follows the language Home Assistant is set to. Every string lives
// in translations/ui/<language>.json; a key missing there falls back to
// English, and a key missing in English shows itself, so a gap is visible
// instead of silently blank.

type Dict = { [key: string]: string | Dict };

let words: Dict = {};
let english: Dict = {};
export let language = "en";

async function fetchDict(code: string): Promise<Dict> {
  const response = await fetch(`api/i18n/${code}`);
  if (!response.ok) throw new Error(`no translation for ${code}`);
  return (await response.json()) as Dict;
}

/** The best available language among the preferred ones; English without one. */
export function pick(preferred: string[], available: string[]): string {
  const wanted = preferred
    .flatMap((code) => [code.toLowerCase(), code.toLowerCase().split("-")[0]])
    .find((code) => available.includes(code));
  return wanted ?? "en";
}

/** Load the best available language among the preferred ones. */
export async function loadLanguage(preferred: string[]): Promise<void> {
  const available: string[] = await (await fetch("api/languages")).json();
  language = pick(preferred, available);
  english = await fetchDict("en");
  words = language === "en" ? english : await fetchDict(language);
  document.documentElement.lang = language;
}

// Keys may themselves contain dots, so at every level the rest of the key is
// tried as a whole before descending.
function lookup(dict: Dict, key: string): string | undefined {
  const direct = dict[key];
  if (typeof direct === "string") return direct;
  const parts = key.split(".");
  for (let i = 1; i < parts.length; i++) {
    const head = parts.slice(0, i).join(".");
    const branch = dict[head];
    if (branch && typeof branch === "object") {
      const found = lookup(branch, parts.slice(i).join("."));
      if (found !== undefined) return found;
    }
  }
  return undefined;
}

export type Params = Record<string, string | number | null | undefined>;

/** Translate ``key``; ``{name}`` placeholders are filled from ``params``. */
export function t(key: string, params: Params = {}): string {
  let text = lookup(words, key) ?? lookup(english, key) ?? key;
  if (text.includes(" | ")) {
    const [one, other] = text.split(" | ");
    const count = Number(params.count ?? 0);
    text = new Intl.PluralRules(language).select(count) === "one" ? one : other;
  }
  return text.replace(/\{(\w+)\}/g, (whole, name: string) => {
    const value = params[name];
    if (value === null || value === undefined) return whole;
    // A number reads as the language writes it: 1.850 and 1,5 in German.
    return typeof value === "number"
      ? value.toLocaleString(language, { maximumFractionDigits: 1 })
      : String(value);
  });
}

/** Whether a translation exists for ``key``. */
export function has(key: string): boolean {
  return lookup(words, key) !== undefined || lookup(english, key) !== undefined;
}

/** A point in time; today's times without the date. */
export function clock(iso: string, now: Date = new Date()): string {
  const date = new Date(iso);
  const sameDay = date.toDateString() === now.toDateString();
  return new Intl.DateTimeFormat(
    language,
    sameDay
      ? { timeStyle: "short" }
      : { dateStyle: "medium", timeStyle: "short" },
  ).format(date);
}

/** The time of day alone, for lists already grouped by day. */
export function time(iso: string): string {
  return new Intl.DateTimeFormat(language, { timeStyle: "short" }).format(new Date(iso));
}

/** A time of day the add-on gives as "HH:MM", written as the language writes it. */
export function daytime(hhmm: string): string {
  const [hours, minutes] = hhmm.split(":").map(Number);
  const date = new Date();
  date.setHours(hours, minutes, 0, 0);
  return new Intl.DateTimeFormat(language, { timeStyle: "short" }).format(date);
}

/** Calendar days from now to date: 0 today, 1 tomorrow, -1 yesterday. */
function daysAhead(date: Date, now: Date): number {
  const midnight = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
  return Math.round((midnight(date).getTime() - midnight(now).getTime()) / 86400000);
}

/** A moment ahead: "01:00" today, "tomorrow, 01:00", else with its date. */
export function upcoming(iso: string, now: Date = new Date()): string {
  return daysAhead(new Date(iso), now) === 1
    ? t("time.tomorrow", { time: time(iso) })
    : clock(iso, now);
}

/** A moment passed: "14:59" today, "yesterday, 13:19", else with its date. */
export function past(iso: string, now: Date = new Date()): string {
  return daysAhead(new Date(iso), now) === -1
    ? t("time.yesterday", { time: time(iso) })
    : clock(iso, now);
}
