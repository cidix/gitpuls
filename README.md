<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/wordmark-dark.svg">
  <img alt="gitpuls" src="docs/wordmark-light.svg" height="64">
</picture>

<p>A self-hosted dashboard that shows what you worked on across your own GitHub repositories, what needs attention, and optionally the state of the server it runs on.</p>

<p><a href="https://gitpuls.com"><b>Website</b></a> · <a href="#quick-start">Quick start</a> · <a href="#limits-of-v1">Limits of v1</a></p>

<p>
<a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-30363d?labelColor=30363d"></a>
<a href="https://github.com/cidix/gitpuls/pkgs/container/gitpuls"><img alt="Docker image: ghcr.io/cidix/gitpuls" src="https://img.shields.io/static/v1?label=docker&message=ghcr.io/cidix/gitpuls&color=30363d&labelColor=30363d&logo=docker&logoColor=white"></a>
<img alt="Python 3.13" src="https://img.shields.io/badge/python-3.13-30363d?labelColor=30363d&logo=python&logoColor=white">
<img alt="Self-hosted" src="https://img.shields.io/badge/self--hosted-yes-30363d?labelColor=30363d">
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/hero-dark.png">
  <img alt="GitHub zone with demo data: the summary sentence, commits of the last 7 days by repository, six items that need attention, a 15-day streak and the tiles for today, the last 7 days and the last 30 days" src="docs/screenshots/hero-light.png">
</picture>

</div>

> **Status: published as is, no support.**
> gitpuls is shared publicly in case it is useful to others. It is provided "as is", without warranty of any kind (see LICENSE). There is no support, no maintenance guarantee and no roadmap. Bug reports are welcome but not guaranteed a response; pull requests are not accepted. Security problems: please use private vulnerability reporting. Do not expose it to the internet without an authenticating reverse proxy. You are responsible for running and updating your own instance.

## The whole page

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/full-page-dark.png">
  <img alt="The whole page from top to bottom with demo data: the server zone with services and four cards, the GitHub zone with summary sentence and three tiles, needs attention, the project list, history and the footer" src="docs/screenshots/full-page-light.png">
</picture>

*All images come from the bundled demo data (`demo/demodaten.py`); all names are invented.*

## What you see

### Server

The server zone sums up the host in one sentence and lists your services with their last timer run; each row opens to its containers, runs and distance to the default branch. A container you stopped by hand (restart policy `always` or `unless-stopped`, exit code 0) shows as "stopped" and is not a finding.

Load, memory, disk and boot time of the machine next to the versions of Docker, Compose, containerd, Tailscale, the system and the kernel.

Rules in INPUT and DOCKER-USER per IP family, whether they survive a reboot, and pending apt updates, including the ones you have to pull by hand. The running rules are compared with the saved ones per table: filter and mangle, and nat and raw per IP family as "same" or "differs", always without the chains, rules and jumps that Docker and tailscaled set themselves on every start. When a reboot is required, the packages whose update only takes effect after it are named, with the time since when the reboot is pending.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/server-zone-dark.png">
  <img alt="Server zone: a summary sentence, one update to pull by hand, five services each with a green dot and its last run, and four cards: Machine with product, host, load, memory, disk, cores and boot time; Installed with Docker, Compose, containerd, Tailscale, served ports, system and kernel; Firewall with seven INPUT and four DOCKER-USER rules for IPv4 and IPv6, netfilter-persistent active, the rules restored after the last restart, nat and raw the same as saved; Updates with one upgradable package, one Docker update by hand, no restart required and unattended-upgrades active" src="docs/screenshots/server-zone-light.png">
</picture>

### Needs attention

Everything that needs you in one block: security alerts, failed Actions runs, services behind the default branch, waiting branches, Dependabot and Renovate updates and values that could not be measured.

<img alt="Needs attention block: one repository with security alerts at runtime, one failed Actions run, one service two commits behind main with the missing commit subjects, one branch waiting on main and two repositories with Dependabot group updates" src="docs/screenshots/needs-attention.png">

### Today, 7 days and 30 days

Today against all of yesterday; the last 7 days or this week and the last 30 days or this month against the period before, up to the same point in time.

