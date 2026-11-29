// A card of rows, one per device, or a line saying there are none.

import { LitElement, css, html, type TemplateResult } from "lit";

import type { Row } from "../rows";
import { base } from "../theme";
import "./fu-entry";

export class FuList extends LitElement {
  static override properties = {
    rows: { attribute: false },
    empty: { attribute: false },
  };

  rows: Row[] = [];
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
    return html`<ul class="card">
      ${this.rows.map((row) => html`<li><fu-entry .row=${row}></fu-entry></li>`)}
    </ul>`;
  }
}

customElements.define("fu-list", FuList);
