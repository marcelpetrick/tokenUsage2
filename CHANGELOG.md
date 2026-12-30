<!--
SPDX-FileCopyrightText: 2026 Marcel Petrick

SPDX-License-Identifier: GPL-3.0-or-later
-->

# Changelog

All notable changes to tokenUsage2. Versions follow semantic versioning; the
archive schema version is noted whenever it changes, because an older build
refuses a newer archive.

## 0.17.1

### Added

- Bundle additional published OpenAI token rates for older Codex and GPT
  model IDs, along with ChatGPT and search model IDs.

### Verified

- Replay usage metadata from Codex CLI 0.180.0 and Claude Code 2.1.358. Cover
  Codex's context-only compaction updates in a regression test.

## 0.17.0

### Added

- Press `y` or `4` for calendar-year buckets and `l` or `5` for a single
  lifetime bucket. Both views support the usual metrics, groupings, breakdowns,
  account filters and exports. Use `--period year` or `--period lifetime` on
  the command line.

## 0.16.7

### Fixed

- Correct standard cost estimates for Claude Opus 5.6 and Sonnet 5.6,
  including their model-specific cache rates.
- Add standard costs for published OpenAI text-model variants and correct
  older GPT Pro and nano rates that were missing or inherited a family rate.
- Add published standard rates for earlier Claude 4-series models.

This release also includes the explicit mutation opt-out introduced in the
unpublished 0.16.6 maintenance commit.

## 0.16.6

### Quality

- Allow an explicitly marked maintenance push to skip the mutation shards.
  The normal quality, coverage, packaging and release checks still run.

## 0.16.5

### Quality

- Run mutation testing on every CI push, split into parallel shards by mutant
  name. A gate merges the shards, fails unless every mutant was checked
  exactly once and requires 80 % killed among all eligible mutants; timed-out,
  surviving and untested mutants count against the score. Releases now wait
  for that gate. The local `--mutation` stage uses the same 80 % bar.
- Show the measured mutation score in the README instead of the 60 % target.
  CI publishes the line coverage, branch coverage and mutation score of every
  `master` run as endpoint JSON on the separate `badges` branch.
- Update the pinned Ruff development tool from 0.17.7 to 0.17.8.

- Pin the exact output of fixed scenarios in golden files
  ([`tests/test_golden.py`](tests/test_golden.py)): demo frames across periods,
  groupings, metrics, themes, sizes and overlays, plus the fictional test
  home's frame, `--doctor` report, JSON and CSV exports. Substring checks could
  not notice a changed label, number or column; mutation testing showed it.

## 0.16.4

### Fixed

- Honor discovery's ignore list for archived profiles in the dashboard and
  exports. Their stored usage stays available if the path is removed from the
  ignore list.

## 0.16.3

### Fixed

- Import measured 5-hour and weekly Claude quota readings from headless
  `stream-json` output. Account-specific imports update the ongoing dashboard.

## 0.16.2

### Fixed

- Label quota percentages older than an hour as `stale`. The Today token
  total continues to track recorded requests independently.

## 0.16.1

### Fixed

- Discover Claude account e-mail and plan from the profile's `.config.json`
  and continue supporting legacy `.claude.json` profiles. Show Team and
  Enterprise as subscription plans when a personal rate-limit tier also exists.

## 0.16.0

### Added

- Press `x` or use `--redact` to show account names as `claude`, `codex` or
  `opencode` while masking e-mail addresses. Dashboard rows and account filters
  still track each account separately. Exports also mask account names.

### Fixed

- Includes the Codex and Anthropic standard-rate updates documented in 0.15.6.

## 0.15.6

### Fixed

- Restore cost estimates for OpenAI-routed GPT-6.2 Sol requests, including
  archived usage. Add GPT-6.2 Astra and GPT-6.3 Astra and refresh GPT-5.6 Sol's
  standard rates, including its `gpt-5.6` alias.
- Apply the published Claude Fable 5.2 and Mythos 5.2 input, output and cache
  rates to Anthropic-routed usage.

## 0.15.5

### Performance

- Reuse visible daily account buckets for matching current summaries when the
  snapshot is unpriced, while preserving the original path for cost views,
  ambiguous account labels and other periods.
- Include the history generator's cached blob reads and the profiler's safe
  temporary-database cleanup from 0.15.4.

## 0.15.4

### Performance

- Reuse measured Git blobs when generating the project-history chart instead of
  spawning a Git process for each unchanged file in every commit.
- Close temporary profiler databases after cold and warm samples and disable
  optional provider-status checks during repeatable profiling.

## 0.15.3

### Build

- Publish measured line and branch coverage badges from successful CI reports.
- Start automatic releases only after the quality workflow succeeds for the
  corresponding push, and build the release from that exact commit.

## 0.15.2

### Documentation

- Move the plan and documentation review into `docs/` and update their links.

## 0.15.1

### Dependencies

- Update the pinned Ruff development tool from 0.17.6 to 0.17.7.

## 0.15.0

### Added

