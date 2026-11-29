// Colours, spacing and type shared by every component.
//
// The page follows Home Assistant's light or dark mode when it can read it,
// otherwise the system setting. The palette is Matter Health's, so the two
// add-on pages look like one family.

import { css } from "lit";

/**
 * What a state means for the user. Each has its colour, so a row reads at a
 * glance before a word of it is read: blue for what runs now, grey for a
 * plain wait, amber for a try that did not finish, red for a device that is
 * no longer tried, green for what is done.
 */
export type Tone = "active" | "waiting" | "warning" | "problem" | "done";

export const tokens = css`
  :host {
    --fu-bg: #f6f7fb;
    --fu-surface: #ffffff;
    --fu-surface-2: #f1f3f8;
    --fu-border: #e2e6ef;
    --fu-text: #161a23;
    --fu-muted: #586173;
    --fu-primary: #0a6cd1;
    --fu-primary-soft: #e6f0fc;
    --fu-problem: #b91c1c;
    --fu-warning: #a15c07;
    --fu-ok: #047857;
    --fu-shadow: 0 1px 2px rgb(16 24 40 / 6%), 0 4px 16px rgb(16 24 40 / 6%);
    --fu-radius: 16px;
    --fu-font: "Inter", "Roboto", system-ui, -apple-system, "Segoe UI", sans-serif;
    color: var(--fu-text);
    font-family: var(--fu-font);
    -webkit-font-smoothing: antialiased;
  }

  :host([theme="dark"]) {
    --fu-bg: #111318;
    --fu-surface: #1a1d24;
    --fu-surface-2: #22262f;
    --fu-border: #2e333e;
    --fu-text: #eef0f5;
    --fu-muted: #a3abbc;
    --fu-primary: #6db3ff;
    --fu-primary-soft: #16263a;
    --fu-problem: #ff8a8a;
    --fu-warning: #fcd07a;
    --fu-ok: #6ee7b7;
    --fu-shadow: 0 1px 2px rgb(0 0 0 / 30%), 0 6px 20px rgb(0 0 0 / 25%);
  }
`;

export const base = css`
  * {
    box-sizing: border-box;
  }
  a.device {
    color: inherit;
    text-decoration: none;
  }
  a.device:hover,
  a.device:focus-visible {
    text-decoration: underline;
  }
  svg.icon {
    width: 20px;
    height: 20px;
    fill: currentColor;
    flex: none;
  }
  .muted {
    color: var(--fu-muted);
  }
  .card {
    background: var(--fu-surface);
    border: 1px solid var(--fu-border);
    border-radius: var(--fu-radius);
    box-shadow: var(--fu-shadow);
  }
  /* The heading over a group of cards. */
  .group {
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--fu-muted);
    margin: 24px 4px 10px;
  }
`;

/**
 * A line of a card: the symbol column, the content and the chevron. A group's
 * head and its rows use the same one, so the names line up under the head.
 */
export const line = css`
  .line-grid {
    display: grid;
    grid-template-columns: 40px 1fr auto;
    gap: 14px;
    padding: 12px 20px;
  }
  @media (max-width: 600px) {
    .line-grid {
      grid-template-columns: 36px 1fr auto;
      gap: 12px;
      padding: 10px 16px;
    }
  }
`;

/** --tone and --tone-soft for a component or element with a tone attribute. */
export const tones = css`
  :host,
  [tone] {
    --tone: var(--fu-muted);
    --tone-soft: color-mix(in srgb, var(--fu-muted) 14%, transparent);
  }
  :host([tone="active"]),
  [tone="active"] {
    --tone: var(--fu-primary);
    --tone-soft: var(--fu-primary-soft);
  }
  :host([tone="warning"]),
  [tone="warning"] {
    --tone: var(--fu-warning);
    --tone-soft: color-mix(in srgb, var(--fu-warning) 12%, transparent);
  }
  :host([tone="problem"]),
  [tone="problem"] {
    --tone: var(--fu-problem);
    --tone-soft: color-mix(in srgb, var(--fu-problem) 12%, transparent);
  }
  :host([tone="done"]),
  [tone="done"] {
    --tone: var(--fu-ok);
    --tone-soft: color-mix(in srgb, var(--fu-ok) 12%, transparent);
  }
`;
