// Home Assistant's sidebar entry for the add-on run without a Supervisor.
//
// Home Assistant loads this module as a custom panel and gives it the signed-in
// viewer's connection. The panel frames the add-on's page, served on the
// add-on's own port of the host Home Assistant was opened on, and hands the
// page what ingress would have given it (see host.ts). The add-on writes the
// port in when it puts this file where Home Assistant serves it.

import { HANDOFF, READY, type HandOver } from "./handoff";

const PORT = "__FIRMWARE_UPDATES_PORT__";

interface Hass {
  auth: { data: { access_token: string } };
  language?: string;
  locale?: { language?: string };
  themes?: { darkMode?: boolean };
}

class FirmwareUpdatesPanel extends HTMLElement {
  private frame?: HTMLIFrameElement;
  private menu?: HTMLElement & { hass?: Hass; narrow?: boolean };
  private current?: Hass;
  private sent = "";
  // The add-on serves plain http, on the host the viewer reached Home Assistant on.
  private readonly page = `http://${location.hostname}:${PORT}/`;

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
    if (this.frame) return;
    if (location.protocol === "https:") {
      console.error(
        `Firmware Updates: ${this.page} is plain http, which a Home Assistant opened over https may not show.`,
      );
    }
    const style = document.createElement("style");
    style.textContent = `
      firmware-updates-panel { display: flex; flex-direction: column; height: 100%; }
      firmware-updates-panel .toolbar { display: none; align-items: center; gap: 12px;
        height: var(--header-height, 56px); padding: 0 12px; box-sizing: border-box;
        background: var(--app-header-background-color); color: var(--app-header-text-color);
        font-size: 20px; }
      firmware-updates-panel[narrow] .toolbar { display: flex; }
      firmware-updates-panel iframe { flex: 1; border: 0; width: 100%; display: block; }
    `;
    const toolbar = document.createElement("div");
    toolbar.className = "toolbar";
    this.menu = document.createElement("ha-menu-button");
    this.menu.hass = this.current;
    this.menu.narrow = this.hasAttribute("narrow");
    const title = document.createElement("div");
    title.textContent = "Firmware Updates";
    toolbar.append(this.menu, title);
    const frame = document.createElement("iframe");
    frame.src = this.page;
    frame.title = "Firmware Updates";
    this.frame = frame;
    this.replaceChildren(style, toolbar, frame);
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
      language: hass.locale?.language ?? hass.language,
      dark: hass.themes?.darkMode,
      origin: location.origin,
    };
    // Home Assistant sets hass on every state change; most change nothing here.
    const key = JSON.stringify(handOver);
    if (key === this.sent) return;
    this.sent = key;
    target.postMessage({ type: HANDOFF, ...handOver }, new URL(this.page).origin);
  }
}

customElements.define("firmware-updates-panel", FirmwareUpdatesPanel);
