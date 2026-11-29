// Talks to the add-on. Every URL is relative: behind ingress the page lives
// under a per-session path prefix that the page cannot know in advance.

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
  attempt: number | null;
  /** Started in Home Assistant rather than by the add-on. */
  by_hand: boolean;
}

export interface Waiting extends Device {
  installed: string | null;
  latest: string | null;
  reason: Reason;
  /** The earliest moment it may start, where that is known. */
  at: string | null;
  attempts: number;
}

/** The waiting updates that share a reason, in the order the add-on weighs them. */
export interface Group {
  reason: Reason;
  /** The network a network-wide reason is about; null for the others. */
  network: Protocol | null;
  /** The moment every update in the group may start, where they share one. */
  at: string | null;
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
  attempt: number;
  /** What Home Assistant or the bridge said, for "Details" only. */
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

async function get<T>(path: string): Promise<T> {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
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
