# Changelog

## [0.4.1](https://github.com/skjall/home-assistant-firmware-updates/compare/v0.4.0...v0.4.1) (2026-12-22)


### Bug Fixes

* a device whose power is not known yet counts as in use ([c3c329b](https://github.com/skjall/home-assistant-firmware-updates/commit/c3c329b6e17817629cb7aed4e3f76290d51565a0))
* a device whose power is not known yet counts as in use ([10334b4](https://github.com/skjall/home-assistant-firmware-updates/commit/10334b4f22f21bb87f0cbea3e6c062a26b55b535))

## [0.4.0](https://github.com/skjall/home-assistant-firmware-updates/compare/v0.3.1...v0.4.0) (2026-12-21)


### Features

* the sidebar panel works in a Home Assistant opened over https ([db4e8ab](https://github.com/skjall/home-assistant-firmware-updates/commit/db4e8ab8fda3f4e677030e8b665174a391ebfdcc))
* the sidebar panel works in a Home Assistant opened over https ([65a3ca5](https://github.com/skjall/home-assistant-firmware-updates/commit/65a3ca55f5af5ad983a27e8b8c18e1e3a770065a))

## [0.3.1](https://github.com/skjall/home-assistant-firmware-updates/compare/v0.3.0...v0.3.1) (2026-12-21)


### Bug Fixes

* the sidebar panel fills the height of Home Assistant ([e959c44](https://github.com/skjall/home-assistant-firmware-updates/commit/e959c444835fdda212d394b3f0537c8f8c9a4ff0))
* the sidebar panel fills the height of Home Assistant ([50373c3](https://github.com/skjall/home-assistant-firmware-updates/commit/50373c3936f506c3e350aa98392040192c8a2ac2))

## [0.3.0](https://github.com/skjall/home-assistant-firmware-updates/compare/v0.2.1...v0.3.0) (2026-12-19)


### Features

* hear Zigbee2MQTT from the broker when MQTT_URL is set ([f552459](https://github.com/skjall/home-assistant-firmware-updates/commit/f552459e4f878f8eb1bd723692b84ea0bc326a0f))
* run without a Supervisor, next to Home Assistant Container ([1fc4fc1](https://github.com/skjall/home-assistant-firmware-updates/commit/1fc4fc155d755b7352f1ef87beac00e19c4098d8))
* run without a Supervisor, next to Home Assistant Container ([7f05ca0](https://github.com/skjall/home-assistant-firmware-updates/commit/7f05ca06995fb05b1f2b64441deda64197b3996f))


### Bug Fixes

* the image build sees the translations the panel bundles ([ee0242f](https://github.com/skjall/home-assistant-firmware-updates/commit/ee0242fff8e1dc66eb5ae80f82be0fb51ab2f5e0))
* the signed-out chip fits a phone ([4b7bde2](https://github.com/skjall/home-assistant-firmware-updates/commit/4b7bde27fcec05f6498a6e35e460f75926cc2ab7))

## [0.2.1](https://github.com/skjall/home-assistant-firmware-updates/compare/v0.2.0...v0.2.1) (2026-12-14)


### Bug Fixes

* follow saved options without a restart and keep a renamed device's place ([779b95f](https://github.com/skjall/home-assistant-firmware-updates/commit/779b95ffbd6c4cfc6099eff6d6bdb33711999994))

## [0.2.0](https://github.com/skjall/home-assistant-firmware-updates/compare/v0.1.0...v0.2.0) (2026-11-30)


### Features

* **page:** say in each row why it waits, with its values ([5ab388f](https://github.com/skjall/home-assistant-firmware-updates/commit/5ab388f67023d3e3a779ec5abd62f10efa44b7ba))
* **page:** say in each row why it waits, with its values ([03a3b68](https://github.com/skjall/home-assistant-firmware-updates/commit/03a3b68aa22d6edbbbdf1dcfd11b1e0dddb6c64c))


### Bug Fixes

* **deploy:** take a new version instead of rebuilding the old one ([3174c12](https://github.com/skjall/home-assistant-firmware-updates/commit/3174c12c56da9a2d8c5127d8d2d46a2558659b72))
* **deploy:** take a new version instead of rebuilding the old one ([f38875e](https://github.com/skjall/home-assistant-firmware-updates/commit/f38875eb912e810a50ff19101b890bbc0a042d93))
* **page:** say the paused hint is how to update right away ([5eaa862](https://github.com/skjall/home-assistant-firmware-updates/commit/5eaa862fe5d88bb394ea20053296d23e3ddf38bd))

## 0.1.0 (2026-11-29)


### Features

* decide by the load whether a plug is in use ([43c47ca](https://github.com/skjall/home-assistant-firmware-updates/commit/43c47caf0a5531d6b7323c0697671cdd68cad45c))
* decide by the load whether a plug is in use ([f84c199](https://github.com/skjall/home-assistant-firmware-updates/commit/f84c1993fb09ae75ea96f52a91b29b986de42d30))
* install pending Zigbee and Matter firmware updates in a queue ([8d0332e](https://github.com/skjall/home-assistant-firmware-updates/commit/8d0332e6e1ca10df730897e4b3dee31392f6cf84))
* settle Zigbee updates from Zigbee2MQTT's own answers ([dab3da4](https://github.com/skjall/home-assistant-firmware-updates/commit/dab3da4bc9c17183c8bf21952827e88f02941580))
* show the queue on an ingress page in everyday words ([9df336b](https://github.com/skjall/home-assistant-firmware-updates/commit/9df336b3c9589ba1569b1cd93df17a8faa270fa8))


### Bug Fixes

* keep the slot of a transfer that stops reporting for a moment ([341d4f7](https://github.com/skjall/home-assistant-firmware-updates/commit/341d4f762fa3620ffff54c7f367695ba806e9039))
* leave the ingress port to the Supervisor's default ([26ca7e4](https://github.com/skjall/home-assistant-firmware-updates/commit/26ca7e4dd48e8f92dd0970bd0577d467fc719bd2))
* never restart a device in use because it measures its power ([6fa4e53](https://github.com/skjall/home-assistant-firmware-updates/commit/6fa4e53657566306bdfc9dc2f205431124051c82))
* say the paused hint is the way to update sooner ([1239af3](https://github.com/skjall/home-assistant-firmware-updates/commit/1239af310bac087a32a8294ec9ad192872f83fb9))
* say what rows share once, as the head of their group ([2010d36](https://github.com/skjall/home-assistant-firmware-updates/commit/2010d36e8c323b583961d40d39ed81078176390b))
