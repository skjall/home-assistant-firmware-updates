# Firmware Updates

Home Assistant tells you when a Zigbee or Matter device has new firmware, but
installing it is up to you, one device at a time, and an update that is
interrupted is simply gone. This add-on does it for you: it finds every
offered update and installs them one after another, at night, and tries again
when one did not finish.

It works with:

- **Zigbee devices through Zigbee2MQTT**, which offers each device's update in
  Home Assistant;
- **Matter devices**, through Home Assistant's Matter integration.

Nothing else on a device is changed. If a Matter device says it is not ready
for an update, the add-on asks Home Assistant to read the device again, as
you could from the device page, and then tries once more.

## What happens to an update

1. When Home Assistant offers new firmware for a device, the device joins the
   queue. Devices that waited longest go first.
2. Inside the time window, the next device starts as soon as its network has
   room (see the options below). An update that has begun is always finished,
   even after the window ends.
3. If the device is in use, it waits without losing its turn. A device that
   measures its power is in use above the load set below, and free again
   after 15 minutes at or below it, so a pause in a washing programme does
   not count as the end: a plug feeding a running washing machine waits, one
   in standby does not. A device whose power is not known yet, such as a plug
   that has just come back, counts as in use until it has stayed at or below
   the load for those 15 minutes. Lights, blinds and speakers are in use while
   on, moving or playing.
4. If an update does not finish, the device is tried again later: after 15
   minutes, then after 1, 4 and 16 hours. After five attempts it stops and
   waits until its manufacturer offers newer firmware.
5. If Zigbee2MQTT, the Matter Server or Home Assistant restarts while an
   update runs, the add-on follows the device until it reports back; an
   update that was lost is tried again later, like any other that did not
   finish. Every other device keeps its place and its attempts.

An update you start yourself in Home Assistant counts as well: while it runs,
the add-on starts nothing else on that network.

## The page

Open **Firmware Updates** in the sidebar. The top line counts what is active
and what is queued, and names the time window.

- **Active**: the updates running now, with progress where the device
  reports it, since when, and whether it was started by hand.
- **Queue**: every update still to come, grouped by why it waits: limit 0,
  given up (paused until new firmware), not reachable, next try, outside
  the time window, in use, network busy. Each group says once what all its
  devices share: the reason, how many devices it holds, the time window,
  how many updates run on a busy network. Where only you can clear the
  reason, the group says what to do. A device that waits for several
  reasons is listed under the one that decides when it can start.
- **History**: the recent attempts with their result.

Each row shows the device, its network, the version change and its own
facts: the power it draws and the limit, how long it has been below the
limit and when it is free, which state shows it in use (light on, cover
moving, playing), its place on a busy network, the attempt and how the last
one ended with what Zigbee2MQTT or Home Assistant said, since when it is
not reachable. The page only shows; it changes nothing.

## Options

| Option | Default | What it does |
| --- | --- | --- |
| When to update | `window` | `window` starts updates only between the start and end time; `always` starts them as soon as they are offered. |
| Start time | `01:00` | From when updates may start. |
| End time | `06:00` | After when no new update starts. Earlier than the start time means a window across midnight; the same as the start means the whole day. |
| Devices in use | `wait` | `wait` postpones the update of a device that is in use; `update` does not wait. |
| Load for in use (W) | `5` | Above this power draw a device that measures its power counts as in use. 0: any load. |
| Zigbee updates at once | `1` | How many Zigbee devices update at the same time. Every update slows the whole Zigbee network, so 1 is the safe choice; 0 updates no Zigbee device. |
| Matter updates at once | `1` | The same for Matter devices. |

## What it remembers

The queue, the attempts and the recent history are kept in the add-on's own
storage, so a restart of the add-on or of Home Assistant carries on where it
stopped. They are part of the add-on's backup.
