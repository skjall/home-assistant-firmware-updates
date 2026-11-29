// A short state or fact in a pill: tinted by its tone, or plain grey.

import { LitElement, css, html, nothing, type TemplateResult } from "lit";

import { base, tones, type Tone } from "../theme";
import { icon } from "./fu-icon";

export class FuChip extends LitElement {
  static override properties = {
    label: { attribute: false },
    tone: { reflect: true },
    symbol: { attribute: false },
  };

  label = "";
  /** What the chip's state means; neutral for a plain fact. */
  tone: Tone | "neutral" = "neutral";
  /** An mdi path shown before the label. */
  symbol?: string;

  static override styles = [
    base,
    tones,
    css`
      :host {
        display: inline-flex;
      }
      span {
        display: inline-flex;
        align-items: center;
        gap: 4px;
        padding: 2px 10px;
        border-radius: 999px;
        font-size: 12px;
        font-weight: 600;
        line-height: 20px;
        white-space: nowrap;
        color: var(--tone);
        background: var(--tone-soft);
      }
      :host([tone="neutral"]) span {
        color: var(--fu-muted);
        background: var(--fu-surface-2);
      }
      svg.icon {
        width: 16px;
        height: 16px;
      }
    `,
  ];

  override render(): TemplateResult {
    return html`<span>${this.symbol ? icon(this.symbol) : nothing}${this.label}</span>`;
  }
}

customElements.define("fu-chip", FuChip);
