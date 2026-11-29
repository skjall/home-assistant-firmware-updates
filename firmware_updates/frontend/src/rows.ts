// What each row of the page holds, built from what the add-on reports. The
// rows carry meaning only; how a state looks is the components' business.
//
// A row carries only what is true of it alone. The reason a group waits is
// said once at the group's head, so its rows leave it out. A running row
// keeps its symbol: its section has no head, and the symbol takes the tone
// its progress bar shows.

import type { Group, Happened, Outcome, Protocol, Reason, Running } from "./api";
import { past, t, time, upcoming } from "./i18n";
import { groupHint, groupLabel, versions } from "./words";

/** Which state a row or group shows: running, a wait for a reason, or how one ended. */
export type State = "running" | `wait.${Reason}` | `outcome.${Outcome}`;

/** One line of the technical detail: what it is, and its raw value. */
export type Detail = [label: string, value: string | number | null | undefined];

export interface Row {
  /** The row's own state, shown as its symbol; absent where its group shows it. */
  state?: State;
  /** The state in a word; absent where the section or group says it. */
  status?: string;
  name: string;
  deviceId: string | null;
  protocol?: Protocol;
  /** "1.0 → 1.1". */
  versions: string;
  /** A time that is this row's alone. */
  when?: string;
  /** Percent done; null while running without a number; absent when not running. */
  progress?: number | null;
  details: Detail[];
}

/** What a group of rows shares, said once above them. */
export interface Head {
  state: State;
  label: string;
  /** What a person has to do, where only a person can. */
  hint?: string;
}

export function runningRow(item: Running): Row {
  return {
    state: "running",
    name: item.name,
    deviceId: item.device_id,
    protocol: item.protocol,
    versions: versions(item.installed, item.latest),
    when: item.since ? t("running.since", { time: time(item.since) }) : undefined,
    progress: item.progress,
    details: [
      [t("details.entity"), item.entity_id],
      [t("details.attempt"), item.attempt],
      [t("details.started"), item.by_hand ? t("details.by_hand") : null],
    ],
  };
}

export function groupHead(group: Group): Head {
  return { state: `wait.${group.reason}`, label: groupLabel(group), hint: groupHint(group) };
}

/** The rows of a group; a time the head already says is not repeated. */
export function groupRows(group: Group): Row[] {
  return group.devices.map((item) => ({
    name: item.name,
    deviceId: item.device_id,
    protocol: item.protocol,
    versions: versions(item.installed, item.latest),
    when: !group.at && item.at ? upcoming(item.at) : undefined,
    details: [
      [t("details.entity"), item.entity_id],
      [t("details.attempts"), item.attempts || null],
      [t("details.reason"), item.reason],
    ],
  }));
}

export function historyRow(item: Happened): Row {
  return {
    state: `outcome.${item.outcome}`,
    status: t(`outcome.${item.outcome}.status`),
    name: item.name,
    deviceId: item.device_id,
    versions: versions(item.installed, item.target),
    when: past(item.at),
    details: [
      [t("details.entity"), item.entity_id],
      [t("details.attempt"), item.attempt || null],
      [t("details.message"), item.detail],
    ],
  };
}
