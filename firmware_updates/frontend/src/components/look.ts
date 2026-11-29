// How each state looks: its symbol and its tone. A row and the head of a
// group show the same state the same way.

import {
  mdiAccountClockOutline,
  mdiCheckCircleOutline,
  mdiClockTimeEightOutline,
  mdiCloseCircleOutline,
  mdiHandBackLeftOutline,
  mdiLanPending,
  mdiLinkVariantOff,
  mdiPauseCircleOutline,
  mdiPlayCircleOutline,
  mdiProgressDownload,
  mdiRestart,
  mdiSignalOff,
  mdiTimerSandEmpty,
} from "@mdi/js";

import type { State } from "../rows";
import type { Tone } from "../theme";

export const LOOK: Record<State, [symbol: string, tone: Tone]> = {
  running: [mdiProgressDownload, "active"],
  "wait.starts": [mdiPlayCircleOutline, "active"],
  "wait.outside_window": [mdiClockTimeEightOutline, "waiting"],
  "wait.in_use": [mdiAccountClockOutline, "waiting"],
  "wait.network_busy": [mdiLanPending, "waiting"],
  "wait.retry": [mdiRestart, "warning"],
  "wait.gave_up": [mdiTimerSandEmpty, "problem"],
  "wait.unavailable": [mdiSignalOff, "waiting"],
  "wait.disabled": [mdiPauseCircleOutline, "waiting"],
  "outcome.done": [mdiCheckCircleOutline, "done"],
  "outcome.interrupted": [mdiLinkVariantOff, "warning"],
  "outcome.did_not_start": [mdiCloseCircleOutline, "warning"],
  "outcome.refused": [mdiHandBackLeftOutline, "warning"],
  "outcome.gave_up": [mdiTimerSandEmpty, "problem"],
};
