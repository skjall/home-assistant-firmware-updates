// Turns what the add-on reports - reason and outcome keys, versions and
// times - into the words the page shows. Nothing here decides anything: why a
// device waits, and which updates share a reason, comes from the add-on.

import type { Group, Protocol, Queue } from "./api";
import { daytime, has, t, upcoming } from "./i18n";

/** "1.0 → 1.1"; an unknown version is a dash. */
export function versions(from: string | null, to: string | null): string {
  return `${from ?? "–"} → ${to ?? "–"}`;
}

export function network(protocol: Protocol): string {
  return t(`network.${protocol}`);
}

/** The head of a group: its reason, with the moment all of it starts where it shares one. */
export function groupLabel(group: Group): string {
  const key = `wait.${group.reason}`;
  return group.at && has(`${key}.at`)
    ? t(`${key}.at`, { time: upcoming(group.at) })
    : t(`${key}.status`);
}

/** What to do about a group, for the reasons only a person can clear. */
export function groupHint(group: Group): string | undefined {
  const key = `wait.${group.reason}.fix`;
  return has(key)
    ? t(key, { network: group.network ? network(group.network) : null })
    : undefined;
}

/** The numbers at the top, in parts: "4 active", "54 in the queue", "Window 01:00–06:00". */
export function summary(queue: Queue): string[] {
  const running = queue.running.length;
  const waiting = queue.waiting.reduce((sum, group) => sum + group.devices.length, 0);
  const { schedule } = queue;
  return [
    queue.connected ? "" : t("hero.connecting"),
    running ? t("hero.running", { count: running }) : "",
    waiting ? t("hero.waiting", { count: waiting }) : "",
    queue.connected && !running && !waiting ? t("hero.up_to_date") : "",
    schedule.mode === "always"
      ? t("hero.always")
      : t("hero.window", { start: daytime(schedule.start), end: daytime(schedule.end) }),
  ].filter(Boolean);
}
