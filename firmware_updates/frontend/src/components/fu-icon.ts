// An mdi icon, drawn in the current text colour.

import { html, svg, type TemplateResult } from "lit";

export function icon(path: string): TemplateResult {
  return html`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">
    ${svg`<path d=${path}></path>`}
  </svg>`;
}
