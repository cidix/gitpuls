# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.12.1] - 2027-01-01

### Changed

- The base image `python:3.13-slim-trixie` is pinned to digest `sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f` (was `sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7`). No change to the application.

## [2.12.0] - 2026-12-28

### Added

- State "stopped" in the server zone. A container with status `exited`, exit code 0, restart policy `always` or `unless-stopped` and no error from Docker was stopped by hand: its service shows a grey dot, the word "stopped" and the time it stopped, and the expanded row reads `<name> stopped since <time>, image <image>`. It is not a deviation and does not count in the tab title or as a running service; the summary sentence names it after the number of services. Errors, incomplete runs and values that were not measured take precedence. Every other container that is not running stays an error.
- `tools/server-stand` writes four more keys per container: `exit` (exit code), `beendet_utc` (time it ended, in the same form as `seit_utc`), `regel` (restart policy) and `docker_fehler` (true if Docker reports an error or the container ran out of memory, never the text of the error). A value that cannot be measured is `null`. With a `server.json` written before this version a stopped container stays an error.
- `tools/sperren.sh` checks `app/` for a comparison with "running" outside the one function that judges a container and for `write_text(` outside `app/db.py`. `tools/hooks/pre-commit` runs it before every commit after `git config core.hooksPath tools/hooks`.

## [2.11.0] - 2026-12-21

### Changed

- Database migration to `user_version` 3, run by the first collector run after the upgrade inside one transaction. Commit times stored with an offset (for example `2026-12-14T00:30:00+02:00`) are converted to UTC with `Z`, and the correction of the line counts of commits whose file details were not available runs once more on existing databases.
- Network errors, a 401 and the GitHub rate limit end a collector run with exit 1, also in the token and release measurements and in the check for deleted repositories. Before, these runs went on and ended with exit 0. An error that concerns only one repository still affects only that repository.
- Each entry of `deploy.json` carries `repo` and `branch`. The dashboard takes the branch of a service from there (project row, action list, header, summary sentence and server zone) and shows a deploy state only for an entry of the same repository; an entry of another repository is "not measured". The demo data writes the state of gitpuls the same way.
- "Upgrade and backup" in the README: a full collector run rebuilds only what GitHub still has, not the commits of deleted repositories, the run history or the JSON files in the volume. The README gives the commands to back up and restore the whole volume.
- The start of a run is the moment the collector holds the write lock, not the click on the refresh button. Run marker, run history and fetch state use it, and the fetch state never goes backwards. A run that ends replaces the run marker only if it started no earlier than the run the marker names.
- A commit without a valid author date no longer stops the import of its repository. The repository is a partial success and shows "x of y commits read" until the commit can be read.
- "Since the start" in the history card counts in days, weeks or months depending on its length.
- The token file is made readable for the container with `chgrp 10001` and mode `0640`; mode `0644` is no longer suggested. `GITHUB_TOKEN` from the environment wins over the file.
- `compose.example.yaml` passes `GITPULS_DEMO` and `GITPULS_BIND` through, and `GITPULS_TAG` has the same default for the image and the footer.
- Without `server.json` the server zone shows a hint that there is no server state yet instead of its cards.

### Fixed

- An error in one repository or commit (missing `pushed_at` or `language`, a branch head or author in an unexpected form, a branch name that is not text, an answer without valid JSON, a duplicate entry across pages) affects only that repository and no longer stops the whole run.
- Paging: a full page without a `next` link is not taken as the last one, an import from `since` pages from a fixed anchor, and an interrupted first import continues from its page; the repository is a partial success and the action list names that page.
- The `Authorization` header follows a redirect only to `api.github.com` over HTTPS.
- Every number block of the page renders on its own; a broken repository drops out alone and is listed as an error row. All blocks of one answer read in one read transaction, and `deploy.json` and `server.json` are read once per answer.
- Time windows are computed in UTC; in the second 02:00 hour of the change from summer time every window ended one hour early. Merges and commits in the future are counted nowhere.
- Data from `server.json`, `deploy.json` and GitHub is escaped everywhere; links from data are built only with `http` or `https`, and a link without a scheme stays a link.
- The refresh button: an older status answer never draws over a newer one, an unreadable run marker is "not measured" instead of ready, and without a readable modification time there is no start lock.
- `tools/server-stand` measures every container and timer on its own, takes only known `systemctl` states as a measurement and never reports the firewall as equal when a family was not measured. `tools/deploy-stand.sh` checks `chmod` and `mv`, keeps an old state only for the same repository and rejects service names and fields with control characters.
- The target branch named for services behind comes only from services without a newer version.

