// The whole page: a verdict at the top, then what runs, what waits and what
// happened. It only shows; the add-on decides everything it says.

import {
  mdiCheckDecagramOutline,
  mdiClockOutline,
  mdiCloudOffOutline,
  mdiProgressDownload,
  mdiTimerSandComplete,
} from "@mdi/js";
import { LitElement, css, html, nothing, type TemplateResult } from "lit";

import { api, type Queue } from "../api";
import { daytime, t } from "../i18n";
import { historyRow, runningRow, waitingRow } from "../rows";
import { base, tokens, tones, type Tone } from "../theme";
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
    offline: { state: true },
  };

  queue?: Queue;
  /** The add-on did not answer the last question. */
  offline = false;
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
      .chips {
        display: flex;
        flex-wrap: wrap;
        gap: 6px;
        margin-top: 8px;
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
      this.offline = false;
    } catch {
      this.offline = true;
    }
  }

  private verdict(queue: Queue): [Tone, string, string] {
    const { running, waiting } = queue;
    if (!queue.connected) return ["waiting", mdiCloudOffOutline, t("hero.connecting")];
    if (running.length === 1) {
      return ["active", mdiProgressDownload, t("hero.running", { name: running[0].name })];
    }
    if (running.length > 1) {
      return ["active", mdiProgressDownload, t("hero.running_many", { count: running.length })];
    }
    if (waiting.length) {
      return ["waiting", mdiTimerSandComplete, t("hero.waiting", { count: waiting.length })];
    }
    return ["done", mdiCheckDecagramOutline, t("hero.up_to_date")];
  }

  /** Shown while the add-on does not answer; the page keeps asking. */
  private offlineChip(): TemplateResult | typeof nothing {
    return this.offline
      ? html`<fu-chip .symbol=${mdiCloudOffOutline} .label=${t("hero.offline")}></fu-chip>`
      : nothing;
  }

  private hero(queue: Queue): TemplateResult {
    const [tone, symbol, headline] = this.verdict(queue);
    const schedule = queue.schedule;
    const more = queue.running.length ? queue.waiting.length : 0;
    return html`<section class="card hero" tone=${tone}>
      <fu-badge size="large" .symbol=${symbol} .tone=${tone}></fu-badge>
      <div>
        <h2>${headline}</h2>
        <div class="chips">
          <fu-chip
            .symbol=${mdiClockOutline}
            .label=${schedule.mode === "always"
              ? t("hero.always")
              : t("hero.window", { start: daytime(schedule.start), end: daytime(schedule.end) })}
          ></fu-chip>
          ${more
            ? html`<fu-chip .label=${t("hero.also_waiting", { count: more })}></fu-chip>`
            : nothing}
          ${this.offlineChip()}
        </div>
      </div>
    </section>`;
  }

  override render(): TemplateResult {
    const queue = this.queue;
    if (!queue) return html`<div class="page">${this.offlineChip()}</div>`;
    return html`<div class="page">
      ${this.hero(queue)}
      <div class="columns">
        <div>
          ${queue.running.length
            ? html`<h2 class="group">${t("section.running")}</h2>
                <fu-list .rows=${queue.running.map(runningRow)}></fu-list>`
            : nothing}
          <h2 class="group">${t("section.waiting")}</h2>
          <fu-list
            .rows=${queue.waiting.map((item) => waitingRow(item, queue.schedule))}
            .empty=${t("wait.none")}
          ></fu-list>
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
