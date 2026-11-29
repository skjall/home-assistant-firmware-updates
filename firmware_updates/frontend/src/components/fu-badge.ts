// The symbol of a state on a tile tinted in its tone: large at the top of
// the page, normal in a row.

import { LitElement, css, type TemplateResult } from "lit";

import { base, tones, type Tone } from "../theme";
import { icon } from "./fu-icon";

export class FuBadge extends LitElement {
  static override properties = {
    symbol: { attribute: false },
    tone: { reflect: true },
    size: { reflect: true },
  };

  /** The mdi path to show. */
  symbol = "";
  tone: Tone = "waiting";
  size: "normal" | "large" = "normal";

  static override styles = [
    base,
    tones,
    css`
      :host {
        display: grid;
        place-items: center;
        width: 40px;
        height: 40px;
        border-radius: 12px;
        color: var(--tone);
        background: var(--tone-soft);
      }
      svg.icon {
        width: 22px;
        height: 22px;
      }
      :host([size="large"]) {
        width: 56px;
        height: 56px;
        border-radius: 16px;
        background: color-mix(in srgb, var(--tone) 14%, transparent);
      }
      :host([size="large"]) svg.icon {
        width: 32px;
        height: 32px;
      }
      @media (max-width: 700px) {
        :host {
          width: 36px;
          height: 36px;
          border-radius: 10px;
        }
        :host([size="large"]) {
          width: 48px;
          height: 48px;
        }
      }
    `,
  ];

  override render(): TemplateResult {
    return icon(this.symbol);
  }
}

customElements.define("fu-badge", FuBadge);