- Press `i` for an About overlay: version, author, project and issue pages,
  the GPL-3.0-or-later licence with its no-warranty notice, the Python runtime
  (standard library only) and the pinned development tools. The text comes from
  the installed package metadata.

### Fixed

- A quota window whose reset time has passed no longer shows as `0%` used. A
  reset time alone does not prove how much of the new window is spent, so the
  bar now shows `?% reset` until the agent logs a newer observation. JSON
  exports report `used_percent: null` and `rolled: true` for such windows.
  Previously a Codex account could show free weekly quota while Codex itself
  refused work.

### Quality

- Require at least 99% line coverage and 99% branch coverage, each checked
  separately, instead of a 95% combined total. New focused tests cover the
  previously untested paths, and leaked test database connections are closed.
- Add opt-in mutation testing with mutmut (`./localPipeline.sh --mutation`),
  gated at a mutation score of at least 60%.

### Documentation

- Add [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) with C4-style context,
  container and component diagrams plus refresh and quota flows in Mermaid.
- Add README badges for the mutation gate, pytest and the latest commit.

### Dependencies

- Update the Ruff development pin from 0.17.4 to 0.17.6 and add mutmut 3.8.1
  to the development extras.

## 0.14.3

### Documentation

- Complete the full-state review handoff with the verified pipeline and release
  status, and explain how to preserve archives with invalid event timestamps.

## 0.14.2

### Fixed

- Ignore malformed Codex quota identifiers without aborting ingestion or
  dropping an otherwise valid token record.
- Keep Claude requests with unknown routes unpriced instead of assuming they
  were answered by a free local backend.
- Report invalid UTF-8 configuration files as configuration errors.
- Preserve the correct per-model long-context tier in all-time cost estimates,
  exclude future events from all-time totals, and separate colliding sessions
  and model/backend breakdown rows.
- Synchronize in-memory archive state after another dashboard commits changes.
- Reject out-of-range source timestamps and token counts before archiving them.

### Build

- Check release assets and recover incomplete releases instead of treating an
  existing tag as proof of a complete public release.

### Documentation

- Add a LinkedIn content brief explaining the measured Claude stats-cache
  duplication, tokenUsage2's request-level deduplication advantage and the
  boundaries required for an accurate public comparison.
- Correct the measured comparison's date scopes and avoid attributing the
  entire difference to duplication without per-record evidence.

## 0.14.1

### Fixed

- Price OpenAI-routed `gpt-6.1-terra` usage at its published standard token
  rates, including its 5% cache-read rate, 30-minute cache-write rate and
  per-request long-context tier above 272K prompt tokens.

### Build

- Update the exact development pins from pytest 9.1.1 to 9.2.0 and Ruff 0.17.2
  to 0.17.4.
- Update GitHub Actions setup-python from 7.0.0 to 7.1.0 and upload-artifact
  from 7.0.1 to 7.0.2; checkout 7.0.1 remains current.

### Documentation

- Synchronize current guidance with the public 0.14.0 release, replace the stale
  documentation audit and record CI/release verification.
- Add a documentation index, clarify historical benchmarks and publication
  material, and align palette, privacy and cache-reuse descriptions.
- Explain why Claude's native stats cache can be roughly twice the deduplicated
  request total, why quota percentages are not token totals and how Codex
  compaction affects native thread reconciliation.

### Quality

- Reconcile all four active Claude/Codex accounts against their current source
  logs and native counters. Every current Claude source key is archived,
  `codex-dmo` matches exactly and `codex` differs by only -0.00617% on the
  comparable post-compaction sequence; no persistent accounting gap remains.

## 0.14.0

Press `p`, find your colours, keep your favourite. Explore category palettes
instantly while the dashboard runs; your choice is restored next time.

### Added

- Press `p` to explore shuffled category palettes without restarting. Preserve
  20 distinct colours, remember the choice privately across launches and restore
  the original palette with `Shift+R`.

### Changed

- Move pause/resume from `p` to `Space`; `t` still cycles the overall theme.

### Documentation

- Highlight palette exploration in the README and regenerate the product tours
  with three consecutive `p` presses, plus GIF and MP4 versions for sharing.

### Build

- Include the dependency audit updates: setuptools 84.2.1 and Ruff 0.17.2,
  exactly pinned. The other direct development tools are already current.

### Quality

- Verify palette stability, 20-colour uniqueness, immediate redraw while paused,
  preference persistence, invalid saved values and factory reset.

## 0.13.36

### Build

- Update the exactly pinned build backend from setuptools 84.0.0 to 84.2.1
  and Ruff from 0.16.9 to 0.17.2 after checking stable, non-yanked PyPI releases.
- Confirm pytest 9.1.1, pytest-cov 7.1.0 and build 1.6.1 are already current.
  Runtime dependencies remain empty.

## 0.13.35

### Documentation

- Regenerate all three GIF product tours, their matching MP4s and the combined
  LinkedIn cut from the current renderer with synthetic, redacted data.