<img alt="Three tiles: 20 commits today in five repositories with the latest commits, 50 commits this week as daily bars against last week per day, and 157 commits this month as a cumulative line against September" src="docs/screenshots/tiles.png">

### Projects

One row per repository with its commits, a 30-day sparkline and its findings; a row opens to the week, the lines changed and the latest subjects.

<img alt="Project list with 14 repositories; the first row is open and shows a weekly bar chart, lines added and removed, Dependabot group updates and the five latest commit subjects; other rows show findings such as a service behind main, a waiting branch, a failed run and security alerts" src="docs/screenshots/projects.png">

### History

Commits per day over 7, 30, 60 or 90 days, or since the start in days, weeks or months depending on its length, with streaks and records.

<img alt="History card: commits per day over the last 30 days with their average, the longest streak, the best day, the best week and the rank of the current week" src="docs/screenshots/history.png">

### On a phone

The same page on a narrow screen.

<img alt="Three phone screens: the server zone with its services and machine card, the commit tiles, and the needs attention block" src="docs/screenshots/phone.png">

### Light and dark

Follows the system setting, or pick one yourself.

<img alt="The server zone split in the middle: the left half in the dark theme, the right half in the light theme" src="docs/screenshots/light-dark.png">

## Try it with demo data

```sh
docker run --rm -p 127.0.0.1:8789:8789 -e GITPULS_DEMO=1 ghcr.io/cidix/gitpuls:2.12.1
```

Open http://127.0.0.1:8789. The image shows a built-in demo data set with invented names at a fixed point in time. It needs no token, no volume and no other setting, and it never contacts GitHub.

## Quick start

Requirements: Docker Engine 28 or later with Docker Compose, and a fine-grained GitHub token (see below).

```sh
git clone https://github.com/cidix/gitpuls.git && cd gitpuls
cp compose.example.yaml compose.yaml
cp .env.example .env                     # set TZ and GITPULS_ADRESSEN at least
cp deploy/github.env.beispiel github.env # put your token after GITHUB_TOKEN=
sudo chgrp 10001 github.env && chmod 0640 github.env   # readable by the container (group 10001), not by other users
docker compose up -d
```

Open http://127.0.0.1:8789. The first collector run starts with the container and fetches the full history of your repositories; depending on their size this takes a few minutes. `docker compose up` pulls the published image and builds from source if the tag is not published.

### GitHub token

