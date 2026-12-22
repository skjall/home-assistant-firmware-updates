// Talks to the add-on. Every URL is relative: behind ingress the page lives
// under a per-session path prefix that the page cannot know in advance.

import { host } from "./host";

export type Protocol = "zigbee" | "matter";

/** Why a pending update starts now or what it waits for; decided by the add-on. */
export type Reason =
  | "starts"
  | "disabled"
  | "gave_up"
  | "unavailable"
  | "retry"
  | "outside_window"
  | "network_busy"
  | "in_use";

/** How one attempt ended. */
export type Outcome = "done" | "interrupted" | "did_not_start" | "refused" | "gave_up";

interface Device {
  entity_id: string;
  device_id: string | null;
  name: string;
  protocol: Protocol;
}

export interface Running extends Device {
  installed: string | null;
  latest: string | null;
  /** Percent, where the device tells; null while it cannot. */
  progress: number | null;
  since: string | null;
  /** Started in Home Assistant rather than by the add-on. */
  by_hand: boolean;
}

/** How an earlier attempt ended, and what was said about it. */
export interface Failure {
  outcome: Outcome;
  at: string;
  detail: string | null;
}

/** The facts behind a wait, with their values; decided by the add-on. */
export type Cause =
  /** Draws more than the limit right now. */
  | { kind: "load"; watts: number; limit: number }
  /** Measures its load, but has no reading yet: counts as above the limit. */
  | { kind: "load_unknown"; limit: number }
  /** At or below the limit, but not yet for long enough. */
  | { kind: "quiet"; below_for_s: number; free_in_s: number; limit: number }
  /** One of its entities is in a state of use: a light on, a cover moving. */
  | { kind: "state"; domain: string; state: string }
  /** Its place among the updates waiting for a slot on its network; 1 is next. */
  | { kind: "place"; place: number; running: number; limit: number }
  /** The attempt that comes next, of how many. */
  | { kind: "retry"; attempt: number; of: number; last: Failure | null }
  | { kind: "gave_up"; attempts: number; last: Failure | null }
  /** Since when Home Assistant cannot reach it. */
  | { kind: "away"; since: string | null };

export interface Waiting extends Device {
  installed: string | null;
  latest: string | null;
  reason: Reason;
  /** The earliest moment it may start, where that is known. */
  at: string | null;
  cause: Cause | null;
}

/** The waiting updates that share a reason, in the order the add-on weighs them. */
export interface Group {
  reason: Reason;
  /** The network a network-wide reason is about; null for the others. */
  network: Protocol | null;
  /** The moment every update in the group may start, where they share one. */
  at: string | null;
  /** For a busy network: how many updates run on it, of how many it may. */
  busy: { running: number; limit: number } | null;
  devices: Waiting[];
}

export interface Happened {
  entity_id: string;
  device_id: string | null;
  name: string;
  outcome: Outcome;
  at: string;
  installed: string | null;
  target: string | null;
  /** What Home Assistant or the bridge said about a failure. */
  detail: string | null;
}

export interface Schedule {
  mode: "window" | "always";
  start: string;
  end: string;
}

export interface Queue {
  now: string;
  /** Whether the add-on currently hears from Home Assistant. */
  connected: boolean;
  schedule: Schedule;
  running: Running[];
  waiting: Group[];
  history: Happened[];
  /** Version of the page the add-on serves now. */
  build?: string | null;
}

/** The version of this page, as the add-on named it when serving it. */
const BUILD = new URL(import.meta.url).searchParams.get("v");

/**
 * Reload once when the add-on serves a newer page than this one.
 *
 * An app that keeps the page open across an update of the add-on would go on
 * running the old code against the new API and translations.
 */
function reloadIfOutdated(served: string | null | undefined): void {
  if (!served || !BUILD || served === BUILD) return;
  try {
    if (sessionStorage.getItem("fu-reloaded-for") === served) return;
    sessionStorage.setItem("fu-reloaded-for", served);
  } catch {
    // Without storage a reload loop cannot be ruled out; better stay put.
    return;
  }
  location.reload();
}

/** The add-on answered that the viewer is not signed in to Home Assistant. */
export class SignedOut extends Error {}

async function get<T>(path: string): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  const token = host.token();
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(path, { headers });
  if (response.status === 401 || response.status === 403) throw new SignedOut(path);
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
  return (await response.json()) as T;
}

export const api = {
  queue: async () => {
    const queue = await get<Queue>("api/queue");
    reloadIfOutdated(queue.build);
    return queue;
  },
};
