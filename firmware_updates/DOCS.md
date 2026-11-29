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
3. If the device is in use - a light is on, a blind is moving, a speaker is
   playing - it waits, without losing its turn.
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

Open **Firmware Updates** in the sidebar to see what the add-on is doing:

- **Updating now**: the devices being updated, with how far each one is
  where the device tells.
- **Waiting**: every device with an update still to come, in the order of
  its turn, and what it waits for: the time window, its turn on the network,
  a device in use, the next try after one that did not finish, newer
  firmware, a device Home Assistant cannot reach, or a network set to 0
  updates at once.
- **What happened**: the recent updates, done or not, and whether the add-on
  tries again by itself.

The page only shows; it changes nothing. What Zigbee2MQTT or Home Assistant
said about a failed update is under **Details**.

## Options

| Option | Default | What it does |
| --- | --- | --- |
| When to update | `window` | `window` starts updates only between the start and end time; `always` starts them as soon as they are offered. |
| Start time | `01:00` | From when updates may start. |
| End time | `06:00` | After when no new update starts. Earlier than the start time means a window across midnight; the same as the start means the whole day. |
| Devices in use | `wait` | `wait` postpones the update of a device that is in use; `update` does not wait. |
| Zigbee updates at once | `1` | How many Zigbee devices update at the same time. Every update slows the whole Zigbee network, so 1 is the safe choice; 0 updates no Zigbee device. |
| Matter updates at once | `1` | The same for Matter devices. |

## What it remembers

The queue, the attempts and the recent history are kept in the add-on's own
storage, so a restart of the add-on or of Home Assistant carries on where it
stopped. They are part of the add-on's backup.