- Re-audit every maintained Markdown document against the current CLI, source,
  local corpus, installed agents and release workflow; replace the stale review
  report and sharpen the archived LinkedIn copy.
- Refresh the measured corpus and performance evidence for 2,135 source logs,
  3.18 GiB and a retained archive of 113,430 events.

### Quality

- Enforce top-level and ordered headings, balanced code fences, resolvable local
  links and clean trailing whitespace across root, `docs/` and `media/` Markdown.
- Verify every external documentation URL, animation canvas/frame count, MP4
  codec, dimensions and duration before release.

## 0.13.34

### Added

- Restore interactive period, grouping, breakdown, metric, account, theme,
  redaction, heatmap and refresh choices across launches from private XDG state.
- Add `Shift+R` to restore the factory view and forget saved preferences without
  touching hand-written configuration, discovery data or the usage archive.
- Add an explicitly redacted live-dashboard screenshot to the README.

### Changed

- Let explicit interactive CLI options override restored preferences, including
  `--no-redact`, while non-interactive output keeps stable factory defaults.

### Quality

- Cover private atomic state writes, corrupt and stale state, restart behavior,
  CLI and `NO_COLOR` precedence, non-interactive isolation and factory reset.

## 0.13.33

### Fixed

- Treat explicit local OpenCode and Codex routes such as Ollama and LM Studio
  as zero token-price backends instead of reporting their models as unpriced.
- Keep unknown hosted and custom providers unpriced, preserving the distinction
  between a known local route and a model whose billing cannot be inferred.

### Quality

- Verify local-route precedence, JSON unpriced totals and the real archive's
  separation between local and unknown-provider models.

## 0.13.32

### Added

- Expand the timeline's categorical palettes from 8 to 20 stable colours, so
  account, backend, model and project colours do not repeat until category 21.
- Recognize and price Claude Sonnet 5.5, Claude Haiku 5.5 and GPT-5.6 Cyber;
  apply Haiku 5.5's published higher tier per request above 100K prompt tokens.

### Changed

- Rename the timeline row to `cache%`, define it as cache reads divided by all
  prompt tokens, and render it in a neutral colour below its aligned buckets.
- Label cost timelines as `Cost per …` while retaining dollar-scaled axes and
  the explicit standard-rate-estimate qualifier.

### Fixed

- Use Claude Sonnet 5.5's $0.10/MTok cache-read price instead of allowing the
  broader Sonnet 5 rule to apply $0.20/MTok.

### Quality

- Cover 20-colour uniqueness and wraparound, cache-row semantics, cost-chart
  titles, current model matching and both sides of Haiku 5.5's tier boundary.

## 0.13.31

### Fixed

- Label both five-minute throughput values with their own `/min` unit in wide
  and narrow headers, removing ambiguity about whether the total including
  cache was a rate or a five-minute total.

### Quality

- Simulate every provider-health mapping from operational through partial
  issues and maintenance to a complete major outage and unknown status.
- Re-run the branch and full Markdown documentation reviews, synchronizing the
  plan, current audit, LinkedIn fact sheet and generated project history.

## 0.13.30

### Added

- Show separate trailing five-minute rates for total tokens including cache and
  fresh tokens (uncached input plus output), both globally and per account.
- Expose the five-minute request count, token-component totals and per-minute
  rates as structured JSON while keeping the existing total-rate field.
- Replace the combined provider-health badge with separate Claude and OpenAI
  bubbles: green when fully operational, yellow for partial issues or
  maintenance, red when all tracked components are down and grey when unknown.

### Changed

- Make total-token burn alerts state their five-minute averaging window and
  inclusion of cached tokens explicitly.

## 0.13.29

### Fixed

- Fetch full Git history in the normal CI workflow so generated-history
  verification sees the same commits and release tags as local and release
  builds.

## 0.13.28

### Documentation

- Audit every maintained document against the released CLI, configuration,
  privacy model, current reference corpus and performance measurements.
- Add a generated lines-of-code history chart, current-count table, release
  markers and an offline test-to-product-code ratio.

### Quality

- Make a stale project-history chart fail the shared local, CI and release
  pipeline so the documentation stays current with future commits.

## 0.13.27

### Fixed

- Track the current Claude and OpenAI model catalog, including Claude Opus 5.5,
  GPT-6 Sol / 6.1 Sol / Luna, OpenAI cache-write prices and the per-request
  OpenAI long-context tier.
- Attribute Codex requests to the working directory recorded for each turn and
  reconcile thread totals from a configured `sqlite_home`, choosing numbered
  state databases numerically.
- Reject non-finite scan intervals and invalid output dimensions at the command
  line instead of entering an inert loop or failing during rendering.

### Performance

- Avoid walking the complete archive on ordinary snapshot builds merely to
  defend the last-request timestamp against rare future-dated records.

### Added

- Add opt-in, non-blocking health checks for the official Claude API, Claude
  Code, Codex API and Codex CLI status components. The TUI shows a compact
  healthy badge, promotes service problems to the footer, and exposes details
  through Sources, `--doctor` and JSON output.