## [2.10.0] - 2026-12-10

### Added

- `tools/server-stand` writes `neustart_seit_utc` in `zustand`: the modification time of `/var/run/reboot-required` in UTC, in the same form as `boot_utc`, and `null` without the marker.

### Changed

- The server zone says why the machine needs a restart. The summary sentence reads "Machine restart required: the update of dbus only takes effect after it" instead of "Restart required, dbus"; with two packages "the updates of X and Y", from three on "the updates of X, Y and N more packages". In the Updates card the Restart row reads "required, since <time>, so the update of dbus takes effect". With a `server.json` written before this version the time is left out. Without a package list both still say "reason not reported".

## [2.9.7] - 2026-12-05

### Changed

- The base image `python:3.13-slim-trixie` is pinned to digest `sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7` (was `sha256:e48f59cdba69a3cbd9ed2cf0f348d90d45a8d350d98134cf1070bc106ee9ed90`). No change to the application.

## [2.9.6] - 2026-12-04

### Changed

- Babel 2.19.0 (was 2.18.0).
- Numbers for de-CH, de-LI and en-CH stay as before, with the typographic apostrophe (U+2019) as thousands separator, for example 1’234’567. Babel 2.19.0 switched these locales to the straight apostrophe, and numbers from one million on lost all or part of their grouping (1234567 instead of 1’234’567).
- Dates and times of some locales follow the newer CLDR data in Babel 2.19.0. In en-GB and the other English locales based on international English (en-001, including en-CH), a range within one month is written with a spaced dash: "15 – 21 Sept" instead of "15–21 Sept". de-AT and de-IT write "Jänner" instead of "Januar", en-AU drops the comma after the weekday ("Thu 1 Jan"), en-IN writes "AM" and "PM" in capitals, and en-ZM uses the 24-hour clock. en-EE, en-GE, en-JP, en-LT, en-LV and en-UA are now recognised instead of falling back to the default. de-DE, de-CH and en-US are unchanged.

## [2.9.5] - 2026-12-03

### Fixed

- A deleted repository leaves the page with the next collector run instead of staying visible for 24 hours with its findings. When a known repository is missing from the complete list, the collector asks GitHub for its ID: 404 means deleted, and the repository is removed while its commits stay in the database. A rename still moves the history to the new name. Any other answer, an error or a timeout keeps the 24-hour grace period, and an interrupted list request still changes nothing.

## [2.9.4] - 2026-12-03

### Fixed

- Every link in the summary at the top and every row of the "Today" tile has a hit area of at least 24 by 24 px (WCAG 2.5.8). The lines under the number of findings and the rows of the tile now stand 24 px apart; the header row grows by about 46 px, and the "Today" tile shows one latest commit fewer next to the other tiles.

## [2.9.3] - 2026-12-03

### Changed

- No row summary holds a link any more. The name of a service and of a project is plain text in its row; the address opens from the first line of the expanded row, "Open" with the name and an arrow. The findings of a project row stay in the row as text, their links to the entries under "Needs attention" move into the expanded row. The repository name of a security alert entry is plain text, the same link stays at the end of the expanded entry.
- The links in the expanded rows have a hit area of at least 24 px without moving any text.

## [2.9.2] - 2026-12-03

### Fixed

- The page passes the W3C validator: the ring segments are paths with `pathLength`, which SVG allows on `path` and not on `circle`; the ring looks the same.
- A skip link is the first element of the page and leads to `<main id="main">`; it stays out of sight until it has keyboard focus.
- The two period toggles of the tiles have their own accessible names ("Week tile period", "Month tile period"), so screen readers can tell the two navigation landmarks apart.

