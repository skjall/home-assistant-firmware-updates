# Contributing

## Setup

```bash
python3 -m venv .venv && .venv/bin/pip install pre-commit
.venv/bin/pre-commit install
cd firmware_updates/frontend && npm ci
```

From then on every commit runs ruff, the translation check and the gates of
[ha-integration-standards](docs/ha-integration-standards.md), which also says
how the tests run and why.

## Tests

```bash
python3 scripts/_ha_standards/run.py --help          # every gate
python3 scripts/_ha_standards/run.py tests -k queue  # one slice
```

Test fixtures are invented. Nothing from a real installation goes into the
repository: no device, person or room names, addresses, IDs or timestamps of a
real incident, not in code, docs, tests or commit messages. Invent them:
`Living Room Plug`, `fd00:db8::/64`.

## Frontend

```bash
cd firmware_updates/frontend
npm run build      # into firmware_updates/app/firmware_updates/web/static/
npm run watch
```

Visual checks live in `tests/visual/` (Playwright): light and dark, 390 px and
1440 px.

## Adding a source, a rule or an explanation

See [docs/architecture.md](docs/architecture.md). In short: a source turns
something it observes into events, a rule turns events into findings, and a
finding is a chain of translation keys. None of the three needs to know about
the others.

## Language

Everything in the repository is English except the translation files. Every UI
string exists in `firmware_updates/translations/ui/{de,en,es,fr}.json`.

## Commits and releases

[Conventional Commits](https://www.conventionalcommits.org/). release-please
derives the version and the changelog from them: `fix` is a patch, `feat` a
minor release, `!` or `BREAKING CHANGE` a major one; `chore`, `docs`, `ci`,
`test`, `refactor`, `perf` and `build` release nothing.

Work happens on branches named `<type>/<what-it-does>` and reaches `main`
through a pull request whose title is itself a Conventional Commit.

## Issues and pull requests

A few rules keep issues and pull requests tidy, most of them automated:

- **Every pull request references an issue** with `Closes #123` (or `Fixes`,
  `Resolves`). Without one it gets the `needs issue` label and a failing
  check. Renovate and the maintainer are exempt.
- **One status label at a time**, moved along automatically: `status: triage`
  when opened, `status: in progress` when assigned, `status: in review` once a
  pull request links it, `status: done` when closed.
- **A possible duplicate** gets a comment linking the issues that look alike.
- **An unclear report** is answered in the issue, with `status: needs info`,
  rather than guessed at.
- **Reviews:** a pull request from an outside contributor asks the maintainer
  for a review.
- **The `semver:` label** follows from the pull request title.
- **Branches** are deleted on merge; a weekly job removes those already in
  `main` and lists old unmerged ones without touching them.
