// One device in one state: an update running, waiting, or one that happened.
//
// Every list on the page is made of these, so a state looks the same wherever
// it appears. A row shows only what is its own - name, network, versions, a
// time, progress, and the facts of its cause; a state its group already
// shows is left out.

import { LitElement, css, html, nothing, type TemplateResult } from "lit";

import { deviceName } from "../ha";
import { t } from "../i18n";
import type { Row } from "../rows";
import { base, line, tones } from "../theme";
import { network } from "../words";
import "./fu-badge";
import "./fu-chip";
import { LOOK } from "./look";

export class FuEntry extends LitElement {
  static override properties = {
    row: { attribute: false },
  };

  row!: Row;

  static override styles = [
    base,
    line,
    tones,
    css`
      :host {
        display: block;
      }
      .row {
        align-items: start;
      }
      /* Lets a long cause shrink to the row instead of widening the page. */
      .content {
        min-width: 0;
      }
      .line {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 4px 10px;
        min-height: 28px;
      }
      /* Beside its symbol a row centres on it. */
      .own .line {
        min-height: 40px;
      }
      h3 {
        margin: 0;
        font-size: 15px;
        line-height: 1.35;
        font-weight: 600;
      }
      .pills {
        display: inline-flex;
        flex-wrap: wrap;
        gap: 6px;
      }
      .facts {
        display: inline-flex;
        flex-wrap: wrap;
        gap: 4px 10px;
      }
      .versions,
      time,
      .cause {
        font-size: 13px;
        color: var(--fu-muted);
        font-variant-numeric: tabular-nums;
        white-space: nowrap;
      }
      .bar {
        display: grid;
        grid-template-columns: 1fr auto;
        align-items: center;
        gap: 10px;
        margin: 2px 0 4px;
      }
      .track {
        height: 8px;
        border-radius: 999px;
        background: var(--fu-surface-2);
        overflow: hidden;
      }
      .fill {
        height: 100%;
        border-radius: 999px;
        background: var(--tone);
        transition: width 0.6s ease;
      }
      .percent {
        min-width: 3.2em;
        text-align: right;
        font-size: 15px;
        font-weight: 700;
        color: var(--tone);
        font-variant-numeric: tabular-nums;
      }
      /* Narrow, the facts break between each other; a long message is cut short. */
      .cause {
        display: flex;
        flex-wrap: wrap;
        min-width: 0;
        max-width: 100%;
      }
      .cause span {
        flex: none;
      }
      .cause span:not(:last-child)::after {
        content: " · ";
        white-space: pre;
      }
      .cause .long {
        flex: 0 1 auto;
        min-width: 0;
        overflow: hidden;
        text-overflow: ellipsis;
      }
      @media (max-width: 600px) {
        .own .line {
          min-height: 36px;
        }
        /* Narrow, the facts always take their own line, so every row breaks alike. */
        .facts {
          flex-basis: 100%;
        }
      }
    `,
  ];

  private bar(): TemplateResult | typeof nothing {
    if (this.row.progress === undefined || this.row.progress === null) return nothing;
    const percent = Math.max(0, Math.min(100, Math.round(this.row.progress)));
    return html`<div class="bar">
      <div
        class="track"
        role="progressbar"
        aria-valuemin="0"
        aria-valuemax="100"
        aria-valuenow=${percent}
      >
        <div class="fill" style="width: ${percent}%"></div>
      </div>
      <span class="percent">${t("running.percent", { percent })}</span>
    </div>`;
  }

  private cause(): TemplateResult | typeof nothing {
    if (!this.row.cause.length) return nothing;
    return html`<span class="cause">
      ${this.row.cause.map((fact) =>
        fact.long
          ? html`<span class="long" title=${fact.text}>${fact.text}</span>`
          : html`<span>${fact.text}</span>`,
      )}
    </span>`;
  }

  /** The bar and its number take the row's tone, like its badge and chip. */
  override updated(): void {
    if (this.row.state) this.setAttribute("tone", LOOK[this.row.state][1]);
    else this.removeAttribute("tone");
  }

  override render(): TemplateResult {
    const row = this.row;
    const look = row.state ? LOOK[row.state] : undefined;
    return html`<div class="row line-grid ${look ? "own" : ""}">
      ${look ? html`<fu-badge .symbol=${look[0]} .tone=${look[1]}></fu-badge>` : html`<span></span>`}
      <div class="content">
        <div class="line">
          <h3>${deviceName(row.name, row.deviceId)}</h3>
          <span class="pills">
            ${row.status && look
              ? html`<fu-chip .label=${row.status} .tone=${look[1]}></fu-chip>`
              : nothing}
            ${row.protocol ? html`<fu-chip .label=${network(row.protocol)}></fu-chip>` : nothing}
          </span>
          <span class="facts">
            <span class="versions">${row.versions}</span>
            ${row.when ? html`<time>${row.when}</time>` : nothing}
          </span>
          ${this.cause()}
        </div>
        ${this.bar()}
      </div>
    </div>`;
  }
}

customElements.define("fu-entry", FuEntry);