### Quality

- Audit the full ingestion, archive, pricing, aggregation and rendering path
  against Claude Code 2.1.292, Codex CLI 0.160.1 and their current official
  documentation.

## 0.13.26

### Quality

- Complete the October full-project repair pass and prepare the fully tested
  public release.

## 0.13.25

### Quality

- Refresh the full-state code, documentation and architecture audit after all
  reported findings were repaired and covered by regressions.

## 0.13.24

### Documentation

- Synchronize the privacy guidance and architecture plan with the completed
  full-project repair work.

## 0.13.23

### Fixed

- Reject `nan` and infinite alert thresholds and custom prices in the optional
  configuration instead of propagating invalid comparisons and estimates.

## 0.13.22

### Fixed

- Keep live and archived accounts with the same display label in separate
  timeline groups by disambiguating colliding labels with their stable ids.

## 0.13.21

### Fixed

- Represent conflicting model-to-endpoint hints as multiple endpoints and
  discover a configured physical path independently for each tool type.

## 0.13.20

### Fixed

- Reject non-finite or unrepresentable OpenCode timestamps and provider quota
  values before they can abort archive writes or dashboard rendering.

## 0.13.19

### Fixed

- Remove retained daily totals when their day or model disappears from a
  rewritten Claude stats cache, keeping the archive equal to the snapshot.

## 0.13.18

### Fixed

- Apply redaction to CLI and interactive sources reports, and buffer terminal
  escape sequences split across reads so navigation keys remain reliable.

## 0.13.17

### Fixed

- Show the selected bucket's total when its bar reaches the top of the timeline.
  The value was drawn on the row above the bar, which does not exist for the
  tallest bucket, so it was dropped instead — and in the weekly and monthly
  views the current bucket is usually the tallest one. It now sits on the bar's
  own top row.

## 0.13.16

### Fixed

- Skip an OpenCode `message` row whose `data` or `time_updated` column does not
  hold what the schema promises, instead of aborting the whole scan — and with
  it the unrelated Claude Code and Codex accounts — on the malformed row.

## 0.13.15

### Fixed

- Report a corrupt archive file or an archive directory that cannot be created
  as a plain command-line message with exit status 2, instead of letting the
  underlying database or filesystem error escape as a traceback.

## 0.13.14

### Quality

- Complete the full-state re-review after all six requested repairs, synchronize
  the user documentation and deterministic screenshot, and prepare the fully
  gated public release with no remaining HIGH or MEDIUM findings.

## 0.13.13

### Fixed

- Keep future-dated records in the archive without exposing them early in the
  active timeline bucket, current day/week/month totals, breakdown, heatmap,
  burn rate, account activity or recent-request feed.

## 0.13.12

### Fixed

- Invalidate live snapshots after rediscovery changes account metadata,
  archived status, backend labels or other discovery-derived state, even when
  the number of accounts and ingested events stay unchanged.

## 0.13.11

### Fixed

- Keep unrelated Git worktrees with the same basename in separate project
  groups by adding the shortest distinguishing parent suffix to their display
  labels. Unique project names remain unchanged.

## 0.13.10

### Fixed

- Render wholly unpriced cost totals as unavailable and prefix mixed
  priced/unpriced totals with `≥`, so a partial standard-rate estimate is never
  presented as complete. Cost timelines also mark buckets containing usage
  whose price is unknown.

## 0.13.9

### Fixed

- Treat non-finite floating token counts in malformed JSON records as zero
  instead of allowing `NaN` or infinity to terminate ingestion.

## 0.13.8

### Fixed

- Detect a same-inode transcript or rollout that was truncated and regrew past
  its previous offset by checking a constant-size sampled prefix fingerprint.
  Replacement content is re-read from the beginning while ordinary appends
  remain incremental.

## 0.13.7

### Planning

- Record the full-state review repair plan: six independently tested fixes for
  incremental ingestion, malformed token counts, incomplete prices, project
  identity, rediscovery invalidation and future-dated events, followed by a
  final review and release gate.

## 0.13.6

### Quality

- Complete the final risk review of the dependency and documentation branch
  with no Code or Architecture findings, and prepare the fully gated public
  release.

## 0.13.5

### Documentation

- Synchronize every current documentation surface with the shipped behavior:
  CLI choices now include session grouping and cost, configuration explains
  price overrides, privacy wording matches local identity decoding, and the
  architecture includes project resolution and pricing.
- Regenerate the README screenshot from deterministic demo data with the real
  0.13 renderer, and link the reproducible generator plus `review.md`.

## 0.13.4

### Documentation

- Add the requested `review.md` risk review of the post-release dependency
  branch. It reports no Code or Architecture findings, so there are no HIGH or
  MEDIUM corrections to apply.

## 0.13.3

### Build

- Update the exactly pinned Ruff development dependency from 0.16.7 to
  0.16.8. Setuptools 84.0.0, pytest 9.1.1, pytest-cov 7.1.0 and build 1.6.1
  were checked against PyPI and remain current.

