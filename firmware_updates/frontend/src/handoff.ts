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