## [2.9.1] - 2026-12-02

### Fixed

- The firewall comparison in `tools/server-stand` reads a jump target only from the rule's own target, so a rule of your own stays in the comparison when its comment mentions `-j ts-input`, and whitespace inside a quoted string counts as a difference.
- On the days around a daylight saving change a comparison window ends with its last day at the latest, so the commits, repositories and lines of code of a comparison come from the same set of commits.
- When a collector run ends without recording its completion, the page releases the refresh button, stops polling and keeps reloading every five minutes.
- With several services of one repository, the summary, the action items and the number in the tab title count each service behind the default branch on its own, and a service without a readable deploy entry shows as a measurement gap even when another service of the same repository has one.
- A `server.json` that exists but holds an empty object or lacks its required keys is a failed measurement with an error line and counts in the tab title; only a missing file means there is no server state yet, and the server zone shows that hint instead of its cards.
- A GitHub answer with an entry that is null, empty or lacks its result is a failed query: the known value stays and the error is recorded. This holds for the latest Actions run, Dependabot alerts, the files of a commit, the token expiry and the head commit of a first import.
- `lauf.json`, `token.json` and `fassung.json` are written atomically, so a reader sees the last valid state and never an empty or half-written file.

## [2.9.0] - 2026-12-02

### Added

- The page reloads itself every five minutes, also in a background tab, and keeps expanded project and service rows and the scroll position across every reload.
- The tab title shows the number of open findings as "(N) gitpuls".
- With `GITPULS_DEMO=1` the image shows a built-in demo data set with invented names, without a token, a volume or any other setting.
- The footer names a newer release as soon as one is published, with a link to the changelog.

## [2.8.0] - 2026-12-02

### Changed

- Light mode has a near-white page background, neutral greys and an accent blue from the same family as dark mode.
- In light mode, notes, axis labels, legends and comparison values are set in the text color; grey is kept for the label in front of a value.
- In dark mode, grey text has a lighter tone for better legibility.
- Bars, the remainder of the ring and sparklines have a lighter grey of their own in light mode.
- Numbers and times are set in the text font with tabular figures.
- The warning color in dark mode is a warmer orange.

## [2.7.7] - 2026-11-27

### Changed

- Clicking a service name in the server zone opens the service in a new tab. A service without an address shows its name as plain text.

## [2.7.6] - 2026-11-26

### Changed

- In dark mode, the selected segment of every switch has the accent color of the figures, with dark text.

## [2.7.5] - 2026-11-26

### Changed

- The light and dark switch in the header has the same size and the same highlighted segment as the other switches on the page.
- The tile titles read "Commits last 7 days" and "Commits last 30 days".
- An expanded service leaves one line of space above its first row.

## [2.7.4] - 2026-11-20

### Fixed

- The arrow of "and N more repos" in the today tile points up when expanded, also when the page loads with `?heute=offen`, and right when collapsed.

## [2.7.3] - 2026-11-20

### Fixed

- Expanding a service moves the rows below it by whole pixels, so they stay as sharp as before.

## [2.7.2] - 2026-11-20

### Fixed

- The details of an expanded project spread their label and value pairs evenly across lines when they wrap.

## [2.7.1] - 2026-11-20

### Fixed

- Shortened commit subjects end with "…".
- The details of an expanded project wrap between whole label and value pairs, with the separator at the end of a line.

## [2.7.0] - 2026-11-20

### Added

- A service can name the address of a status of its last run (`lauf_status` in the service table). An incomplete run appears as a warning in the service row, the status sentence and the expanded detail, with the number of sites not collected.
- A run status that cannot be read appears as "not measured".

### Fixed

- Expanded services with long run names stay within the page width; their run columns wrap when space is short.

## [2.6.0] - 2026-11-20

### Added

- The chart in an expanded project offers 60 days next to week, 30 days and 90 days.

### Changed

