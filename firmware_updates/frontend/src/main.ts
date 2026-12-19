// Entry point: pick language and theme, then show the page.
//
// Home Assistant tells the page the viewer's language and dark-mode choice
// (see host.ts). Opened on its own, the browser's preferences apply instead.

import { host, onHandOver, reachHost } from "./host";
import { loadLanguage } from "./i18n";
import "./components/fu-app";

function applyTheme(app: HTMLElement): void {
  const dark = host.dark() ?? window.matchMedia("(prefers-color-scheme: dark)").matches;
  app.setAttribute("theme", dark ? "dark" : "light");
  document.documentElement.dataset.theme = dark ? "dark" : "light";
}

async function start(): Promise<void> {
  await reachHost();
  const preferred = [host.language(), ...navigator.languages].filter(
    (code): code is string => Boolean(code),
  );
  try {
    await loadLanguage(preferred);
  } catch {
    // The page still works with the keys shown; better than an empty page.
  }
  const app = document.createElement("fu-app");
  applyTheme(app);
  window
    .matchMedia("(prefers-color-scheme: dark)")
    .addEventListener("change", () => applyTheme(app));
  onHandOver(() => applyTheme(app));
  // Home Assistant does not tell ingress pages about theme switches.
  window.setInterval(() => applyTheme(app), 5000);
  document.body.replaceChildren(app);
}

void start();
