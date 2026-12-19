// The whole page: the numbers at the top, then what runs, what waits - by
// reason - and what happened. It only shows; the add-on decides everything
// it says.

import {
  mdiAccountLockOutline,
  mdiCheckDecagramOutline,
  mdiCloudOffOutline,
  mdiProgressDownload,
  mdiTimerSandComplete,
} from "@mdi/js";
import { LitElement, css, html, nothing, type TemplateResult } from "lit";

import { api, SignedOut, type Queue } from "../api";
import { onHandOver } from "../host";
import { t } from "../i18n";
import { groupHead, groupRows, historyRow, runningRow } from "../rows";
import { base, tokens, tones, type Tone } from "../theme";
import { summary } from "../words";
import "./fu-badge";
import "./fu-chip";
import "./fu-list";

/**
 * Progress moves by the second while an update runs, and the answer is
 * small, so the page simply asks again; a missed change costs a few seconds.
 */
const POLL_MS = 5_000;

export class FuApp extends LitElement {
  static override properties = {
    queue: { state: true },
    connection: { state: true },
  };

  queue?: Queue;
  /**
   * How the last question went: answered; not answered by the add-on; or
   * answered, but the viewer is not signed in to Home Assistant.
   */
  connection: "online" | "offline" | "signedOut" = "online";
  private poll?: number;

  static override styles = [
    tokens,
    base,
    tones,
    css`
      :host {
        display: block;
        min-height: 100vh;
        background: var(--fu-bg);
      }
      .page {
        max-width: 1680px;
        margin: 0 auto;
        padding: 24px 20px 48px;
      }
      .hero {
        display: grid;
        grid-template-columns: auto 1fr;
        gap: 18px;
        align-items: center;
        padding: 22px 24px;
        background: linear-gradient(
          120deg,
          color-mix(in srgb, var(--tone) 14%, var(--fu-surface)) 0%,
          var(--fu-surface) 70%
        );
      }
      .hero h2 {
        margin: 0;
        font-size: 22px;
        line-height: 1.25;
      }
      /* A line breaks between its numbers, never inside one. */
      .part {
        white-space: nowrap;
      }
      .chips {
        display: flex;
        flex-wrap: wrap;
        gap: 6px;
        margin-top: 8px;
      }
      /* The groups of the queue, one card each. */
      fu-list + fu-list {
        margin-top: 12px;
      }
      .columns {
        display: grid;
        gap: 0 12px;
        align-items: start;
      }
      /* Side by side once both fit: what is ahead, and what is behind. */
      @media (min-width: 1100px) {
        .columns {
          grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
        }
      }
      @media (max-width: 700px) {
        .page {
          padding: 16px 12px 40px;
        }
        .hero {
          padding: 18px;
          gap: 14px;
        }
        .hero h2 {
          font-size: 19px;
        }
      }
    `,
  ];

  override connectedCallback(): void {
    super.connectedCallback();
    void this.load();
    this.poll = window.setInterval(() => {
      if (document.visibilityState === "visible") void this.load();
    }, POLL_MS);
    document.addEventListener("visibilitychange", this.onVisible);
    // A new token from Home Assistant may open what the old one could not.
    onHandOver(() => void this.load());
  }

  override disconnectedCallback(): void {
    super.disconnectedCallback();
    window.clearInterval(this.poll);
    document.removeEventListener("visibilitychange", this.onVisible);
  }

  /** A page coming back from the background shows the present at once. */
  private onVisible = () => {
    if (document.visibilityState === "visible") void this.load();
  };

  private async load(): Promise<void> {
    try {
      this.queue = await api.queue();
      this.connection = "online";
    } catch (err) {
      this.connection = err instanceof SignedOut ? "signedOut" : "offline";
    }
  }

  /** The tone and symbol of the whole page: what matters most right now. */
  private verdict(queue: Queue): [Tone, string] {
    if (!queue.connected) return ["waiting", mdiCloudOffOutline];
    if (queue.running.length) return ["active", mdiProgressDownload];
    if (queue.waiting.length) return ["waiting", mdiTimerSandComplete];
    return ["done", mdiCheckDecagramOutline];
  }

  /** Shown while the add-on does not answer or lets nobody in; the page keeps asking. */
  private stateChip(): TemplateResult | typeof nothing {
    switch (this.connection) {
      case "signedOut":
        return html`<fu-chip
          .symbol=${mdiAccountLockOutline}
          .label=${t("hero.signed_out")}
        ></fu-chip>`;
      case "offline":
        return html`<fu-chip .symbol=${mdiCloudOffOutline} .label=${t("hero.offline")}></fu-chip>`;
      case "online":
        return nothing;
    }
  }

  private hero(queue: Queue): TemplateResult {
    const [tone, symbol] = this.verdict(queue);
    const chip = this.stateChip();
    return html`<section class="card hero" tone=${tone}>
      <fu-badge size="large" .symbol=${symbol} .tone=${tone}></fu-badge>
      <div>
        <h2>
          ${summary(queue).map(
            (part, index) => html`${index ? " · " : ""}<span class="part">${part}</span>`,
          )}
        </h2>
        ${chip === nothing ? nothing : html`<div class="chips">${chip}</div>`}
      </div>
    </section>`;
  }

  override render(): TemplateResult {
    const queue = this.queue;
    if (!queue) return html`<div class="page">${this.stateChip()}</div>`;
    return html`<div class="page">
      ${this.hero(queue)}
      <div class="columns">
        <div>
          ${queue.running.length
            ? html`<h2 class="group">${t("section.running")}</h2>
                <fu-list .rows=${queue.running.map(runningRow)}></fu-list>`
            : nothing}
          <h2 class="group">${t("section.waiting")}</h2>
          ${queue.waiting.length
            ? queue.waiting.map(
                (group) =>
                  html`<fu-list
                    .head=${groupHead(group, queue.schedule)}
                    .rows=${groupRows(group)}
                  ></fu-list>`,
              )
            : html`<fu-list .empty=${t("wait.none")}></fu-list>`}
        </div>
        <div>
          <h2 class="group">${t("section.history")}</h2>
          <fu-list .rows=${queue.history.map(historyRow)} .empty=${t("outcome.none")}></fu-list>
        </div>
      </div>
    </div>`;
  }
}

customElements.define("fu-app", FuApp);
