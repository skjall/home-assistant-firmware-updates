// Turns what the add-on reports - reason and outcome keys, versions and
// times - into the words a row shows. Nothing here decides anything: why a
// device waits, and whether it is tried again, comes from the add-on.

import type { Happened, Protocol, Running, Schedule, Waiting } from "./api";
import { daytime, has, t, time, upcoming, type Params } from "./i18n";

/** What a row says: a short state, a sentence, and what to do where it helps. */
export interface Said {
  status: string;
  text: string;
  fix?: string;
}

/** A version as the user can read it; an unknown one is a dash. */
function version(value: string | null): string {
  return value ?? "–";
}

/** "1.0 → 1.1", for the technical detail. */
export function versions(from: string | null, to: string | null): string {
  return `${version(from)} → ${version(to)}`;
}

export function network(protocol: Protocol): string {
  return t(`network.${protocol}`);
}

function said(prefix: string, kind: string, params: Params, extra?: string): Said {
  const text = t(`${prefix}.${kind}.text`, params);
  return {
    status: t(`${prefix}.${kind}.status`, params),
    text: extra ? `${text} ${extra}` : text,
  };
}

export function runningWords(item: Running): Said {
  return {
    status: t("running.status"),
    text: [
      t("running.text", { from: version(item.installed), to: version(item.latest) }),
      item.by_hand ? t("running.by_hand") : "",
    ]
      .filter(Boolean)
      .join(" "),
  };
}

export function waitingWords(item: Waiting, schedule: Schedule): Said {
  const params = {
    time: item.at ? upcoming(item.at) : null,
    start: daytime(schedule.start),
    end: daytime(schedule.end),
    network: network(item.protocol),
    count: item.attempts,
  };
  // Only a wait says what to do: the history tells what happened, the
  // device's row in the queue what can be done about it now.
  const fix = `wait.${item.reason}.fix`;
  return { ...said("wait", item.reason, params), fix: has(fix) ? t(fix, params) : undefined };
}

export function historyWords(item: Happened): Said {
  return said(
    "outcome",
    item.outcome,
    {
      from: version(item.installed),
      to: version(item.target),
      count: item.attempt,
    },
    item.retried ? t("outcome.tried_again") : undefined,
  );
}

/** "since 02:13" for an update the add-on started. */
export function since(item: Running): string | undefined {
  return item.since ? t("running.since", { time: time(item.since) }) : undefined;
}
