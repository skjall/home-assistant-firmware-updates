// One device in one state: an update running, waiting, or one that happened.
//
// Every list on the page is made of these, so a state looks the same wherever
// it appears. A row shows only what is its own - name, network, versions, a
// time, progress; a state its group already shows is left out. Technical
// detail waits behind the chevron.

import { mdiChevronDown } from "@mdi/js";
import { LitElement, css, html, nothing, type TemplateResult } from "lit";

import { deviceName } from "../ha";
import { t } from "../i18n";
import type { Detail, Row } from "../rows";
import { base, line, tones } from "../theme";
import { network } from "../words";
import "./fu-badge";
import "./fu-chip";
import { icon } from "./fu-icon";
import { LOOK } from "./look";

export class FuEntry extends LitElement {
  static override properties = {
    row: { attribute: false },
    open: { state: true },
  };

  row!: Row;
  /** Whether the technical detail is shown. */
  open = false;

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
      time {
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
      .chevron {
        display: grid;
        place-items: center;
        margin-top: 2px;
        padding: 4px;
        border: 0;
        border-radius: 8px;
        background: none;
        color: var(--fu-muted);
        cursor: pointer;
      }
      /* The chevron sits on the row's first line, beside the symbol where there is one. */
      .own .chevron {
        margin-top: 6px;
      }
      .chevron:focus-visible {
        outline: 2px solid var(--fu-primary);
      }
      .chevron svg.icon {
        transition: transform 0.2s ease;
      }
      .chevron[aria-expanded="true"] svg.icon {
        transform: rotate(180deg);
      }
      dl {
        display: grid;
        grid-template-columns: max-content 1fr;
        gap: 4px 12px;
        margin: 8px 0 0;
        padding: 10px 12px;
        border-radius: 12px;
        background: var(--fu-surface-2);
        font-size: 13px;
        color: var(--fu-muted);
      }
      dt {
        font-weight: 600;
      }
      dd {
        margin: 0;
        min-width: 0;
      }
      code {
        font-family: ui-monospace, "SFMono-Regular", Menlo, monospace;
        font-size: 12px;
        word-break: break-word;
      }
      @media (max-width: 600px) {
        /* A value needs the whole width there, or an entity id breaks apart. */
        dl {
          grid-template-columns: 1fr;
          gap: 0;
        }
        dd + dt {
          margin-top: 6px;
        }
        .own .line {
          min-height: 36px;
        }
        .own .chevron {
          margin-top: 4px;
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

  /** The technical detail that has a value; the chevron opens it. */
  private details(): Detail[] {
    return this.row.details.filter(
      ([, value]) => value !== null && value !== undefined && value !== "",
    );
  }

  /** The bar and its number take the row's tone, like its badge and chip. */
  override updated(): void {
    if (this.row.state) this.setAttribute("tone", LOOK[this.row.state][1]);
    else this.removeAttribute("tone");
  }

  override render(): TemplateResult {
    const row = this.row;
    const look = row.state ? LOOK[row.state] : undefined;
    const details = this.details();
    return html`<div class="row line-grid ${look ? "own" : ""}">
      ${look ? html`<fu-badge .symbol=${look[0]} .tone=${look[1]}></fu-badge>` : html`<span></span>`}
      <div>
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
        </div>
        ${this.bar()}
        ${this.open && details.length
          ? html`<dl>
              ${details.map(
                ([label, value]) =>
                  html`<dt>${label}</dt>
                    <dd><code>${String(value)}</code></dd>`,
              )}
            </dl>`
          : nothing}
      </div>
      ${details.length
        ? html`<button
            class="chevron"
            aria-expanded=${this.open ? "true" : "false"}
            aria-label=${t(this.open ? "details.hide" : "details.show")}
            title=${t(this.open ? "details.hide" : "details.show")}
            @click=${() => (this.open = !this.open)}
          >
            ${icon(mdiChevronDown)}
          </button>`
        : nothing}
    </div>`;
  }
}

customElements.define("fu-entry", FuEntry);