## 0.13.2

### Changed

- The final review names cost consistently as a standard-rate estimate rather
  than an API-equivalent cost: OpenAI defaults come from the published
  ChatGPT Work/Codex rate card. The estimate remains explicitly separate from
  an invoice and excludes surcharges the local token records cannot identify.

## 0.13.1

### Fixed

- Project and session views now collapse nested working directories to their
  Git worktree root, map recognized Claude-created Codex scratchpads back to
  the encoded source project, and call other temporary paths `(temporary)`.
  The live feed uses the same labels. Raw archived working directories remain
  untouched, so the correction needs no migration.

## 0.13.0

### Added

- OpenAI-routed Codex and OpenCode records now use the published standard
  ChatGPT Work/Codex token rates for GPT-6 Astra, GPT-5.6 Sol/Terra/Luna,
  GPT-5.5, GPT-5.4, GPT-5.3 and GPT-5.2 families. Configured prices still win;
  local routes, unknown models and the unpriced GPT-5.3-Codex-Spark preview
  remain unpriced. The estimate excludes token-log-invisible surcharges.

## 0.12.9

### Fixed

- Small values in the breakdown and live-feed token columns now carry an
  explicit `tok` suffix instead of looking like compact values whose unit was
  lost. The `input` heading is now `fresh`, clarifying that Anthropic reports
  only input after the cache breakpoint there; cache reads and writes remain
  separate columns.

## 0.12.8

### Documentation

- Record the reproduced small-token, missing OpenAI price and false-project
  problems plus the staged repair and verification plan in `PLAN.md` before
  changing behaviour.

## 0.12.7

### Fixed

- Two builds running side by side no longer rewrite Claude's retained daily
  totals back and forth. Each build re-derived them whenever the archive held
  another build's signature, so a 0.12.0 dashboard next to 0.12.6 flipped them
  between 756 M and 775 M on every scan. The signature records the rule
  version; totals derived by a newer rule are now left alone, and those of an
  older rule are derived again once. Builds before 0.12.7 still rewrite
  foreign totals: restart running dashboards when upgrading.

## 0.12.6

### Build

- The branch-coverage gate is 95 % (was 90 %). New tests cover the error paths
  the feature tests did not reach: files that vanish or cannot be read, an
  OpenCode database without new rows, a missing stats cache, malformed Codex
  context and rate limits, an unreadable Codex state database, discovery with
  bad ports and bare logins, and panels drawn with too little room or no data.

## 0.12.5

### Changed

- Record keys and archive meta keys are spelled in one module, `keys.py`, and
  built and read back only through it. The Codex key format was built in the
  parser and taken apart in two other modules by string convention — where
  0.11.4's parser/migration mismatch came from. No behaviour change; archive
  migrations keep the historical spellings they convert from.

## 0.12.4

### Fixed

- Merging the ids of one home keeps the larger copy of a record both ids hold.
  The copy already under the new id always won, even when the old id's copy
  was larger, so the merge could lower a total; now the same keep-the-larger
  rule applies as everywhere else.

## 0.12.3

### Fixed

- The stats-cache scale no longer counts days whose transcripts cleanup had
  already cut. Claude Code removes whole transcripts, so some days after the
  first surviving one hold only part of their requests; with them in the
  measurement the scale came out too small (here 0.510 instead of 0.522, about
  17 M retained tokens too few). Days whose ratio is below half the median
  day's are now left out, and archived totals are re-derived once.

## 0.12.2

### Fixed

- A tokenusage2 that is still running when a newer build migrates its archive
  no longer keeps writing its own record formats into it. The schema was
  checked only when the archive was opened; every write now re-checks it under
  the write lock and, when a newer build owns the archive, writes nothing: the
  dashboard keeps showing what it has and says to restart with the newer
  version, and `--json`, `--csv`, `--once` and `--doctor` exit 2 with that
  reason. Opening such an archive names the build that wrote it instead of
  suggesting to move it aside. Builds before 0.12.2 cannot check this: restart
  running dashboards before upgrading.

## 0.12.1

### Fixed

- A second tokenusage2 on the same archive no longer crashes with
  `sqlite3.OperationalError: database is locked`. A scan used to hold the write
  lock from its first write to its end — seconds on the first start after an
  upgrade — and a write waited only 5 s. Scans now commit every 64 files, a
  write waits up to 30 s, and the write lock is taken before anything in memory
  changes. A locked archive is a one-line error for `--json`, `--csv`,
  `--once` and `--doctor` (exit 2); the dashboard keeps running, says the
  archive is busy and retries on its next refresh.

## 0.12.0

### Added

- The dashboard's headline shows the running version (`◆ tokenUsage2 0.12.0`),
  and so do the start-up screens while agent homes are discovered and indexed.

## 0.11.10

### Fixed

- A home taken for a copy of another no longer keeps the stats-cache scale
  measured while it had records of its own; `--doctor` could quote that scale
  for retained totals the copy no longer counts.

## 0.11.9

### Fixed

