# Home Assistant add-on standards

<!-- Managed by ha-integration-standards. Do not edit: `ha-standards sync`
     rewrites this file. Project-specific guidance belongs in CLAUDE.md, which
     imports this one. -->

The ground rules for developing this add-on. Every one of them exists
because the obvious approach fails silently, so read the reason, not just the
code it produces.

## Language

Everything that ends up in the repository is **English**: code, comments,
docstrings, documentation, commit messages, PR titles and bodies. Commits
follow [Conventional Commits](https://www.conventionalcommits.org/) — a
release tool derives the version and the changelog from them, and the
changelog is published.

Only the chat reply to the user is German.

The `commit-message` gate rejects a message that misses its type or reads as
German.

## mypy is strict

`mypy.ini` is a managed file, and both the hook and the workflow run
`mypy --config-file mypy.ini firmware_updates/app`. `strict` stays on for all of it: an
add-on runs for weeks with nobody reading its log, and a `None` nobody
expected is found either by the type checker or by a user.

## Tests run in Docker, on the add-on's Python

`python3 scripts/_ha_standards/run.py tests` builds `Dockerfile.test` and runs
pytest inside it. This is not ceremony:

- The add-on runs on the Python its base image carries - **3.14**, read
  from the `FROM` in `firmware_updates/Dockerfile`. Testing on whatever the
  workstation has means testing an interpreter users do not run.
- The source is mounted **read-only**, the container runs as the calling user
  and with `--network none`. A test run cannot leave anything in the working
  tree or reach the internet. Everything it produces lands in `.artefakte/`.

**The image is rebuilt after a week, whether or not anything here changed.**
The Python image behind a tag receives fixes without a new tag, so an image
still on disk tests last week's environment. A rebuild costs minutes, and it
says why it is rebuilding.

**What the add-on needs is listed once: `firmware_updates/requirements.txt`.** Its
`Dockerfile` installs that file, and so do `Dockerfile.test` and the workflow;
what only the tests need is in `requirements-test.txt`. A dependency written
down a second time - in `pyproject.toml`, say - is one that drifts from what
users get.

Coverage: the `coverage` gate holds the overall floor (95 % unless
`overall_coverage` says otherwise) and the per-module floors a single number
hides. The floors live in `[tool.ha_standards.coverage]`.
An add-on starts with no per-module floor; one is worth adding for the module
a failure there would hurt most.

## The image builds for every architecture

The Supervisor builds the add-on on the user's machine, from
`firmware_updates/Dockerfile`. An image that builds on the developer's amd64 and not
on a Raspberry Pi fails where nobody is looking: at install time.
`python3 scripts/_ha_standards/run.py build` builds it for every architecture
`config.yaml` lists under `arch`, and the workflow does the same on every pull
request. Alongside, `frenck/action-app-linter` holds `config.yaml` to what the
Supervisor accepts.

**The `Dockerfile` names its base image itself.** Since Supervisor 2026.04 no
`BUILD_FROM` is passed in, and `build.yaml` is deprecated. So the base is a
`FROM` line, or an `ARG BUILD_FROM=` default - and it has to be one image that
exists for every architecture listed. A per-architecture image such as
`amd64-base-python` in that place builds amd64 on every machine, and the
build gate fails on the first architecture it does not fit.

## Release

Conventional Commits → release-please opens a release PR → merging it tags,
writes `CHANGELOG.md` and raises the version in `config.yaml`.

### What counts as breaking

SemVer puts MAJOR on *"incompatible API changes"*, and the specification is
explicit that the API is the one the project declares. Here that is:

- the options in `config.yaml`, their names and what they mean;
- the ports, the ingress page and the folders the add-on maps;
- what it hands to others: entities it creates, files it writes to a shared
  folder, topics it publishes.

A change is breaking when somebody using one of those, as documented, has to
change something on their side for it to keep working.

**A raised Home Assistant floor is not that.** It is a requirement of the
platform underneath, which the specification says nothing about. It does lock
out users on an older release - they stop being offered the update - and it
belongs in the changelog as a `BREAKING CHANGE:` footer so they can read why.
It does not earn a major version.

release-please cannot tell the difference: below 1.0.0 that footer takes it
straight to 1.0.0, which claims a stability nobody declared. So
`release-please-config.json` carries

```json
"bump-minor-pre-major": true,
"initial-version": "0.1.0"
```

which keeps a breaking change inside `0.x`, and the `release-config` gate
fails the commit when either is missing. The switch only bumps from a
release that exists; the very first release has none, and without
`initial-version` release-please starts it at 1.0.0. The changelog still gets its
`⚠ BREAKING CHANGES` section; only the number stays honest.

**Declaring 1.0 is a decision, and it is made by removing that line.** Above
1.0.0 the option does nothing, so the same gate then fails until it is gone -
a dead switch reads like a live promise. Taking it out is the moment the
project says the API above is stable and that a break will cost a major
version. Nothing else should move it there.

Two traps:

- **A tag created by release-please starts no workflow.** Tags pushed with the
  `GITHUB_TOKEN` deliberately do not trigger `on: push: tags`. Anything that
  must happen on release belongs in the *same* workflow, gated on
  `needs.release-please.outputs.releases_created`.
- **The version in `config.yaml` moves only through `extra-files`.** The
  `simple` release type writes no file of its own, so
  `release-please-config.json` names `firmware_updates/config.yaml` with
  `"type": "yaml"` and `"jsonpath": "$.version"`. Without it the release is
  tagged, and the Supervisor never offers it, because the add-on still
  reports the old version.

PyPI publishing uses **Trusted Publishing** — no token is stored anywhere; the
trust is configured once on pypi.org for that workflow.

**That configuration is a step only the owner of the PyPI account can take,
and nothing fails loudly while it is missing.** The first release tags,
writes the changelog and creates the GitHub release; only the publishing job
fails, and `requirements.txt` now pins a package nobody can install. The
add-on image then fails to build on every machine.

So before the first release of a repository with a package under `lib/`, the
account owner registers a *pending publisher* at
<https://pypi.org/manage/account/publishing/>. `ha-standards protect` asks
PyPI whether the package exists and, while it does not, prints the five
values the form asks for. **Hand them to the user in full, straight away** -
not as a later to-do, and not after the release has already failed. A release
that failed to publish is fixed by re-running its workflow once the publisher
is registered.

## The ruleset names the checks

A required status check is a **name**, not a reference to a workflow. Rename a
job, split a workflow, or adopt this package and drop the one the repository
started with, and the rule waits for a context nobody reports any more.
GitHub shows that as *"Expected — Waiting for status to be reported"* with no
job behind it, and nothing can be merged: the checks that do run are green and
irrelevant, because they are not the ones named.

**One source, and it is the ruleset.** GitHub has two ways to require a check,
the older branch protection and the newer rulesets. A repository carrying both
lists every check twice in the merge box, once per source, and the two can
drift apart until "which checks must pass" depends on which settings page you
open. A ruleset does everything the branch protection did here, so it is the
only one written, and a leftover branch protection is removed.

So the names are never written down twice:

```bash
ha-standards protect            # --dry-run prints them, changes nothing
```

It reads every job of every workflow that runs on a pull request and requires
exactly those on the default branch, with `strict` set so a branch catches up
with the base before it merges. Run it after adopting this package, and again
whenever a job is added or renamed.

**A new repository is unprotected until this runs.** Nothing else sets the
protection up, and the repository gives no sign of it: `main` accepts a direct
push, a force-push, a deletion. So `ha-standards protect` belongs to creating
the repository as much as `git init` does - straight after the first push,
and from then on every change reaches `main` through a pull request:

```bash
gh repo create owner/name --public --source . --push   # creates main
ha-standards protect                                   # straight away
```

**Why after the first push and not before it:** that push is the one that
creates `main`. Whether GitHub lets a push create a branch that a ruleset
already reserves for pull requests is not documented, and the order of a new
repository must not hang on undocumented behaviour. The push gate covers the
gap: it lets a push through while the default branch does not exist on
GitHub yet, and refuses every push after it until `protect` has run.

The same run also sets up what every add-on here needs around the
checks:

- the **ruleset** itself on the default branch: pull requests only, no
  force-push, no deletion, and the checks above. No approval is required —
  one maintainer has nobody to wait for. Administrators may bypass it **for
  pull requests only**: they can merge a pull request past a check, but
  cannot push, force-push or delete the default branch directly. That
  includes every automation running under the maintainer's own login, which
  is exactly what an administrator's bypass would otherwise let through;
- **workflow permissions** that let release-please open its release pull
  request, which GitHub otherwise refuses;
- where `lib/` builds a package, the **`pypi` environment** its publishing job
  runs in, limited to the default branch and to `v*` tags.

For a package under `lib/` it also asks PyPI whether the package is
published, and prints what pypi.org still needs if it is not - see *Release*.

`ha-standards check` asks GitHub the same questions read-only, so a setting
that was never made or has drifted since is reported rather than waited for:

```bash
ha-standards check              # managed files and repository settings
```

It names a branch no ruleset covers, a ruleset that is not enforced or lacks
one of `pull_request`, `non_fast_forward` and `deletion`, a bypass that is not
limited to pull requests, a check the ruleset requires that no workflow
reports any more, a job that runs without anything requiring it, and a
leftover branch protection duplicating the ruleset. Where GitHub cannot be
asked - no `gh`, no credentials, no remote, a repository you cannot push to,
a pull request from a fork - it says so and passes, because a contributor who
cannot see a setting cannot have broken it.

**`protect` is not left to memory.** The `ha-settings` hook runs the same
audit on every `git push` (`run.py settings`, installed as a `pre-push`
hook) and refuses the push while the default branch can be changed other
than through a pull request: no ruleset, a ruleset that is not enforced, a
rule missing, or a bypass that is always on. The fix it names is
`ha-standards protect`. A check that merely drifted does not stop a push -
that is `check`'s to report. Where GitHub cannot be asked, or the default
branch does not exist there yet, the push goes through.

Each step reads what is there and writes what is wanted, so running it again
is always safe.

Matrix jobs are left out. They report one context per combination, with the
values in brackets (`test (3.13)`), and guessing that spelling wrongly is the
exact failure the command exists to fix. A job that must be required and is a
matrix has to be named by hand.

## Before a commit

`pre-commit` runs ruff, `mypy --strict`, the full suite in Docker,
the coverage gate and the release-config gate. Install it once:

```bash
python3 -m venv .venv && .venv/bin/pip install pre-commit && .venv/bin/pre-commit install
```

Never `--no-verify`.

The gates under `scripts/_ha_standards/` are **written by
ha-integration-standards, not maintained here**. They are vendored rather than
fetched so that a checkout is all a build needs: no index, no network, no
version resolver between a commit and its verdict, and a pull request from a
fork runs exactly the same gates.

So do not edit them. `run.py verify` hashes each file and runs before the
other gates, precisely so that "make the check pass" cannot mean "change the
check". If a rule is wrong, fix it in the standards repository and run:

```bash
ha-standards sync     # rewrites the gates and the files it manages
git diff              # the rules that changed, before they are in force
```

The same command updates this document, `Dockerfile.test`, `mypy.ini`,
and `.github/workflows/quality.yml`.

## Deploying to a real installation

`./deploy.sh --install` copies `firmware_updates/` into `/addons` on a test host and
builds it there as a local add-on; `./deploy.sh` then copies the code into the
running container and restarts it, in seconds. Both read `.env` (template:
`.env.example`). It is a development shortcut - the next rebuild of the add-on
replaces a quick deploy, and users install through the add-on store. Restart
nothing on a real installation unless asked.