- History and project charts show one bar per day for up to 90 days, one per week for up to 90 weeks and one per month beyond that.
- The running day or week appears as an outline and stays out of the peak and the average line.
- The repo count of the Projects block sits on the right of its title line, like the period line of the history.
- Commit subjects in an expanded project start right after a date column as wide as the longest date and wrap without a lone short word on the last line.
- Expanded services list each timer run in aligned columns for run, last run, status and next run, with the run name shortened by the service prefix.
- The meta lines of the week and 30-day tiles read as label and value, like the comparison line above them.
- In dark mode, the selected segment of every switch shows white text on a deeper blue.

## [2.5.2] - 2026-11-15

### Changed

- The base image `python:3.13-slim-trixie` is pinned to digest `sha256:e48f59cdba69a3cbd9ed2cf0f348d90d45a8d350d98134cf1070bc106ee9ed90`.

## [2.5.1] - 2026-11-15

### Fixed

- The firewall no longer reports the saved rules as differing when tailscaled only inserted its own jumps at another position after a restart. The comparison of filter and mangle leaves out the chains `ts-*`, their rules and the jumps into them on both sides.

## [2.5.0] - 2026-11-15

### Added

- The server zone names the packages that require a reboot, from `/var/run/reboot-required.pkgs`: up to two by name, from three on the first two and the number of others; without the file "reason not reported".

### Changed

- The firewall compares nat and raw per IP family with the saved rules and shows "same" or "differs" instead of "not compared". Lines that Docker and tailscaled write themselves are left out.

## [2.4.1] - 2026-11-05

### Changed

- Content width up to 1344 px. Tile titles use sentence case instead of capitals.

## [2.4.0] - 2026-11-05

### Changed

- Content width up to 1800 px. Card titles and alert group titles use sentence case instead of capitals.

## [2.3.0] - 2026-11-05

### Changed

- Values use full contrast: black in light mode, white in dark mode.
- Service rows in the server zone show service, port, status and last run in aligned columns with a header; the purpose is in the expanded detail.
- Update channels carry readable names, also for apt lines with an empty trailing bracket.
- Time zone tests use built-in rules, independent of the host's time zone data.

## [2.2.0] - 2026-10-27

### Added

- Open Renovate updates (branches `renovate/`) count like Dependabot updates: their own kind in the Needs attention
  block with a link to the open pull requests of renovate[bot], package and target version from the branch name,
  a point per repo in the header and the status sentence, and "N Renovate updates" in the project row.

### Changed

- Tests that create temporary Git repositories run Git without the global and system configuration of the machine,
  so a global hook or signing rule no longer fails them.

## [2.1.0] - 2026-10-26

### Added

- A meta line "Full last week: N" in the Week view of the second tile: the commits of the whole previous week,
  Monday to Sunday, from the same series as the dashed line. An absolute number, no percentage and no comparison.

### Changed

- The ring in the header shows a closed ring with 0 instead of a sentence when there are 0 commits, in both the
  7 days and the Week view. The status sentence above keeps its wording.

## [2.0.0] - 2026-10-17

Same content as 1.1.0, released again as a major version. 1.1.0 already contained this breaking change
(operators with the host timer `gitpuls-sterne` must remove it) and should have been released as a major version.

### Removed

- The ranking of young public repositories by stars ("Other repos by stars") with its 7, 30 and 90 day tabs and the
  `?sterne=` parameter. Old links with `?sterne=` still open the page; the parameter is ignored.
- The GitHub search API and Hacker News (Algolia) requests behind the ranking. gitpuls now talks only to the
  GitHub API for your own repositories.
- The star run: `app/sterne.py`, the host units `deploy/gitpuls-sterne.service` and `deploy/gitpuls-sterne.timer`,
  and the daily star run of the in-container interval (`GITPULS_TAKT_MIN` now starts only the collector).
- The setting `GITPULS_STACK`. A value left in `.env` or `compose.yaml` is ignored and does not stop the start.

### Upgrade notes

- The tables `sterne`, `fremde` and `fremde_detail` stay in your database untouched; gitpuls no longer creates or
  reads them. You may drop them, e.g. `sqlite3 gitpuls.db 'DROP TABLE sterne; DROP TABLE fremde; DROP TABLE fremde_detail;'`
  while no collector runs.
