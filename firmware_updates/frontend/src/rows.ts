// What each row of the page holds, built from what the add-on reports. The
// rows carry meaning only; how a state looks is the components' business.
//
// A row carries only what is true of it alone. The reason a group waits is
// said once at the group's head, so its rows leave it out and name only
// their own facts: the load, the state, the place, the last failure. A
// running row keeps its symbol: its section has no head, and the symbol
// takes the tone its progress bar shows.

import type {
  Cause,
  Failure,
  Group,
  Happened,
  Outcome,
  Protocol,
  Reason,
  Running,
  Schedule,
} from "./api";
import { past, t, time, upcoming } from "./i18n";
import { groupHint, groupLabel, versions } from "./words";

/** Which state a row or group shows: running, a wait for a reason, or how one ended. */
export type State = "running" | `wait.${Reason}` | `outcome.${Outcome}`;

/** One fact of a row's cause; a long one, such as a bridge's message, may be cut short. */
export interface Fact {
  text: string;
  long?: boolean;
}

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
  /** Why it waits or what went wrong, with the values; empty where the head says all. */
  cause: Fact[];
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
    cause: item.by_hand ? [{ text: t("running.by_hand") }] : [],
  };
}

export function groupHead(group: Group, schedule: Schedule): Head {
  return {
    state: `wait.${group.reason}`,
    label: groupLabel(group, schedule),
    hint: groupHint(group),
  };
}

/** "abgebrochen 14:32: <message>"; without a message, how it ended. */
function failed(last: Failure): Fact {
  const text = t("cause.failed", {
    outcome: t(`cause.outcome.${last.outcome}`),
    time: past(last.at),
  });
  return last.detail
    ? { text: t("cause.said", { text, detail: last.detail }), long: true }
    : { text };
}

/** "zuletzt 14:32: <message>"; without a message, how it ended. */
function lastly(last: Failure): Fact {
  return {
    text: t("cause.said", {
      text: t("cause.last", { time: past(last.at) }),
      detail: last.detail ?? t(`cause.outcome.${last.outcome}`),
    }),
    long: Boolean(last.detail),
  };
}

/** The facts of one cause, in words, with the language's numbers. */
function facts(cause: Cause | null): Fact[] {
  if (!cause) return [];
  switch (cause.kind) {
    case "load":
      return [{ text: t("cause.load", { watts: cause.watts, limit: cause.limit }) }];
    case "quiet":
      return [
        {
          text: t("cause.quiet", {
            limit: cause.limit,
            below: Math.floor(cause.below_for_s / 60),
          }),
        },
        { text: t("cause.free_in", { minutes: Math.max(1, Math.ceil(cause.free_in_s / 60)) }) },
      ];
    case "state":
      return [{ text: t(`cause.state.${cause.domain}.${cause.state}`) }];
    case "place":
      return [{ text: t("cause.place", { place: cause.place }) }];
    case "retry":
      return [
        { text: t("cause.attempt", { attempt: cause.attempt, of: cause.of }) },
        ...(cause.last ? [failed(cause.last)] : []),
      ];
    case "gave_up":
      return [
        { text: t("cause.attempts", { count: cause.attempts }) },
        ...(cause.last ? [lastly(cause.last)] : []),
      ];
    case "away":
      return cause.since ? [{ text: t("cause.away", { time: past(cause.since) }) }] : [];
  }
}

/** The rows of a group; what the head already says - a time, a network - is not repeated. */
export function groupRows(group: Group): Row[] {
  return group.devices.map((item) => ({
    name: item.name,
    deviceId: item.device_id,
    protocol: group.network ? undefined : item.protocol,
    versions: versions(item.installed, item.latest),
    cause: [
      ...facts(item.cause),
      ...(!group.at && item.at ? [{ text: t("cause.next", { time: upcoming(item.at) }) }] : []),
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
    cause: item.detail ? [{ text: item.detail, long: true }] : [],
  };
}
