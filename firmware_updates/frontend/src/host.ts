// Where the page runs, and what Home Assistant tells it about the viewer.
//
// Behind ingress the page is an iframe of the Home Assistant frontend on the
// same origin and reads the viewer's language and theme from there; ingress
// has signed the viewer in. Run without a Supervisor, the add-on serves the
// page on a port of its own, and Home Assistant shows it in the sidebar
// through the panel (panel.ts). The panel hands over what ingress would have
// given: the viewer's access token, language and theme, and Home Assistant's
// own address for links into it.

import { HANDOFF, READY, type HandOver } from "./handoff";

interface HassLike {
  language?: string;
  locale?: { language?: string };
  themes?: { darkMode?: boolean };
}

/** How long the page waits for the panel before it goes on without it. */
const WAIT_MS = 2_000;

let handed: HandOver = {};
const listeners = new Set<() => void>();

function sameOrigin(): HassLike | undefined {
  try {
    const root = window.parent?.document?.querySelector("home-assistant") as
      | (Element & { hass?: HassLike })
      | null;
    return root?.hass;
  } catch {
    // A parent on another origin refuses access: the panel, not ingress.
    return undefined;
  }
}

window.addEventListener("message", (event: MessageEvent) => {
  const data = event.data as ({ type?: string } & HandOver) | null;
  if (event.source !== window.parent || data?.type !== HANDOFF) return;
  handed = {
    token: data.token,
    language: data.language,
    dark: data.dark,
    origin: data.origin,
  };
  for (const listener of listeners) listener();
});

export const host = {
  /** The viewer's access token; none behind ingress, which needs none. */
  token: (): string | undefined => handed.token,
  language: (): string | undefined => {
    const hass = sameOrigin();
    return hass?.locale?.language ?? hass?.language ?? handed.language;
  },
  dark: (): boolean | undefined => sameOrigin()?.themes?.darkMode ?? handed.dark,
  /** Home Assistant's address; empty behind ingress, where a path does. */
  origin: (): string => handed.origin ?? "",
};

/** Have listener called whenever the panel hands over something new. */
export function onHandOver(listener: () => void): void {
  listeners.add(listener);
}

/**
 * Ask the panel for its hand-over and wait for it, briefly.
 *
 * Behind ingress, and opened on its own, nobody answers; the page then goes
 * on with what the browser says, and the queue tells it that a sign-in is
 * missing.
 */
export async function reachHost(): Promise<void> {
  if (window.parent === window || sameOrigin()) return;
  const arrived = new Promise<void>((resolve) => {
    const once = () => {
      listeners.delete(once);
      resolve();
    };
    listeners.add(once);
  });
  // The request carries nothing; the answer is checked by its source.
  window.parent.postMessage({ type: READY }, "*");
  await Promise.race([arrived, new Promise((resolve) => setTimeout(resolve, WAIT_MS))]);
}
