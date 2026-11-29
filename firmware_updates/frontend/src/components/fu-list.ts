// A card of rows, one per device, or a line saying there are none. Where
// the rows share a state, the card opens with the head that says it once.

import { LitElement, css, html, nothing, type TemplateResult } from "lit";

import type { Head, Row } from "../rows";
import { base } from "../theme";
import "./fu-entry";
import "./fu-head";

export class FuList extends LitElement {
  static override properties = {
    rows: { attribute: false },
    head: { attribute: false },
    empty: { attribute: false },
  };

  rows: Row[] = [];
  /** What every row shares; absent where each row says its own state. */
  head?: Head;
  /** What to say when there is no row. */
  empty = "";

  static override styles = [
    base,
    css`
      :host {
        display: block;
      }
      ul {
        list-style: none;
        margin: 0;
        padding: 4px 0;
      }
      li + li {
        border-top: 1px solid var(--fu-border);
      }
      .empty {
        padding: 22px 20px;
        font-size: 14px;
        color: var(--fu-muted);
      }
    `,
  ];

  override render(): TemplateResult {
    if (!this.rows.length) return html`<div class="card empty">${this.empty}</div>`;
    return html`<div class="card">
      ${this.head
        ? html`<fu-head .head=${this.head} .count=${this.rows.length}></fu-head>`
        : nothing}
      <ul>
        ${this.rows.map((row) => html`<li><fu-entry .row=${row}></fu-entry></li>`)}
      </ul>
    </div>`;
  }
}

customElements.define("fu-list", FuList);
