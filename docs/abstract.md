# Abstract: Firmware Updates add-on

This is the brief to start from. Nothing is built yet: the repository holds
only the scaffolding inherited from the maintainer's other add-on repositories
(tooling, CI, release flow, conventions). Read it, then [CLAUDE.md](../CLAUDE.md).

## The problem

Home Assistant shows a firmware update for every Zigbee (Zigbee2MQTT) and
Matter device as an `update.*` entity, but nobody installs them. Clicking
through dozens of devices by hand does not happen, and the obvious automations
do not work:

- **Zigbee2MQTT's own scheduling does not help.** A scheduled update waits until
  the device asks for firmware itself. Mains-powered devices such as lights
  never ask, so their scheduled update waits forever.
- **Starting many updates at once breaks the network.** Firing `update.install`
  for every device lets several OTA transfers run in parallel. Some coordinators
  (EmberZNet adapters, for example) cannot handle the load: the adapter
  disconnects, Zigbee2MQTT restarts, and every running transfer is lost. A run
  of a few dozen updates can end with only a handful done.
- **A Zigbee2MQTT restart aborts all running transfers.** Anything that starts
  updates has to notice this and start them again later.
- **Matter updates need a different path.** The Matter integration exposes
  `update.*` entities as well, but installing one can fail with "not ready"
  when Home Assistant's cached view of the device is stale. Re-interviewing
  the node refreshes it. Battery-powered Thread devices sleep most of the
  time, so an update reaches them slowly or only when they wake.

Today a maintainer has to watch a script on a workstation for hours. That is
the job this add-on takes over.

## The goal

An add-on that keeps Zigbee and Matter device firmware up to date on its own:

1. **Find** every pending firmware update for Zigbee2MQTT and Matter devices
   (via Home Assistant's `update` entities; the integration behind each entity
   tells which protocol it belongs to).
2. **Install** them one after another, never overloading a network: a
   per-protocol limit on concurrent updates, default 1.
3. **Survive interruptions:** a coordinator reset, a Zigbee2MQTT or Matter
   Server restart, an add-on or Home Assistant restart. An interrupted update
   goes back into the queue and is retried later, with a limit and backoff.
4. **Handle Matter's quirks:** when an update is reported as not ready, refresh
   the device (interview) and try again instead of failing.
5. **Show what happens** in an ingress page: what is pending, what is running
   with progress, what was done, and what failed, in everyday words (see
   "Words for users" in CLAUDE.md). Technical detail goes behind "Details".
6. **Let the user steer:** start or pause the queue, update one device now, and
   exclude a device.

## Decisions by the maintainer

These shape behaviour; they are the maintainer's, and they are settled:

- **When updates run is an option.** Either only inside a time window or at
  any time. Default: a window, 01:00-06:00. An update still running when the
  window closes is finished; the next one starts in the next window.
- **Whether a device in use is updated is an option.** Either wait until it is
  off (it goes back into the queue and is tried again later) or update it
  anyway. Default: wait.
- **No notifications.** The add-on tells nobody outside its own page; the
  ingress page shows everything.
- **Concurrency is an option per protocol.** Default: 1 for Zigbee and 1 for
  Matter. The parallel-load failure above was seen with 3 concurrent Zigbee
  updates.

## Technical starting points

- The add-on talks to Home Assistant through the Supervisor
  (`homeassistant_api: true`): REST and WebSocket with `SUPERVISOR_TOKEN`.
  `update.install` starts an update; the entity's `in_progress` and
  `update_percentage` attributes report progress.
- Zigbee2MQTT state is also available over MQTT (`zigbee2mqtt/bridge/state`,
  `zigbee2mqtt/bridge/response/device/ota_update/update`). Use it to detect a
  restart or a failed transfer faster than the entity can.
- Matter: the integration's WebSocket commands include an interview of a node.
  Never remove, re-commission or otherwise change a device beyond what an
  update needs.
- Keep queue and history state in `/data` so a restart resumes where it
  stopped.

## Inherited scaffolding to adapt

The tooling was copied from another add-on and renamed. These parts still
carry its subject and need adapting once there is code:

- `.github/ISSUE_TEMPLATE/bug_report.yml`: the setup options list border
  routers; replace them with Zigbee coordinator / Matter setup options.
- `.github/PULL_REQUEST_TEMPLATE.md`: the testing hint mentions border routers.
- `scripts/check_translations.py`: the key prefixes and the `kinds.py` path
  belong to the old add-on.
- `CONTRIBUTING.md`, `deploy.sh`, `.github/workflows/quality.yml`: they assume
  an add-on directory `firmware_updates/` with a frontend under
  `firmware_updates/frontend`. Create that structure or adapt them.
- The add-on itself (`firmware_updates/config.yaml`, `build.yaml`,
  `Dockerfile`, `run.sh`, app package, translations, CHANGELOG) does not exist
  yet.
