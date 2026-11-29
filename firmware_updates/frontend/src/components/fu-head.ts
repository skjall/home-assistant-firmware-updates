// The head of a group of rows: what all of them share, said once. Its
// symbol and words, how many rows it covers, and what to do where only a
// person can clear the state.

import { LitElement, css, html, nothing, type TemplateResult } from "lit";

import type { Head } from "../rows";
import { base, line, tones } from "../theme";
import "./fu-badge";
import { LOOK } from "./look";

export class FuHead extends LitElement {
  static override properties = {
    head: { attribute: false },
    count: { attribute: false },
  };

  head!: Head;
  /** How many rows the head covers. */
  count = 0;

  static override styles = [
    base,
    line,
    tones,
    css`
      :host {
        display: block;
        border-bottom: 1px solid var(--fu-border);
      }
      .line-grid {
        align-items: center;
        padding-top: 14px;
        padding-bottom: 14px;
      }
      h3 {
        margin: 0;
        font-size: 17px;
        line-height: 1.35;
        font-weight: 700;
      }
      .count {
        color: var(--fu-muted);
        font-weight: 600;
        font-variant-numeric: tabular-nums;
      }
      .hint {
        margin: 2px 0 0;
        font-size: 14px;
        line-height: 1.45;
      }
    `,
  ];

  override render(): TemplateResult {
    const [symbol, tone] = LOOK[this.head.state];
    return html`<div class="line-grid">
      <fu-badge .symbol=${symbol} .tone=${tone}></fu-badge>
      <div>
        <h3>${this.head.label} <span class="count">· ${this.count}</span></h3>
        ${this.head.hint ? html`<p class="hint">${this.head.hint}</p>` : nothing}
      </div>
    </div>`;
  }
}

customElements.define("fu-head", FuHead);