Create a [fine-grained personal access token](https://github.com/settings/personal-access-tokens/new) with an expiry date, resource owner your account, repository access "All repositories", and these permissions, each **read-only**:

| Permission | Used for |
|---|---|
| Contents | commits, branches, comparison with the default branch |
| Metadata | list of repositories (always included) |
| Actions | result of the last workflow run on the default branch |
| Dependabot alerts | open security alerts |

Without Actions or Dependabot alerts the dashboard shows "not measured" for those values. gitpuls warns 14 days before the token expires. gitpuls reads `GITHUB_TOKEN` from the environment first and only then the file named in `GITPULS_GITHUB_ENV`. The compose template sets no `GITHUB_TOKEN` and mounts the file read-only, so the token stays out of `docker inspect`; if you set `GITHUB_TOKEN` in the container's environment yourself, it wins over the file.

## Configuration

<details>
<summary>All settings go into <code>.env</code> next to <code>compose.yaml</code> (template: <code>.env.example</code>); the host scripts in <code>deploy/</code> read the same file.</summary>

| Variable | Default | Meaning |
|---|---|---|
| `TZ` | required | Your time zone (IANA name). Days, weeks and months are counted in it. |
| `GITPULS_ADRESSEN` | required | Commit email addresses that count as yours, comma separated. Add your `ID+login@users.noreply.github.com` address. |
| `GITPULS_SPRACHE` | `en` | Interface language, `en` or `de`; `?lang=` overrides it per request. |
| `GITPULS_FORMAT` | empty | Locale for numbers and dates, e.g. `en-GB`; empty follows the browser's Accept-Language. |
| `GITPULS_PORT` | `8789` | Port on `127.0.0.1`. |
| `GITPULS_HOSTS` | empty | Allowed host names in the Host header, comma separated (e.g. your reverse proxy name). Loopback is always allowed; any other host gets 421. |
| `GITPULS_TOKENDATEI` | `./github.env` | File with `GITHUB_TOKEN=...`. |
| `GITPULS_VOLUME` | `gitpuls-daten` | Docker volume for the database. |
| `GITPULS_TAKT_MIN` | `60` | Collector interval inside the container in minutes. `0` disables it; a negative, infinite or non-numeric value stops the start with an error. |
| `GITPULS_TAG` | `2.12.1` | Image tag. The footer shows the version built into the image; an image built from source shows this tag instead. |
| `GITPULS_DIENSTE` | `tools/dienste.json` | Service table for the server zone (example: `tools/dienste.beispiel.json`). Service names must be unique; an invalid entry is shown as "not measured" and affects only itself. Optional per service: `lauf_status`, the address of a JSON status of its last run, e.g. `{"aktiv": false, "ergebnis": "unvollständig", "fertig": 18, "gesamt": 20, "nicht_erreicht": ["a.example"], "nicht_eingelesen": [], "endpoint_fehlgeschlagen": ["b.example"]}` (`aktiv` true with `ergebnis` null while a run is in progress; `ergebnis` one of `fertig`, `unvollständig`, `übersprungen`, `abgebrochen`); an incomplete run shows as a warning with the number of affected sites, any other answer, or more affected sites than `gesamt`, as "not measured". |
| `GITPULS_PRODUKT` | empty | Product line of the machine shown in the server zone. |
| `GITPULS_SERVER_ZIEL`, `GITPULS_DEPLOY_ZIEL` | in the volume | Where the host scripts write `server.json` and `deploy.json`. |
| `GITPULS_BIND` | `0.0.0.0` | Bind address inside the container (the port is published on `127.0.0.1` only). |
| `GITPULS_DEMO` | empty | `1` shows the built-in demo data set instead of your own data: no token, no collector run and no refresh button, and the database in the volume is neither read nor written. |

To use an existing volume that `docker compose down -v` must not remove, create `compose.override.yaml` next to `compose.yaml` with `volumes: {daten: {external: true}}`; Docker Compose and podman-compose both read it.

</details>

### Optional: server zone

<details>
<summary>Two host scripts measure the server and write files the dashboard reads; without them the server zone shows only a hint that there is no server state yet.</summary>

`tools/server-stand` (Python 3, run as root on the host) and `tools/deploy-stand.sh` write `server.json` and `deploy.json` into the data volume; the web process only reads these files and has no Docker socket. Templates for systemd units and timers are in `deploy/` (the paths there are examples). Without `server.json` the server zone shows a hint that there is no server state yet instead of its cards. Every value the host script cannot measure (missing tool, denied access) is shown as "not measured".

</details>

## Limits of v1

- Only the default branch of each repository is counted; work on other branches shows up as "waiting on main" until it is merged.
- A commit is counted once, in the repository where it was first seen.
- The server zone covers firewall rules from iptables and pending updates from apt only (Debian, Ubuntu). Whether the rules survive a reboot is measured for iptables-persistent only; with ufw or nftables.service it shows "not measured". On a host with nftables and without iptables the rules themselves are "not measured".
- The comparison of filter and mangle leaves out the chains `ts-*` of tailscaled with their rules and the jumps into them, on both sides: tailscaled sets them on every start and may insert a jump such as `-j ts-forward` at a different position. Docker's own chains in filter (`DOCKER`, `DOCKER-FORWARD`, `DOCKER-ISOLATION-*` and others) are left out as well; `DOCKER-USER` and every other rule in INPUT, FORWARD and OUTPUT stay in the comparison.
- nat and raw are compared without the lines Docker and tailscaled write on every start: the chains `DOCKER*` and `ts-*` with the jumps into them, `MASQUERADE` per Docker bridge (`docker0`, `br-…`), and in raw the `DROP` per container address and per published port on `127.0.0.1` (only ports with a `DNAT` in the nat chain `DOCKER`). Measured on Docker 29.9 and Tailscale 1.104; every other line, including your own rules on `docker0`, stays in the comparison. A table with only `ACCEPT` policies and no rules counts as empty, like a table that was not saved.
- The reason for a required reboot comes from `/var/run/reboot-required.pkgs` (Debian, Ubuntu); without that file it shows "reason not reported". The time since when it is pending is the modification time of `/var/run/reboot-required`.
- `tools/server-stand` reads containers through the `docker` CLI. With rootless Docker, set `DOCKER_HOST` (e.g. `unix:///run/user/1000/docker.sock`) and `GITPULS_SERVER_ZIEL` (the volume's mount point from `docker volume inspect gitpuls-daten`, plus `/server.json`) in `.env`. With Podman, set `GITPULS_SERVER_ZIEL` the same way and install `podman-docker`; without it, containers show "not measured".

## Security

<details>
<summary>gitpuls has no login of its own and is published on <code>127.0.0.1</code> only; read this before you make it reachable from anywhere else.</summary>

- The port is published on `127.0.0.1` only. Before you make gitpuls reachable from anywhere else, put a reverse proxy **with authentication** in front of it and add its host name to `GITPULS_HOSTS`. gitpuls has no login of its own; commit messages of private repositories, host names and package versions would otherwise be public.
- Requests with a host name that is not allowed are rejected with 421 (DNS rebinding). The refresh button (`POST /lauf`) accepts a request only if the browser sends `Sec-Fetch-Site: same-origin`, or, without that header, an `Origin` whose host and port equal the `Host` or `X-Forwarded-Host` header; the scheme is not compared, so it works behind a reverse proxy that terminates HTTPS. Anything else gets 403.
- The container log records every request with the client address and the request line (path and query), as Python's `http.server` does. Keep that in mind if you ship the log elsewhere.
- What gitpuls stores: for every commit on the default branch of your repositories, also commits by other people (they are filtered only when displayed), its SHA, repository, time, author email address and login, subject, number of parents and the changed file paths with their line counts; per repository the branches ahead of the default branch, the last Actions result and the open Dependabot alerts with their details; and the history of collector runs. The data volume also holds `lauf.json` (state of the last run), `token.json` (token expiry), `fassung.json` (latest release) and, with the server zone, `server.json` and `deploy.json`. Your browser keeps the theme and the chosen tabs in `localStorage` and the open rows and scroll position in `sessionStorage`.
- Use Docker Engine 28 or later: before 28.0.0, hosts on the same layer-2 network could reach ports published on `127.0.0.1`.
- The container runs as UID 10001 with a read-only root file system and no capabilities.

</details>

## Upgrade and backup

<details>
<summary>Pull and restart; back up the data volume, GitHub cannot give everything back.</summary>

```sh
git pull
docker compose pull && docker compose up -d   # or: docker compose build && docker compose up -d
```

The footer names a newer release as soon as one is published; for this the collector reads the tag list of this repository through the GitHub API on every run. Read `CHANGELOG.md` before upgrading; breaking changes only come with a new major version. The data lives in the volume: the SQLite database `/data/gitpuls.db` and the JSON files next to it. A full collector run (`docker compose run --rm gitpuls python -m app.sammler --alles`) rebuilds only what GitHub still has; it does not bring back the commits of repositories you deleted, the history of collector runs or the JSON files in the volume. Back up the whole volume while no collector run is active (with the host timers, stop `gitpuls-sammler.timer` first):

```sh
docker compose run --rm -T --entrypoint tar gitpuls czf - -C /data . > gitpuls-daten.tgz     # backup
docker compose run --rm -T --entrypoint tar gitpuls xzf - -C /data < gitpuls-daten.tgz     # restore
```

</details>

## Development

<details>
<summary>Tests, demo data and the images in this README.</summary>

Code comments and identifiers are in German. Tests: `python3 -m venv .venv && .venv/bin/pip install --require-hashes -r requirements.txt`, then `.venv/bin/python -m tests.<module>` for each module in `tests/`. Demo data and screenshots: `demo/demodaten.py` and `demo/aufnahmen.mjs`; the latter also writes the images of this README in full quality to `demo/aufnahmen/readme/`, from which `docs/screenshots/` holds palette-reduced PNGs.

</details>

## License

MIT, see [LICENSE](LICENSE).
