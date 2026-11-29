// One device in one state: an update running, waiting, or one that happened.
//
// Every list on the page is made of these, so a state looks the same wherever
// it appears. The tone carries the state at a glance; the sentence says what
// it means; technical detail waits behind the chevron.

import {
  mdiAccountClockOutline,
  mdiCheckCircleOutline,
  mdiChevronDown,
  mdiClockTimeEightOutline,
  mdiCloseCircleOutline,
  mdiHandBackLeftOutline,
  mdiLanPending,
  mdiLinkVariantOff,
  mdiPauseCircleOutline,
  mdiPlayCircleOutline,
  mdiProgressDownload,
  mdiRestart,
  mdiSignalOff,
  mdiTimerSandEmpty,
} from "@mdi/js";
import { LitElement, css, html, nothing, type TemplateResult } from "lit";

import { deviceName } from "../ha";
import { t } from "../i18n";
import type { Detail, Row, State } from "../rows";
import { base, tones, type Tone } from "../theme";
import { network } from "../words";
import "./fu-badge";
import "./fu-chip";
import { icon } from "./fu-icon";

/** How each state looks. */
const LOOK: Record<State, [string, Tone]> = {
  running: [mdiProgressDownload, "active"],
  "wait.starts": [mdiPlayCircleOutline, "active"],
  "wait.outside_window": [mdiClockTimeEightOutline, "waiting"],
  "wait.in_use": [mdiAccountClockOutline, "waiting"],
  "wait.network_busy": [mdiLanPending, "waiting"],
  "wait.retry": [mdiRestart, "warning"],
  "wait.gave_up": [mdiTimerSandEmpty, "problem"],
  "wait.unavailable": [mdiSignalOff, "waiting"],
  "wait.disabled": [mdiPauseCircleOutline, "waiting"],
  "outcome.done": [mdiCheckCircleOutline, "done"],
  "outcome.interrupted": [mdiLinkVariantOff, "warning"],
  "outcome.did_not_start": [mdiCloseCircleOutline, "warning"],
  "outcome.refused": [mdiHandBackLeftOutline, "warning"],
  "outcome.gave_up": [mdiTimerSandEmpty, "problem"],
};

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
    tones,
    css`
      :host {
        display: block;
      }
      .row {
        display: grid;
        grid-template-columns: 40px 1fr auto;
        gap: 14px;
        align-items: start;
        padding: 16px 20px;
      }
      h3 {
        margin: 0 0 4px;
        font-size: 17px;
        line-height: 1.35;
        font-weight: 650;
      }
      .meta {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 6px 12px;
        font-size: 13px;
      }
      .pills {
        display: inline-flex;
        flex-wrap: wrap;
        gap: 6px;
      }
      time {
        color: var(--fu-muted);
        font-variant-numeric: tabular-nums;
        white-space: nowrap;
      }
      .text {
        margin: 6px 0 0;
        font-size: 14px;
        line-height: 1.5;
        color: var(--fu-muted);
      }
      .fix {
        margin: 10px 0 0;
        padding: 10px 12px;
        border-radius: 12px;
        font-size: 14px;
        line-height: 1.5;
        background: var(--fu-fix-soft);
      }
      .bar {
        display: grid;
        grid-template-columns: 1fr auto;
        align-items: center;
        gap: 10px;
        margin-top: 10px;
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
        .row {
          grid-template-columns: 36px 1fr auto;
          gap: 12px;
          padding: 14px 16px;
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
    this.setAttribute("tone", LOOK[this.row.state][1]);
  }

  override render(): TemplateResult {
    const row = this.row;
    const [symbol, tone] = LOOK[row.state];
    const details = this.details();
    return html`<div class="row">
      <fu-badge .symbol=${symbol} .tone=${tone}></fu-badge>
      <div>
        <h3>${deviceName(row.name, row.deviceId)}</h3>
        <div class="meta">
          ${row.when ? html`<time>${row.when}</time>` : nothing}
          <span class="pills">
            <fu-chip .label=${row.said.status} .tone=${tone}></fu-chip>
            ${row.protocol ? html`<fu-chip .label=${network(row.protocol)}></fu-chip>` : nothing}
          </span>
        </div>
        ${this.bar()}
        <p class="text">${row.said.text}</p>
        ${row.said.fix ? html`<p class="fix">${row.said.fix}</p>` : nothing}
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
