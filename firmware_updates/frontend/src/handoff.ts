// What the sidebar panel (panel.ts) and the page (host.ts) say to each other
// when the add-on runs without a Supervisor. Kept apart from both, so the
// panel loads none of the page's code into Home Assistant's own window.

/** The panel's hand-over; the page asks for it with READY. */
export const HANDOFF = "firmware-updates:hass";
export const READY = "firmware-updates:ready";

export interface HandOver {
  token?: string;
  language?: string;
  dark?: boolean;
  origin?: string;
}

/** What both read from Home Assistant's hass object. */
export interface HassLike {
  language?: string;
  locale?: { language?: string };
  themes?: { darkMode?: boolean };
}

/** The viewer's language as Home Assistant has it: their profile's, else the server's. */
export function languageOf(hass: HassLike | undefined): string | undefined {
  return hass?.locale?.language ?? hass?.language;
}