- If you installed the host timer, remove it: `systemctl disable --now gitpuls-sterne.timer`, delete the two unit
  files, `systemctl daemon-reload`, and drop `gitpuls-sterne` from the `timer` list in your `tools/dienste.json`.

## [1.1.0] - 2026-10-17

Contains the breaking change described under [2.0.0](#200---2026-10-17); use 2.0.0 instead.

### Removed

- The ranking of young public repositories by stars ("Other repos by stars") with its 7, 30 and 90 day tabs and the
  `?sterne=` parameter. Old links with `?sterne=` still open the page; the parameter is ignored.
- The GitHub search API and Hacker News (Algolia) requests behind the ranking. gitpuls now talks only to the
  GitHub API for your own repositories.
- The star run: `app/sterne.py`, the host units `deploy/gitpuls-sterne.service` and `deploy/gitpuls-sterne.timer`,
  and the daily star run of the in-container interval (`GITPULS_TAKT_MIN` now starts only the collector).
- The setting `GITPULS_STACK`. A value left in `.env` or `compose.yaml` is ignored and does not stop the start.

### Upgrade notes

- The tables `sterne`, `fremde` and `fremde_detail` stay in your database untouched; gitpuls no longer creates or
  reads them. You may drop them, e.g. `sqlite3 gitpuls.db 'DROP TABLE sterne; DROP TABLE fremde; DROP TABLE fremde_detail;'`
  while no collector runs.
- If you installed the host timer, remove it: `systemctl disable --now gitpuls-sterne.timer`, delete the two unit
  files, `systemctl daemon-reload`, and drop `gitpuls-sterne` from the `timer` list in your `tools/dienste.json`.

## [1.0.4] - 2026-10-15

### Changed

- A service running a release image with a newer release tag `v*` no longer reads "behind main": the summary
  sentence, the heading in the action list, the entry, the short form in the project row and its details name the
  newer version instead, e.g. "Server 1 with newer version v1.0.4". A service running a commit image still reads
  "behind main".
- Footer: "gitpuls.com" in the copyright links to https://gitpuls.com, in English and German.

## [1.0.3] - 2026-10-11

### Fixed

- Server zone: the boxes Machine, Installed, Firewall and Updates share one label column again, wide enough for the
  longest label in English and German, so the values start at the same place in all four boxes. 1.0.1 sized the
  column per box.

## [1.0.2] - 2026-10-11

### Fixed

- The footer shows the version built into the image. With the `.env` from `.env.example` the quick start showed
  "Version unbekannt"; `GITPULS_TAG` now only selects the image. An image built from source without the build argument
  shows `GITPULS_TAG` as before.

## [1.0.1] - 2026-10-11

### Fixed

- Server zone: in the boxes Machine, Installed, Firewall and Updates the label column takes the width of the longest
  label of its box, with the same distance to the value in every box; a long label such as "Automatische Updates" in
  the German interface no longer runs into its value.

## [1.0.0] - 2026-10-11

First public release.

### Added

- Server zone: a summary sentence for the host and a list of your services with their last timer run; each service
  opens to its containers, runs and distance to the default branch.
- Machine and installed software: load, memory, disk and boot time next to the versions of Docker, Compose, containerd,
  Tailscale, the system and the kernel.
- Firewall and updates: rules in INPUT and DOCKER-USER per IP family (iptables), whether they survive a reboot, and
  pending apt updates including the ones to pull by hand. Every value the host script cannot measure is shown as
  "not measured" instead of failing.
- "Needs attention" block: security alerts, failed Actions runs, services behind the default branch, branches waiting
  on the default branch, Dependabot updates, values that could not be measured, and a warning 14 days before the
  GitHub token expires.
- Commit tiles: today against all of yesterday; the last 7 days or this week and the last 30 days or this month against
  the period before, up to the same point in time.
- Project list with one row per repository, its commits, a 30-day sparkline and its findings; a row opens to the week,
  the lines changed and the latest subjects.
- History of commits per day over 7, 30, 60 or 90 days or since the start, with streaks and records.
- Ranking of young public repositories that gain stars fastest, over 7, 30 or 90 days.
- Light and dark theme following the system or chosen by hand, a layout for phones, an English and a German interface
  and number and date formats per locale; days, weeks and months are counted in your own time zone.
- Collector inside the container on its own interval, or from the systemd timers in `deploy/`; the image is published
  for linux/amd64 and linux/arm64 with build provenance.

### Security

- Published on `127.0.0.1` only, allowed host names against DNS rebinding, same-origin check for the refresh button,
  token read from a file mounted read-only, container runs as UID 10001 with a read-only root file system and no
  capabilities.

[Unreleased]: https://github.com/cidix/gitpuls/compare/v2.12.1...HEAD
[2.12.1]: https://github.com/cidix/gitpuls/compare/v2.12.0...v2.12.1
[2.12.0]: https://github.com/cidix/gitpuls/compare/v2.11.0...v2.12.0
[2.11.0]: https://github.com/cidix/gitpuls/compare/v2.10.0...v2.11.0
[2.10.0]: https://github.com/cidix/gitpuls/compare/v2.9.7...v2.10.0
[2.9.7]: https://github.com/cidix/gitpuls/compare/v2.9.6...v2.9.7
[2.9.6]: https://github.com/cidix/gitpuls/compare/v2.9.5...v2.9.6
[2.9.5]: https://github.com/cidix/gitpuls/compare/v2.9.4...v2.9.5
[2.9.4]: https://github.com/cidix/gitpuls/compare/v2.9.3...v2.9.4
[2.9.3]: https://github.com/cidix/gitpuls/compare/v2.9.2...v2.9.3
[2.9.2]: https://github.com/cidix/gitpuls/compare/v2.9.1...v2.9.2
[2.9.1]: https://github.com/cidix/gitpuls/compare/v2.9.0...v2.9.1
[2.9.0]: https://github.com/cidix/gitpuls/compare/v2.8.0...v2.9.0
[2.8.0]: https://github.com/cidix/gitpuls/compare/v2.7.7...v2.8.0
[2.7.7]: https://github.com/cidix/gitpuls/compare/v2.7.6...v2.7.7
[2.7.6]: https://github.com/cidix/gitpuls/compare/v2.7.5...v2.7.6
[2.7.5]: https://github.com/cidix/gitpuls/compare/v2.7.4...v2.7.5
[2.7.4]: https://github.com/cidix/gitpuls/compare/v2.7.3...v2.7.4
[2.7.3]: https://github.com/cidix/gitpuls/compare/v2.7.2...v2.7.3
[2.7.2]: https://github.com/cidix/gitpuls/compare/v2.7.1...v2.7.2
[2.7.1]: https://github.com/cidix/gitpuls/compare/v2.7.0...v2.7.1
[2.7.0]: https://github.com/cidix/gitpuls/compare/v2.6.0...v2.7.0
[2.6.0]: https://github.com/cidix/gitpuls/compare/v2.5.2...v2.6.0
[2.5.2]: https://github.com/cidix/gitpuls/compare/v2.5.1...v2.5.2
[2.5.1]: https://github.com/cidix/gitpuls/compare/v2.5.0...v2.5.1
[2.5.0]: https://github.com/cidix/gitpuls/compare/v2.4.1...v2.5.0
[2.4.1]: https://github.com/cidix/gitpuls/compare/v2.4.0...v2.4.1
[2.4.0]: https://github.com/cidix/gitpuls/compare/v2.3.0...v2.4.0
[2.3.0]: https://github.com/cidix/gitpuls/compare/v2.2.0...v2.3.0
[2.2.0]: https://github.com/cidix/gitpuls/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/cidix/gitpuls/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/cidix/gitpuls/compare/v1.1.0...v2.0.0
[1.1.0]: https://github.com/cidix/gitpuls/compare/v1.0.4...v1.1.0
[1.0.4]: https://github.com/cidix/gitpuls/compare/v1.0.3...v1.0.4
[1.0.3]: https://github.com/cidix/gitpuls/compare/v1.0.2...v1.0.3
[1.0.2]: https://github.com/cidix/gitpuls/compare/v1.0.1...v1.0.2
[1.0.1]: https://github.com/cidix/gitpuls/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/cidix/gitpuls/releases/tag/v1.0.0