- A Codex compaction restart is recognised on the increments themselves.
  0.11.4 also counted a drop to a total without usage of its own, such as the
  zero total a compaction writes, which the upgrade to archive schema 7 cannot
  see in the archive. When the next total lay above the old one, the parser
  marked a restart the upgrade had not, and the rollout read again after the
  upgrade counted those increments twice. Parser and upgrade now give every
  increment the same key.

## 0.11.8

### Fixed

- Claude's retained daily totals are read as the UTC days they are. They were
  taken for local days, so east of UTC the first transcript's UTC day could be
  backfilled although a transcript already covered part of it, and west of
  UTC a day could be lost. The cutoff is now the first transcript's UTC day,
  each total is placed at UTC noon, and archived totals move once.

## 0.11.7

### Fixed

- Retained daily totals no longer vanish without a trace in the fresh, output
  and cost views. Their split is unknown, so these views cannot count them,
  and a month of retained history looked like a month without usage. A bucket
  whose bar is empty but that holds retained totals is now marked `░` on the
  baseline, and the legend says they appear only in the total view.

## 0.11.6

### Fixed

- The heatmap puts a request into the hour the clock showed. It counted hours
  since midnight, so on a daylight-saving day every request after the change
  landed one hour early (spring) or late (autumn).

## 0.11.5

### Fixed

- `--doctor` reconciles honestly. For Codex it compares only threads Codex
  still lists, and increments from before a thread's last compaction — which
  Codex's `threads.tokens_used` restarts without — are reported on their own
  instead of showing up as a mismatch. For Claude it no longer compares with
  the stats cache, which counts every transcript line and already supplies the
  retained totals; it shows the tokens from transcripts, the retained daily
  totals and the measured stats-cache scale.

## 0.11.4

Archive schema 7 — migrated in place; Codex rollouts are read again once.

### Fixed

- A Codex increment after a compaction is no longer at risk of being taken for
  an earlier one. Compaction restarts a thread's cumulative total, so a later
  increment could repeat an earlier total, share its key and be dropped. Each
  restart is now counted per rollout, and increments after the n-th carry
  `:r<n>` in their key; the upgrade gives archived increments the same keys.

## 0.11.3

Archive schema 6 — migrated in place; Codex rollouts are read again once.

### Fixed

- A copied Codex home (`cp -r ~/.codex ~/.codex-backup`, found by the `$HOME`
  scan) no longer counts its usage a second time. Codex record keys carried
  the account, so the same increment was a new record in every home that held
  it; they are now `(thread, cumulative total)` alone, as Claude's keys have
  no account. Copies are recorded like Claude's and shown by `--doctor`; the
  upgrade collapses increments archived under several homes.

## 0.11.2

### Fixed

- Claude's retained daily totals are no longer about twice too large. Claude
  Code's `stats-cache.json` adds up every transcript line, and a response is
  written once per content block, so the days before the first transcript
  counted most requests two or more times. The totals are now scaled by the
  ratio of deduplicated requests to cached tokens, measured on the whole days
  the cache shares with transcripts; the scale is re-measured whenever the
  cache changes, and already archived totals are corrected on the first start.

## 0.11.1

### Build

- The pinned development tools move to ruff 0.16.7 and build 1.6.1.

## 0.11.0

### Fixed

- A home reached through several spellings — a symlink, a path in a running
  agent's environment — is one account. Its id is now where the directory
  really lives, and its name comes from its steadiest spelling (config, rc
  files, default locations and the scan before the environment and running
  processes). Both used to follow whichever spelling was found first, so a
  symlinked home changed id whenever an agent started or stopped: its history
  split across two accounts, its files were read again, and its Codex records
  were counted under both ids.
- On the first start, the ids an archive holds for such a home are merged into
  its current id; Codex, OpenCode and retained-total keys are rewritten and
  records held twice are dropped.

### Changed

- Accounts found only through the environment or a running process are listed
  after the others.

## 0.10.9

### Fixed

- When the larger copy of a Claude record turns up in another home, the
  archive now moves the record to that home too. It kept the old account, so
  the record counted for one home until the next start and for the other one
  after it.

## 0.10.8

Archive schema 5 — migrated in place; Claude transcripts are read again once.

### Fixed

- Records a home shares with another are counted once per record key. The
  count grew with every re-read of a copied file (a new inode from rsync, a
  schema upgrade), so a home with records of its own was soon taken for a mere
  copy and its retained daily totals were dropped. The counts now live in the
  archive's `copies` table; the upgrade rebuilds them, and totals dropped by a
  wrong copy verdict come back.
- When the larger copy of a record turns up in another home, the bookkeeping
  follows it: the home that held the record now holds the copy.

## 0.10.7

### Fixed

- A `TZ` the system accepts no longer stops the dashboard. `TZ=:/etc/localtime`
  (common under systemd and in containers) used to exit with "unknown time
  zone"; it is now read as the zone file it names. A POSIX rule such as
  `CET-1CEST,M3.5.0,M10.5.0/3` falls back to the system zone, as an unset `TZ`
  does. Only `--tz` must still name an IANA zone.

