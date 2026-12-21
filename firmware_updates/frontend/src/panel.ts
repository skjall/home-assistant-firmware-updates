// Home Assistant's sidebar entry for the add-on run without a Supervisor.
//
// Home Assistant loads this module as a custom panel and gives it the signed-in
// viewer's connection. The panel frames the add-on's page, served on the
// add-on's own port of the host Home Assistant was opened on, and hands the
// page what ingress would have given it (see host.ts). The add-on writes the
// port in when it puts this file where Home Assistant serves it.
//
// A page opened over https may not frame plain http. Over https the panel frames
// the page's https address instead, a reverse proxy in front of the port, named
// in the panel entry's config as https_url.

import { mdiLockOutline } from "@mdi/js";
import { hero as de } from "../../translations/ui/de.json";
import { hero as en } from "../../translations/ui/en.json";
import { hero as es } from "../../translations/ui/es.json";
import { hero as fr } from "../../translations/ui/fr.json";
import { HANDOFF, READY, type HandOver, type HassLike, languageOf } from "./handoff";
import { pick } from "./i18n";

const PORT = "__FIRMWARE_UPDATES_PORT__";

// The panel cannot ask the add-on for words when the browser refuses to reach
// it, so it carries the one it needs then.
const PLAIN_HTTP: Record<string, string> = {
  de: de.plain_http,
  en: en.plain_http,
  es: es.plain_http,
  fr: fr.plain_http,
};

interface Hass extends HassLike {
  auth: { data: { access_token: string } };
}

/** The panel entry as Home Assistant hands it over; its config is the entry's. */
interface Panel {
  config?: { https_url?: string } | null;
}

class FirmwareUpdatesPanel extends HTMLElement {
  private frame?: HTMLIFrameElement;
  private menu?: HTMLElement & { hass?: Hass; narrow?: boolean };
  private current?: Hass;
  private sent = "";
  private entry?: Panel;
  private built = false;
  /** Origin of the framed page, the only one the hand-over goes to. */
  private pageOrigin = "";

  /**
   * The page's address: plain http on the host the viewer reached Home Assistant
   * on, or over https the entry's https_url (null without one).
   */
  private get page(): string | null {
    if (location.protocol !== "https:") return `http://${location.hostname}:${PORT}/`;
    return this.entry?.config?.https_url ?? null;
  }

  set panel(panel: Panel) {
    this.entry = panel;
    this.build();
  }

  set hass(hass: Hass) {
    this.current = hass;
    if (this.menu) this.menu.hass = hass;
    this.handOver();
  }

  /** Narrow screens hide the sidebar; its menu button then sits on top, as for ingress. */
  set narrow(narrow: boolean) {
    this.toggleAttribute("narrow", narrow);
    if (this.menu) this.menu.narrow = narrow;
  }

  connectedCallback(): void {
    window.addEventListener("message", this.onMessage);
    this.build();
  }

  private build(): void {
    // The panel entry, which may name the page's address, can arrive after the element is attached
    if (this.built || !this.isConnected || !this.entry) return;
    this.built = true;
    const style = document.createElement("style");
    style.textContent = `
      firmware-updates-panel { display: flex; flex-direction: column; height: 100vh; height: 100dvh; }
      firmware-updates-panel .toolbar { display: none; align-items: center; gap: 12px;
        height: var(--header-height, 56px); padding: 0 12px; box-sizing: border-box;
        background: var(--app-header-background-color); color: var(--app-header-text-color);
        font-size: 20px; }
      firmware-updates-panel[narrow] .toolbar { display: flex; }
      firmware-updates-panel iframe { flex: 1; border: 0; width: 100%; display: block; }
      firmware-updates-panel .state { align-self: flex-start; display: inline-flex;
        align-items: center; gap: 6px; margin: 16px; padding: 4px 10px; border-radius: 999px;
        font-size: 13px; font-weight: 600; color: var(--secondary-text-color);
        background: var(--secondary-background-color); }
      firmware-updates-panel .state svg { width: 16px; height: 16px; fill: currentColor; }
    `;
    const toolbar = document.createElement("div");
    toolbar.className = "toolbar";
    this.menu = document.createElement("ha-menu-button");
    this.menu.hass = this.current;
    this.menu.narrow = this.hasAttribute("narrow");
    const title = document.createElement("div");
    title.textContent = "Firmware Updates";
    toolbar.append(this.menu, title);
    const page = this.page;
    if (!page) {
      // A page opened over https may not frame plain http: the browser would
      // show an empty frame and say why only in its console.
      console.error("Firmware Updates: no https_url in the panel config; Home Assistant is on https.");
      this.replaceChildren(style, toolbar, this.plainHttp());
      return;
    }
    const frame = document.createElement("iframe");
    frame.src = page;
    frame.title = "Firmware Updates";
    this.frame = frame;
    this.pageOrigin = new URL(page).origin;
    this.replaceChildren(style, toolbar, frame);
  }

  private plainHttp(): HTMLElement {
    const state = document.createElement("div");
    state.className = "state";
    const language = languageOf(this.current);
    const text = PLAIN_HTTP[pick(language ? [language] : [...navigator.languages], Object.keys(PLAIN_HTTP))];
    state.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${mdiLockOutline}"></path></svg>`;
    state.append(text);
    return state;
  }

  disconnectedCallback(): void {
    window.removeEventListener("message", this.onMessage);
  }

  private onMessage = (event: MessageEvent): void => {
    const data = event.data as { type?: string } | null;
    if (event.source !== this.frame?.contentWindow || data?.type !== READY) return;
    this.sent = "";
    this.handOver();
  };

  /** Hand the page the viewer as Home Assistant has them now, when that changed. */
  private handOver(): void {
    const target = this.frame?.contentWindow;
    const hass = this.current;
    if (!target || !hass) return;
    const handOver: HandOver = {
      token: hass.auth.data.access_token,
      language: languageOf(hass),
      dark: hass.themes?.darkMode,
      origin: location.origin,
    };
    // Home Assistant sets hass on every state change; most change nothing here.
    const key = JSON.stringify(handOver);
    if (key === this.sent) return;
    this.sent = key;
    target.postMessage({ type: HANDOFF, ...handOver }, this.pageOrigin);
  }
}

customElements.define("firmware-updates-panel", FirmwareUpdatesPanel);
