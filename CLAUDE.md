# Working in this repository

Read [docs/abstract.md](docs/abstract.md) (what this add-on is for) and
[CONTRIBUTING.md](CONTRIBUTING.md) first. The rules below are the ones that have gone wrong before.

## Language

**The conversation may be German. Everything in the repository is English.**
Code, comments, docstrings, log messages, error strings, documentation, commit
messages, PR titles and bodies. No exceptions.

The single exception is the translation files. User-facing words are never
hard-coded: they live in `firmware_updates/translations/ui/{de,en,es,fr}.json`
(the add-on UI) and `firmware_updates/translations/{de,en,es,fr}.yaml` (the add-on
options). Every key exists in all four languages; `scripts/check_translations.py`
refuses a commit otherwise.

## No data from a real installation

Nothing from anyone's real Home Assistant goes into the repository: no device
or person names, room names, IP addresses, host names, Thread extended
addresses, IEEE addresses, node IDs, entity IDs, firmware file names of a
real device or timestamps of a real incident. Not
in code, comments, docs, tests, fixtures or commit messages.

Examples and fixtures are invented: `Living Room Plug`, `fd00:db8::/64`,
`192.0.2.10`, `0x1234`. When a finding from a live analysis turns into code,
abstract the pattern and replace every concrete value.

## Comments explain why, not what happened

A comment says why the code does what it does, in terms of how Zigbee, Matter
or Home Assistant behave: "A coordinator reset aborts every running OTA
transfer, so an interrupted update goes back into the queue." It never tells
the story of the incident that led to it.

## Words for users

A status is read by someone who has never heard of OTA, an image block or a
coordinator. The UI says what happened, what it means for them and what
to do, in everyday words. Technical detail is available behind "Details", never
in the headline. "OTA failed: TIMEOUT at block 412" is not an explanation;
"The light stopped answering during the update; it will be tried again
tonight" is, followed by what to try if it keeps failing.

## Before you commit

- The pre-commit hooks run the gates of the standards document below, ruff and
  `scripts/check_translations.py`.
- A UI change is not done until it has been looked at in a browser: light and
  dark, 390 px and 1440 px. Screenshots, not reasoning.
- Commits follow Conventional Commits; the `ha-commit-message` gate is the
  commit-msg hook.

## Deploying for a test

`./deploy.sh` copies the working tree into the running add-on container on the
test host and restarts it. Configure it in `.env` (template: `.env.example`).
It is a test deploy only: a rebuild of the add-on replaces it.

## Never

- Never change a device beyond what installing its update needs. Starting an
  update and, for Matter, re-interviewing a node are allowed; removing,
  re-pairing, re-commissioning or reconfiguring a device is not.
- Never start more concurrent updates than the configured limit, not even to
  "catch up".
- Never push or open a PR without the maintainer's explicit go.

## Development standards

@docs/ha-integration-standards.md