## 0.10.6

### Build

- `localPipeline.sh` goes from a fresh clone to a verified, runnable
  `.venv/bin/tokenusage2`. It finds Python 3.14, creates `.venv` and installs
  the pinned development tools (uv when present, pip otherwise). It runs ruff
  lint and format, ShellCheck, the tests with the coverage gate and a demo
  frame. It builds sdist and wheel, installs the wheel into a clean venv and
  runs it, and checks the installed command's version. Every stage is timed;
  a summary table and a PASS/FAIL verdict close the run.
- New options `--verbose` and `--report-dir PATH`. An unknown option is
  rejected with exit status 2.
- CI and the release workflow no longer install the tools themselves; they run
  the same script. CI adds the pipeline summary to the job summary and uploads
  the stage logs.

## 0.10.5

### Documentation

- The release workflow states what it does with a push that carries several
  version bumps: it releases the newest version; the older ones stay untagged.

## 0.10.4

### Fixed

- The export confirmation never showed while an alert was active, because the
  alert replaces the footer status. A fresh notice now takes the footer for its
  ten seconds.

## 0.10.3

### Fixed

- Two exports within the same second overwrote each other; the second pair
  now gets a `-2` suffix.

## 0.10.2

### Fixed

- `--json` and `--csv` exported only as many buckets as a 160-column
  timeline fits — the terminal-size fallback when piped — which was 75 of 154
  days on a real archive. Exports now cover the whole history; `--once` still
  sizes its frame to the terminal.

## 0.10.1

### Documentation

- The hand-over: `codingWithGPT/tokenUsage2/` keeps only a README pointing to
  this repository, where all further work happens (`PLAN.md` §6; the README
  names where the project came from).

## 0.10.0

### Added

- Automatic GitHub releases: a workflow on every push to `master` releases a
  version that has no tag yet — it runs the pipeline, builds sdist and wheel,
  and creates the tag `v<version>` and a release whose notes are that version's
  section of this changelog (`scripts/release_notes.py`). A test guards that
  the current version always has a section. The README shows the latest
  release and the workflow's status as badges.

## 0.9.0

### Added

- CSV export. `--csv` prints the timeline — one row per bucket and group with
  the full token split, cost and unpriced tokens — and `e` in the dashboard
  writes the timeline and the selected bucket's breakdown as timestamped files
  to `$XDG_DATA_HOME/tokenusage2/exports`; the footer names them.

## 0.8.0

### Added

- Session drill-down: `b` cycles the breakdown through `session` too — one row
  per agent session in the selected bucket (project · short session id) with
  the time of its first and last request. `--breakdown session` and
  `--group session` work on the command line.

## 0.7.0

### Added

- Alerts: a 5 h or weekly quota at or above 90 %, and a burn rate above five
  times the typical active minute of the last seven days (never below 250k
  tokens/min). The active alert replaces the status in the footer; new alerts
  can also raise a `notify-send` desktop notification and the terminal bell.
  Each fires once per quota window or fifteen-minute burn episode. Configure
  with `[alerts]`; `--json` lists the active alerts.

## 0.6.0

### Added

- Cache-efficiency trend: a row under the timeline's dates shows each bucket's
  cache-hit share (cache reads over all prompt tokens) as a height glyph,
  green from 80 %, yellow from 50 %, red below. `--json` buckets carry
  `cache_share`.

## 0.5.0

### Added

- API-equivalent cost. A new `cost` metric (`v`) shows dollars in the header,
  the accounts table and the timeline; the breakdown gets a cost column. Claude
  requests Anthropic's API answered use Anthropic's list prices per model
  (as of 2026-06-24: Opus 5 $5/$25, Sonnet 5 $2/$10, Haiku 4.5 $1/$5 per 1M
  input/output tokens; cache reads 0.1x, writes 1.25x for 5 minutes and 2x for
  1 hour); requests a local backend answered cost nothing; other models are
  priced through `[prices."<model glob>"]` in the config. All-time cost comes
  from per-model lifetime sums, `--json` is always priced, and unpriced tokens
  are counted (`unpriced`) instead of being treated as free.

## 0.4.0

Archive schema 4 — migrated in place; Claude transcripts are read again once.

### Added

- Every request records the part of its cache write made with the 1-hour TTL
  (`cache_write_1h`), which Anthropic prices at 2x input instead of 1.25x.
  Claude Code writes most of its cache that way (measured 106M 1-hour vs 3.6M
  5-minute tokens for Opus 5), so cost estimates need the split. A re-read copy
  that knows the split replaces an archived copy of the same total without it.

## 0.3.11

### Documentation

- The README shows a screenshot of the dashboard running live in Konsole
  instead of the rendered demo frame.

## 0.3.10

### Documentation

- `PLAN.md` §6: automatic GitHub releases per version, with a release badge.

## 0.3.9

### Documentation

