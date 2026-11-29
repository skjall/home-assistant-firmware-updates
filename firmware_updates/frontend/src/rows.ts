// What each row of the page holds, built from what the add-on reports. The
// rows carry meaning only; how a state looks is the components' business.

import type { Happened, Outcome, Protocol, Reason, Running, Schedule, Waiting } from "./api";
import { past, t } from "./i18n";
import { historyWords, runningWords, since, versions, waitingWords, type Said } from "./words";

/** Which state a row shows: running, a wait for a reason, or how one ended. */
export type State = "running" | `wait.${Reason}` | `outcome.${Outcome}`;

/** One line of the technical detail: what it is, and its raw value. */
export type Detail = [label: string, value: string | number | null | undefined];

export interface Row {
  state: State;
  name: string;
  deviceId: string | null;
  protocol?: Protocol;
  said: Said;
  /** A time to show with the state. */
  when?: string;
  /** Percent done; null while running without a number; absent when not running. */
  progress?: number | null;
  details: Detail[];
}

export function runningRow(item: Running): Row {
  return {
    state: "running",
    name: item.name,
    deviceId: item.device_id,
    protocol: item.protocol,
    said: runningWords(item),
    when: since(item),
    progress: item.progress,
    details: [
      [t("details.entity"), item.entity_id],
      [t("details.versions"), versions(item.installed, item.latest)],
      [t("details.progress"), item.progress],
      [t("details.attempt"), item.attempt],
    ],
  };
}

export function waitingRow(item: Waiting, schedule: Schedule): Row {
  return {
    state: `wait.${item.reason}`,
    name: item.name,
    deviceId: item.device_id,
    protocol: item.protocol,
    said: waitingWords(item, schedule),
    details: [
      [t("details.entity"), item.entity_id],
      [t("details.versions"), versions(item.installed, item.latest)],
      [t("details.attempts"), item.attempts || null],
      [t("details.reason"), item.reason],
    ],
  };
}

export function historyRow(item: Happened): Row {
  return {
    state: `outcome.${item.outcome}`,
    name: item.name,
    deviceId: item.device_id,
    said: historyWords(item),
    when: past(item.at),
    details: [
      [t("details.entity"), item.entity_id],
      [t("details.versions"), versions(item.installed, item.target)],
      [t("details.attempt"), item.attempt || null],
      [t("details.message"), item.detail],
    ],
  };
}