- `PLAN.md` §6: the delivery plan for the backlog — cache-write TTL split, cost
  estimates, cache-efficiency trend, alerts, session drill-down, CSV export —
  and why the Aider / Gemini CLI parsers are deferred.

## 0.3.8

### Changed

- Moved from `marcelpetrick/codingWithGPT` (`tokenUsage2/`) into this
  repository. Every commit was cherry-picked with its author, date and message
  and carries its own version here: 0.0.1–0.0.9 are the development steps
  before the first complete release 0.1.0. Links, badges, the CI workflow (no
  sub-directory filter or working directory any more) and a top-level `LICENSE`
  are adapted to the standalone layout.

## 0.3.7

### Documentation

- README: a performance section with the measured before/after table for
  every stage, and corrected first-start (≈2 s) and restart (≈0.2 s) figures.

## 0.3.6

### Performance

- The idle rescan that runs every refresh 17.8 → 4.6 ms. `/proc` is scanned
  incrementally — each new pid is read once, vanished pids are forgotten, and
  the 30-second rediscovery does a full rescan — and transcript files are
  walked with `os.scandir` as plain strings instead of a `Path` object per file
  per scan. A fresh full scan still yields an identical event fingerprint.

## 0.3.5

### Performance

- Snapshots 32/41/43 → 20/24/24 ms (day/week/month) on 45k events. Each
  bucket walks its own time slice instead of a bisect per event, the grouping
  key is specialised once per snapshot (project basenames memoised), bucket
  totals are merged from their group tallies, the month/week/day totals
  accumulate per account and merge, and the heatmap is sliced by day.

## 0.3.4

### Performance

- Warm start 207 → 148 ms for 45k archived events: `Event` and `Usage` are
  plain slots dataclasses (the frozen constructor was 3.4x slower and nothing
  hashes them), the archive maps tool names with a dict instead of enum calls,
  and the index takes the archive's time-ordered rows without sorting again.

## 0.3.3

### Performance

- Cold indexing 3.1–4.1 s → 1.75 s for 1.5 GB of logs. Codex writes the record
  type within the first ~100 bytes of every line, so only a 256-byte head is
  searched instead of scanning every multi-megabyte line three times; the
  parser keeps only the newest account-level rate limits instead of building
  62k quota objects; `count()` has a fast path for plain integers. A fresh full
  scan of the real home produces an identical event fingerprint before and
  after.

## 0.3.2

### Fixed

- Every snapshot re-added the entire history to get the all-time totals, so
  the cost grew with an archive that never shrinks. The event index now keeps
  per-account lifetime totals, the first transcript timestamp and the record
  count current on every change; a snapshot only walks the current week or
  month. Measured on 45k events: snapshot 69 → 34 ms (day), 78 → 44 ms (week,
  month); idle rescan 21 → 18 ms because the backfill check is O(1) now.

## 0.3.1

### Added

- `scripts/profile_app.py` times every stage the dashboard runs against the
  real home directory — cold indexing, warm start, an idle rescan, a snapshot
  per period, rendering and the JSON export — first without instrumentation,
  then under cProfile. Baseline on 1.5 GB of logs (45k events): cold index
  4.1 s, warm start 207 ms, idle rescan 21 ms, snapshot 69–79 ms, render 1.9 ms.

## 0.3.0

Archive schema 3 — migrated in place on first start.

### Fixed

- Backend labels were decided once at ingest and stored, so a `[backends]`
  config change or a newly discovered launcher never relabelled history. The
  archive now stores only what the log says (`route`: whether Anthropic's API
  answered, the Codex `model_provider`, the OpenCode `providerID`), and labels
  are resolved when displaying, cached per model.

## 0.2.0

Archive schema 2 — schema-1 archives are migrated in place on first start.

### Fixed

- A copied Claude home (for example `~/.claude-backup`, which the `$HOME` scan
  finds) counted every message a second time, because message keys included
  the account. Keys are now `(message.id, requestId)` across all homes; the
  migration rewrites old keys and drops the duplicates.
- Duplicates are recorded per pair of homes. A home whose records are mostly
  counted elsewhere is treated as a copy, so its retained daily totals from
  `stats-cache.json` are skipped too. `--doctor` reports both.

## 0.1.2

### Fixed

- Helper processes were counted as running agent sessions: the same `codex`
  and `claude` binaries also run `codex app-server`, `codex mcp-server`,
  `claude mcp serve`, `login`, `doctor` and similar. The subcommand is now
  checked (skipping option values such as `-c key=value`).

## 0.1.1

### Fixed

- A request stamped exactly at a local midnight landed in the newest bucket
  instead of its own day, and in the wrong heatmap cell: the `+ 1e-9` nudge used
  for the bucket lookup vanishes in float precision at epoch magnitudes. Buckets
  are now found with `bisect_right`.

## 0.1.0

- First release: live btop-style dashboard for Claude Code, Codex CLI and
  OpenCode token usage across every auto-discovered local account, with daily,
  weekly and monthly views, a SQLite archive (schema 1), `--once`, `--json`,
  `--doctor` and `--demo`.
