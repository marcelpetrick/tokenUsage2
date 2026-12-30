<!--
SPDX-FileCopyrightText: 2026 Marcel Petrick

SPDX-License-Identifier: GPL-3.0-or-later
-->

# tokenUsage2 — plan

## Maintenance and performance investigation (December 2026)

1. **Done:** published v0.15.3 at `909f586`, after CI run 48871295182 and
   release run 48871516280 passed. Both release artifacts passed SHA-256
   verification and the public wheel was installed locally. The original
   checkout's unpublished work was preserved.
2. **Measured:** on 11 December 2026, a temporary archive covering 2,159 source
   files (6,673 MiB read; 149,732 retained events) took 68.6 s for a cold scan,
   2.66 s for warm start and 49.7 ms for an unchanged rescan. Median snapshots
   took 309–381 ms, a 160 × 48 render took 7.9 ms and JSON export 3.7 ms
   (`scripts/profile_app.py --repeat 3 --top 8`, provider status disabled).
3. **Verified improvements:** the Git-history check reread unchanged blobs before its
   cache lookup. Caching reduced a same-checkout check from 104.7 s to 9.88 s
   with byte-identical generated output. A paired benchmark over a separate
   297,583-event archive backup measured daily account snapshots at 290.8 ms
   before and 254.8 ms after (median CPU time, seven interleaved samples). After
   limiting the optimization to daily views, another paired run measured
   331.8 ms versus 302.2 ms for daily, 453.6 versus 454.6 ms for weekly and
   460.6 versus 456.7 ms for monthly; complete snapshots matched in each pair.
   Timings were collected under varying system load. Cold ingestion remains
   dominated by source reading and JSON decoding.
4. **Verified locally:** targeted equivalence tests and the complete
   non-mutation pipeline passed for the performance candidate: 479 tests, 99.56% line coverage,
   99.29% branch coverage and a clean-wheel smoke check. The history check took
   3.7 s in that run; differences in machine load limit direct time comparisons.
5. Push only after the final gate; verify the exact commit in CI, the public
   release and locally installed wheel. See the latest GitHub release and CI
   run for publication evidence. Cold scans remain the largest measured cost.

## Full-state review (7–8 November 2026)

Review source, architecture, tests and Markdown for up to twenty confirmed,
ranked findings. The twelve confirmed findings and their repairs are recorded in
[`docs/full_state_review_2026-11-07.md`](full_state_review_2026-11-07.md).
The local pipeline passed all 12 stages with 421 tests and 98.94% branch
coverage. [CI](https://github.com/marcelpetrick/tokenUsage2/actions/runs/42497828837)
and the [release workflow](https://github.com/marcelpetrick/tokenUsage2/actions/runs/42497828970)
passed for `734d051`, publishing v0.14.2 with both artifacts.
Already archived invalid timestamps are preserved and reported as actionable
errors rather than discarded; those archives still need maintainer-assisted
recovery before they can be displayed.

A live, read-only terminal dashboard (in the spirit of btop, abtop and
AgentWhileTrue) that shows how many tokens every local coding agent burns,
per tool, per account and per backend, with daily, weekly, monthly, yearly and lifetime views.

See the [latest release](https://github.com/marcelpetrick/tokenUsage2/releases/latest)
for its verified version. Press `i` for the About overlay and `p` to explore saved category palettes;
`Space` pauses/resumes refresh and `t` changes the overall theme. Start with the
[documentation index](README.md) for current guides and historical records.

The 0.14.3 handoff corrects the review's stale next steps and documents how to
preserve an archive with an invalid timestamp. The full local pipeline passed
all 12 stages with 421 tests and 98.94% branch coverage.

## 1. What [`tokenUsage`](https://github.com/marcelpetrick/codingWithGPT/tree/master/tokenUsage) does today (review)

`tokenUsage` is a one-shot report pipeline:

1. `run-token-overview.sh` downloads the third-party *Token Use* binary
   (latest release, checksum file from the same release), runs its
   `doctor`/`overview`, and times each stage.
2. `render-overview.py` turns Token Use's overview JSON into a static HTML bar
   chart per tool.
3. `render-yearly.py` queries Token Use's private `archive.db` (`calls` table)
   and renders a 12-month HTML/CSV/JSON report.
4. `render-linkedin.py` renders a poster from Claude's `stats-cache.json` and
   Codex's `state_5.sqlite` `threads.tokens_used`.

Findings that shape tokenUsage2:

| # | Finding | Consequence for tokenUsage2 |
|---|---------|-----------------------------|
| 1 | Only `~/.claude` and `~/.codex` are read; a second `CODEX_HOME` (a company account) is invisible. | Auto-discover every home: `$HOME` scan by content markers, `CLAUDE_CONFIG_DIR`/`CODEX_HOME` from the environment **and** from shell rc files, plus a config file. Nothing machine-specific is hardcoded. |
| 2 | Claude records routed to Ollama or proxies are counted as "Claude" without distinction. | Classify the backend per request: `requestId` `req_…` means the Anthropic API; model → host mapping is recovered from `ANTHROPIC_BASE_URL` launchers in shell rc files. |
| 3 | `render-yearly.py` depends on the internal schema of a third-party binary that is downloaded as "latest" (the checksum comes from the same release, so it detects corruption, not tampering). | Zero runtime dependencies; parse the tools' own files directly. |
| 4 | `render-linkedin.py` hardcodes `unavailable=(5, 6)` and the "May–June" wording — correct for the 2026 snapshot only. | Retained-but-unsplit history is detected from the data and drawn hatched. |
| 5 | `render-overview.py` crashes on an empty `by_tool` (`max()` of nothing) and divides by zero when every total is 0. | Every renderer is tested with empty data. |
| 6 | Codex usage is attributed to the month the *thread started*. | Attribute every request to its own timestamp. |
| 7 | Snapshot only: Claude deletes transcripts after its cleanup period, so history is lost between runs. | Keep an own SQLite archive that is appended incrementally; history survives transcript cleanup. |
| 8 | No tests, no CI. | pytest + coverage gate, ruff, GitHub Actions, one `localPipeline.sh` for local and CI. |

## 2. Data sources (verified on a real machine)

| Tool | Where | Record | Dedup rule |
|------|-------|--------|------------|
| Claude Code | `<home>/projects/**/*.jsonl` | `type=assistant`, `message.usage` | The same message is written once per content block and streaming copies carry `output_tokens: 0`: key `(message.id, requestId)`, keep the **largest** copy. |
| Claude Code | `<home>/stats-cache.json` | `dailyModelTokens` | Only for days before the first surviving transcript; split unknown → drawn hatched. |
| Claude Code | statusline snapshots (`*rate-limit*.json`, `$XDG_STATE_HOME/*/quota/claude.json`) | 5h / 7d `used_percentage` | Newest `updated_at` wins. |
| Codex CLI | `<home>/sessions/**/rollout-*.jsonl`, `archived_sessions/` | `event_msg/token_count` with `info` | Rate-limit refreshes repeat the same cumulative total: key `(thread, cumulative total)`, value `last_token_usage`. The newer `token_usage_record` stream is ignored — its cumulative totals do not line up with `token_count`, and `token_count` matches Codex's own `threads.tokens_used`. |
| Codex CLI | same events | `rate_limits.primary/secondary` | Per account, newest observation wins. |
| Codex CLI | `<home>/auth.json` | `id_token` JWT claims | e-mail + plan only; tokens are never stored or shown. |
| OpenCode | `$XDG_DATA_HOME/opencode/opencode.db` | `message.data.tokens` | message id. |
| Provider health (opt-in) | Official Claude and OpenAI Statuspage component feeds | Claude API / Claude Code and Codex API / CLI component states | Cached for the configured refresh interval; bounded background requests never block rendering. |

Token semantics are normalised to *fresh input / cache read / cache write /
output (reasoning is a subset of output)*. Codex's `input_tokens` includes the
cached part and is split accordingly.

## 3. Ideas — what the dashboard can show

Implemented across releases (✓) and backlog (·):

- ✓ Header: clock, trailing five-minute total rate including cache and fresh
  input/output rate, each explicitly labelled `/min`, plus today / week / month /
  all-time totals.
- ✓ Accounts panel: one row per discovered account — tool, label, identity
  (e-mail, redactable), plan, today/week/month, 24 h sparkline, last activity,
  **live quota bars** (5 h and weekly) with reset countdown.
- ✓ Timeline: stacked bars for days, ISO weeks, months and calendar years,
  plus a single lifetime bar. Colours group usage by account, tool, backend,
  model or project with 20 colours before repetition. The cursor selects a
  bucket and scrolls back through history.
- ✓ Breakdown of the selected bucket by model, project, session, backend,
  account or tool: calls, fresh input, cache read, cache write, output, total,
  cost and share bar.
- ✓ Live feed: the newest requests with model, project and token split;
  just-arrived rows are highlighted.
- ✓ Heatmap: hour-of-day × weekday over the last four weeks.
- ✓ Metrics: raw total (incl. cache), fresh (input+output), output and
  standard-rate cost estimate.
- ✓ Sources overlay / `--doctor`: discovered homes, how each was found, file
  and event counts, archive path, backend hints, quota freshness, and
  reconciliation against Codex `threads.tokens_used` and Claude `stats-cache`.
- ✓ `--once` (one frame to stdout), `--json` (machine-readable snapshot),
  `--demo` (synthetic data for screenshots and tests).
- ✓ Standard-rate cost estimate with built-in provider rates and editable
  overrides (0.5.0, expanded in 0.13.0).
- ✓ Cache reuse trend: neutral cache-read / prompt-token share per bucket,
  aligned below the timeline rather than presented as a health score (0.6.0,
  clarified in 0.13.32).
- ✓ Durable interactive view preferences in private XDG state, with CLI
  precedence and a `Shift+R` factory reset that leaves user configuration and
  usage data untouched (0.13.34).
- ✓ Interactive category palettes: `p` explores shuffled arrangements of 20
  colours, saved across launches; `Space` pauses/resumes and `t` changes themes
  (0.14.0). The plain theme stays uncoloured.
- ✓ Threshold notifications: quota ≥ 90 %, unusual burn rate (0.7.0).
- ✓ Per-session drill-down (0.8.0).
- ✓ CSV export of the current view (0.9.0).
- ✓ A GitHub release per version, with a README badge (0.10.0).
- ✓ Opt-in, non-blocking Claude/OpenAI provider-health bubbles, doctor detail
  and JSON output; each bubble independently shows operational, partial-issue,
  complete-outage or unknown state (0.13.27, split in 0.13.30).
- · Aider / Gemini CLI / other agents as further parsers.

## 4. Architecture

```
discover.py  → Account list + backend hints (env, $HOME scan, rc files, config.toml)
procscan.py  → running agents, their homes/backends and per-account process counts
parsers.py   → pure line/row → Event functions per tool
store.py     → SQLite archive (files, events, quotas, accounts), upsert-with-max
ingest.py    → incremental tail of append-only JSONL, OpenCode watermark, backfill
projects.py  → display-time Git roots, Claude scratchpads and temporary labels
pricing.py   → provider-gated standard rates plus configured overrides
provider_status.py → bounded background checks of official service components
aggregate.py → buckets (DST-safe local midnights), tallies, account summaries
render.py    → cell canvas → ANSI/plain frame, themes, saved palette permutations, panels
about.py     → About overlay text from the installed package metadata
tui.py       → alternate screen, cbreak keys, resize, refresh loop
preferences.py → private atomic XDG view state and factory reset
cli.py       → TUI, --once, --json, --csv, --doctor and --demo
history_chart.py → reproducible Git-history metrics, SVG and current-count table
```

Python 3.14, standard library only (`sqlite3`, `tomllib`, `zoneinfo`,
`termios`). Rendering is plain ANSI text like AgentWhileTrue, so frames are
testable as strings.

## 5. Delivery

1. Plan (this file).
2. Package skeleton, discovery, parsers, archive + ingestion, aggregation,
   renderer, TUI + CLI — one commit each, each with tests.
3. `localPipeline.sh` (ruff, format, pytest with a coverage gate, smoke run,
   wheel build) and a GitHub Actions workflow running the same script.
4. README with badges and a screenshot rendered from `--demo`.

## 6. Backlog plan (0.4 → 0.9)

The open ideas from §3, in delivery order — one commit and one version each:

| Version | Item | Approach |
|---------|------|----------|
| 0.4.0 | Cache-write TTL split | Claude Code writes most of its cache at the 1-hour TTL (2× the input price) and the rest at 5 minutes (1.25×) — measured 106M vs 3.6M tokens for Opus 5, 15.5M vs 5.2M for Sonnet 5. Record the 1-hour share per request (archive schema 4; Claude transcripts are re-read once) so costs can be exact. |
| 0.5.0 | Standard-rate cost estimate | A price table per model glob in USD per 1M tokens (input, output, cache read, cache write 5 m / 1 h). It began with Anthropic defaults; 0.13.0 added provider-gated OpenAI Work/Codex rates. Requests answered by a local backend cost nothing unless config supplies an override. Metric `cost` (`v`) and the breakdown cost column use per-model and pricing-tier lifetime sums. Retained daily totals stay unpriced — their split is unknown. |
| 0.6.0 | Cache-efficiency trend | A row under the timeline bars: the cache-read share of prompt tokens per bucket. |
| 0.7.0 | Alerts | Quota ≥ 90 % (configurable) and a burn rate far above the typical active-minute rate of the last seven days — shown in the status line, optionally through `notify-send` and the terminal bell; each alert fires once per quota window or burn episode. |
| 0.8.0 | Session drill-down | `session` as a breakdown dimension: project · session id with first and last request. |
| 0.9.0 | CSV export | `--csv` (timeline rows to stdout) and `e` in the dashboard (timeline and breakdown files under `$XDG_DATA_HOME/tokenusage2/exports`). |
| 0.10.0 | Releases | A GitHub Actions workflow on every push to `master`: when `version.py` names a version without a `v<version>` tag, it runs the pipeline, builds sdist and wheel, and creates the tag and a GitHub release whose notes are that version's `CHANGELOG.md` section. A release badge in the README shows the newest one. |
| 0.10.1 | Hand-over | `codingWithGPT/tokenUsage2/`, where the project started, keeps only a README that points here and says that all further work happens in this repository; its CI workflow goes with the code. |
| — | Aider / Gemini CLI | Deferred: no Gemini CLI data exists on the development machine and the only Aider history holds no token lines (a local model), so no parser could be verified against real records. |

## 7. Data-correctness repair plan (September 2026)

Status legend: ☐ pending · ◐ in progress · ☑ verified and committed.

The 0.12.7 dashboard was reproduced against the real archive on 2026-09-16.
The selected day's project breakdown proved three separate issues:

- Claude rows showed bare small values such as `512` and `872` under `input`.
  These are correct fresh-token counts—Anthropic reports cached prompt tokens in
  separate fields—but the absent unit and the generic heading make them look
  truncated next to values such as `662k`.
- Codex records for `gpt-5.6-sol` via `openai` were wholly unpriced, leaving
  `26,406,455` tokens for `DividendenDackel` and `690,684` for
  `gitAnimationImrprovement` with a `—` cost. The resolver only contains
  built-in Anthropic rates.
- Project grouping uses the basename of the raw request working directory.
  That produced `src` for a nested directory, `cat` for a Claude-created Codex
  scratchpad, and `tmp` for unattributed temporary work.

| Version | Status | Work | Acceptance evidence |
|---------|--------|------|---------------------|
| 0.12.8 | ☑ | Record this execution plan and the real-data baseline before changing behaviour. | Plan, version and changelog are committed together. |
| 0.12.9 | ☑ | Make token-table semantics explicit: label fresh input accurately and append an exact `tok` unit below the compact `k` threshold. | 43 rendering tests pass; helper coverage proves `512tok`, `872tok` and threshold behaviour; real `--once` shows `532tok` and `872tok` under `fresh`, with all 160 columns intact. |
| 0.13.0 | ☑ | Add provider-gated OpenAI standard token rates for the priced Codex/Work models, while preserving config overrides and leaving local, unknown and research-preview models unpriced. | 80 focused tests pass; every OpenAI model in the real archive resolves to a rate; `DividendenDackel` now shows `$14.256092` and `gitAnimationImrprovement` `$0.593018`, both with zero unpriced tokens. |
| 0.13.1 | ☑ | Resolve project labels to Git worktree roots, map recognized Claude scratchpads back to their source project, and label other temporary paths `(temporary)`. | 81 focused tests pass; real totals are preserved while `src`, `frontend` and `cat` merge into `x-clone-starter`, `gitAnimationImrprovement` resolves to its `codingWithGPT` worktree, and bare `tmp` becomes `(temporary)`. |
| 0.13.2 | ☑ | Review all changes, update user documentation, run focused tests and the full local pipeline, reproduce against the real archive, and prepare the release. | Risk review has zero findings; all 11 pipeline stages pass with 301 tests and 99.41% coverage; the clean-wheel and real-archive assertions pass; release workflow run 35149420481 published `v0.13.2` with both artifacts. |

Implementation rules for this repair:

1. Each row above is one atomic commit and carries its own version/changelog
   entry, matching the repository's release contract.
2. Update this table in the corresponding implementation commit with the exact
   evidence obtained; do not mark work complete based only on inspection.
3. Built-in prices apply only when the recorded route is `openai`. User
   `[prices]` entries keep precedence. Extra fees that cannot be derived from
   local token logs (for example fast mode or regional processing) are stated
   as exclusions rather than guessed.
4. Project canonicalisation is display-time only: preserve raw working
   directories in the archive, perform no destructive migration, and fall back
   safely when a historical path no longer exists.

## 8. Post-release dependency and source review

| Version | Status | Work | Acceptance evidence |
|---------|--------|------|---------------------|
| 0.13.3 | ☑ | Run the `updateDependencies` audit, update stale exact pins, and run the complete repository gate. | PyPI reports only Ruff stale (`0.16.7` → `0.16.8`); all 11 pipeline stages pass with 301 tests, 99.41% coverage and a verified 0.13.3 wheel. |
| 0.13.4 | ☑ | Run `reviewBranch`, store its report in `review.md`, then fix every HIGH or MEDIUM finding in separate atomic, versioned commits and re-review. | The formal `origin/master...HEAD` review reports zero Code or Architecture findings; no HIGH or MEDIUM fix commit is required. |
| 0.13.5 | ☑ | Audit and update all Markdown and other repository documentation against the current behavior, commands, versions and release process. | README CLI/config/privacy/release text, architecture and feature plan, changelog, review link, screenshot generator and synthetic dashboard image are synchronized with 0.13 behavior. |
| 0.13.6 | ☑ | Run the final source/documentation review and complete pipeline, then push and verify the public release and artifacts. | Final `origin/master...HEAD` review reports zero Code or Architecture findings; all 11 pipeline stages pass with 301 tests, 99.41% coverage and a clean 0.13.6 wheel; real-archive assertions pass for units, pricing, projects and preserved totals. Public workflow evidence necessarily follows this commit and is reported in the release handoff. |

## 9. Full-state review repair plan (September 2026)

The post-release full-state review reproduced six defects outside the earlier
branch-diff scope. Each fix below is isolated, regression-tested, versioned and
committed before the next begins.

| Version | Status | Finding and work | Acceptance evidence |
|---------|--------|------------------|---------------------|
| 0.13.7 | ☑ | Record and review this implementation plan before changing behavior. | Six blocking findings are mapped to independent versions, tests and a final release gate. |
| 0.13.8 | ☑ | #1: detect a same-inode log that was truncated and regrew past its old offset instead of resuming inside replacement content. | A constant-size beginning/middle/tail checkpoint distinguishes a normal append from rewritten prefix content; all 44 ingestion tests pass, including a same-inode replacement larger than the saved offset. |
| 0.13.9 | ☑ | #2: treat non-finite floating token counts as malformed input rather than crashing ingestion. | Parser coverage proves positive finite floats still truncate as before while `NaN`, positive infinity and negative infinity become zero; all 22 parser tests pass. |
| 0.13.10 | ☑ | #3: distinguish complete, partial and wholly unavailable standard-rate cost estimates everywhere they are rendered. | Rendering tests prove complete `$`, partial `≥$`, wholly unavailable `—`, and an unpriced timeline marker across headers, accounts and breakdowns; all 101 focused rendering, aggregation, CLI and export tests pass. |
| 0.13.11 | ☑ | #4: keep distinct projects with the same basename separate while retaining concise display labels. | Resolver coverage proves two unrelated `shared` worktrees render as `work/shared` and `personal/shared`, while all existing unique, nested, scratchpad and temporary cases remain unchanged; all 25 project and aggregation tests pass. |
| 0.13.12 | ☑ | #5: invalidate live snapshots when rediscovery changes account metadata or other discovery-derived labels. | A loop-level regression proves a manual rescan redraws a renamed account despite unchanged account count and event generation; LiveSource coverage proves rediscovery advances its generation; all 15 live/TUI tests pass. |
| 0.13.13 | ☑ | #6: exclude future-dated records from current buckets, summaries, activity and the live feed. | Boundary coverage proves an event exactly at `now` is visible while later same-day and later-week records stay out of current buckets, breakdown, summaries, heatmap, burn rate, activity and feed; all 21 aggregation tests pass. |
| 0.13.14 | ☑ | Re-run the full-state review, update documentation, execute the complete pipeline, reproduce the repaired cases and publish the release. | Full-state review finds no HIGH or MEDIUM issues; all 11 pipeline stages pass with 307 tests, 99.38% coverage and a clean 0.13.14 wheel; 55,629 real events confirm complete observed OpenAI pricing and corrected project labels. Public workflow evidence necessarily follows this commit and is reported in the release handoff. |

Implementation invariants:

1. Archive history remains append-preserving and raw events are never migrated
   merely to change presentation.
2. Incremental ingestion remains fast for normal appends; replacement detection
   must not hash entire multi-gigabyte logs on every refresh.
3. Unknown prices are never presented as zero or silently folded into a
   seemingly complete estimate.
4. Display labels may be disambiguated, but grouping identity must remain stable
   for every snapshot.

## 10. Branch-review repair plan (September 2026)

A whole-repository `reviewBranch` pass on the released 0.13.14 source reported
two MEDIUM findings, both reproduced from the command line. Each fix is
isolated, regression-tested, versioned and committed on its own.

| Version | Status | Finding and work | Acceptance evidence |
|---------|--------|------------------|---------------------|
| 0.13.15 | ☑ | #1: normalize an unopenable or corrupt archive into the reported store error instead of a raw traceback. | Store coverage proves a junk archive file and an uncreatable archive directory raise `StoreUnusableError`; a CLI regression proves the corrupt case exits 2 with the rebuild instruction and no traceback. |
| 0.13.16 | ☑ | #2: tolerate an OpenCode row whose `data` column is not text, instead of aborting the whole scan. | Parser coverage proves a `None`, integer or float column is skipped like any other unreadable record; ingestion coverage proves a scan over a database holding such rows still reports no problem, keeps the Claude and Codex accounts, and leaves the watermark on the newest integer timestamp. |

## 11. Full project review repair plan (October 2026)

The full code, documentation and architecture review found nine reproducible
implementation defects plus an outdated audit. Each behavior change has a
focused regression and a version entry; the final release runs the complete
local gate again.

| Version | Status | Finding and work |
|---------|--------|------------------|
| 0.13.18 | ☑ | Redact account identities and preserve split terminal key input. |
| 0.13.19 | ☑ | Reconcile removed Claude stats-cache days with retained archive totals. |
| 0.13.20 | ☑ | Reject invalid OpenCode timestamps and quota values. |
| 0.13.21 | ☑ | Preserve ambiguous endpoint hints and shared multi-tool paths. |
| 0.13.22 | ☑ | Keep colliding live and archived account labels in separate groups. |
| 0.13.23 | ☑ | Reject non-finite configured thresholds and prices. |
| 0.13.24 | ☑ | Synchronize user and architecture documentation with the repairs. |
| 0.13.25 | ☑ | Refresh the full-state audit against the repaired project. |
| 0.13.26 | ☑ | Run the complete release gate and prepare the public release. |

## 12. Current CLI compatibility and performance audit (October 2026)

The full request path was rechecked against current local data, installed CLIs
and official provider documentation. The archive format stays unchanged: the
needed corrections are parser context, discovery and display-time pricing.

| Version | Status | Finding and work |
|---------|--------|------------------|
| 0.13.27 | ☑ | Add current Claude/OpenAI model prices, OpenAI cache writes and exact per-request long-context tiers; follow Codex `turn_context.cwd`; honor `sqlite_home`; validate CLI numeric edges; remove the normal-frame full-archive last-request scan; and add opt-in background health checks for the official Claude API / Claude Code and Codex API / CLI components. |
| 0.13.28 | ☑ | Audit every maintained document, replace stale performance/privacy claims, and add a reproducible project-history chart with release markers and an offline test-to-product-code ratio; make stale generated history fail the shared local/CI/release gate. |
| 0.13.29 | ☑ | Fetch complete Git history in the normal GitHub Actions checkout and cover that maintenance requirement with a regression test. |
| 0.13.30 | ☑ | Distinguish five-minute total-token throughput including cache from fresh input/output throughput in the header, account table, alerts and JSON; split provider health into independently coloured Claude and OpenAI bubbles. |
| 0.13.31 | ☑ | Label both header throughput values explicitly as per-minute rates in wide and narrow layouts; simulate every provider-health severity mapping and refresh all maintained documentation. |
| 0.13.32 | ☑ | Expand grouping palettes to 20 colours; define the neutral cache-read / prompt share; label cost charts correctly; and cover current provider model IDs, including Sonnet 5.5 cache pricing and Haiku 5.5's per-request long-prompt tier. |
| 0.13.33 | ☑ | Complete the real-model audit by pricing explicit local OpenCode/Codex routes at zero while leaving unknown hosted providers visibly unpriced. |
| 0.13.34 | ☑ | Persist interactive view choices in private XDG state, add a `Shift+R` factory reset and document the behavior with a redacted live screenshot. |
| 0.13.35 | ☑ | Regenerate all GIF/MP4 tours from the current renderer and re-audit every Markdown surface with structural regression coverage. |

Compatibility evidence:

- Claude Code 2.1.296 transcript usage fields, statusline quota snapshots and
  current model families remain covered. Claude 4.6+ long context uses standard
  rates except Haiku 5.5's published tier above 100K prompt tokens; service-tier,
  geography and non-token tool extras remain explicit standard-rate-estimate
  exclusions.
- Codex CLI 0.162.0 `token_count` records reconcile with
  `threads.tokens_used`. The parallel `token_usage_record` stream is still not
  added because it does not reconcile with that authoritative total.
- OpenCode 1.15.4 message rows remain covered, including malformed-column
  tolerance and explicit local-provider pricing.
- Current Codex per-turn working directories and configurable SQLite state
  location are covered by focused regressions.
- On the current 3.18 GiB source corpus (2,135 log files), the 2026-10-11
  reference run measured a 21.7 s cold index, 1.85 s warm start, 39 ms idle
  rescan, 204–275 ms snapshots and a 6.5 ms 160 × 48 render. The retained
  archive held 113,430 events.
- The complete release gate passes with 384 tests, 99.00% branch coverage,
  lint/format/ShellCheck, smoke rendering, package builds, a clean-wheel render
  and the installed 0.13.35 version check.

## 13. Release communication and maintainer handoff (October 2026)

The v0.13.35 release is public. Its communication material uses the narrower,
verifiable category **local-first observability for coding agents** rather than
implying semantic agent evaluation or prompt inspection.

| Status | Work | Acceptance evidence |
|--------|------|---------------------|
| ☑ | Review the existing LinkedIn fact sheet and archived quick post without modifying either source document. | The review identifies the evergreen facts, the historical limitations of the old post and the audience-specific launch message. |
| ☑ | Add release positioning, current launch copy, audience-specific hashtags and follow-up topics. | [`docs/LI_release_positioning_01335.md`](LI_release_positioning_01335.md) and [`media/LI_release_post_01335.md`](../media/LI_release_post_01335.md) are committed separately from the software release. |
| ☑ | Preserve the review findings and claim boundaries as an auditable record. | [`docs/LI_review_findings_01335.md`](LI_review_findings_01335.md) distinguishes verified, qualified, rejected and unprovable claims and links its repository and publishing evidence. |
| ☑ | Add durable contributor guidance for future coding agents. | [`AGENTS.md`](../AGENTS.md) records the product invariants, validation matrix, documentation/media workflow and atomic release discipline. |

Communication invariants:

1. Describe total and fresh throughput as trailing five-minute averages per
   minute; total includes cache traffic and must not be equated with new work.
2. Call `cache%` a cache-reuse share, not a health or quality score.
3. Call cost a standard-rate estimate and keep unknown hosted prices visibly
   unknown.
4. Describe provider badges as public-status context, not authenticated
   end-to-end checks of a user's API access.
5. State the privacy boundary precisely: agent-tool sources are read-only,
   tokenUsage2 retains its own usage metadata, and optional status checks are
   the only default-disabled network feature.

## 14. Interactive category palettes (0.14.0)

Plan reviewed against the renderer, keyboard controller and private preferences:

1. Reassign `p` to explore reproducible shuffled arrangements of the existing
   20 category colours; move pause/resume to `Space` and keep `t` for themes.
2. Apply the palette consistently to timeline, legend and matching breakdown
   without changing category identity, aggregation or archived events.
3. Persist the palette in private view state, validate saved values, preserve
   stable non-interactive defaults and restore palette zero with `Shift+R`.
4. Cover keyboard controls, redraws, palette uniqueness/stability, persistence,
   invalid state and reset; synchronize help, README, version and changelog.
5. Run focused regressions and the mandatory local pipeline, then review the diff.

Review: bounded cached permutations keep random generation outside the per-cell
render path. Consecutive palettes change the first category's colour, retain all
20 unique styles and leave the plain theme uncoloured. Existing state files
without a palette field retain the original colours.

Validation: all 90 focused tests passed. The full `./localPipeline.sh --noRun`
gate passed all 12 required stages with 400 tests, 99.00% coverage, Ruff lint
and formatting, ShellCheck 0.11.0, generated-history checks, demo rendering,
package builds and a clean-wheel smoke check for 0.14.0. Final diff review
found no additional issues; no archive or source-data changes are needed.

Completed release preparation for 0.14.0:

- Audit every direct build/development pin against PyPI: setuptools 84.2.1 and
  Ruff 0.17.2 replace 84.0.0 and 0.16.9 in a separate 0.13.36 dependency commit.
  Pytest 9.1.1, pytest-cov 7.1.0 and build 1.6.1 remain current; no runtime
  dependencies are introduced.
- Promote palette exploration near the top of the README, in release notes and
  the current fact sheet; retain the dated 0.13.35 launch copy as history.
- Regenerate the synthetic tours through the production renderer, showing three
  successive palette changes, and add dedicated 0.14.0 announcement copy.
- Published only 0.14.0 from master at `5693a8f` after the full gate passed.
  [CI](https://github.com/marcelpetrick/tokenUsage2/actions/runs/39929687832) and
  [release workflow](https://github.com/marcelpetrick/tokenUsage2/actions/runs/39929687857)
  both succeeded. The public stable tag points to that commit; wheel/source
  downloads and their GitHub SHA-256 digests were verified.

Media verification: GIF frame counts are 12 / 8 / 9 for tour / groupings /
exploration. All four MP4s are H.264 at 720 × 900; the combined cut is 42.8 s.
The palette frame was visually inspected, and generation enforces fictional,
redacted identities through the production renderer.


## 15. Documentation synchronization after 0.14.0

Audited all repository Markdown against the public release and current source.
Added a current/historical documentation index, refreshed the documentation
review, recorded successful release/CI runs, and aligned contributor guidance,
publication facts, keyboard controls, privacy and cache-reuse descriptions.
Historical release measurements and launch claims remain explicitly dated.

Documentation checks: all three `tests/test_docs.py` tests pass and
`git diff --check` is clean. This is documentation-only work; 0.14.0 remains
the current software version and the public release artifacts remain unchanged.

## 16. Dependency, pricing and accounting audit (November 2026)

Status legend: ☐ pending · ◐ in progress · ☑ verified and committed.

| Status | Work | Acceptance evidence |
|--------|------|---------------------|
| ☑ | Audit every repository dependency against its authoritative registry and update stale exact pins. | Commit `fa890f0` updates pytest 9.2.0, Ruff 0.17.4, setup-python 7.1.0 and upload-artifact 7.0.2; the dependency gate passed all 12 required stages with 400 tests and 99.00% coverage. |
| ☑ | Inventory recent tool/model/backend combinations and price every model with definitive published standard rates. | `gpt-6.1-terra` was the only recent hosted model missing a definitive rate and now has its official standard/cache/long-context rates plus a regression; an unverifiable custom Gemma ID remains unpriced. Recent monthly usage now has no unpriced tokens. |
| ☑ | Reconcile `claude`, `claude-dmo`, `codex` and `codex-dmo` against their native sources. | Every current Claude source key matches the archive; native cache ratios are 0.481/43 days and 0.522/44 days. `codex-dmo` matches exactly; `codex` differs by -353,400 tokens (-0.00617%) on the comparable sequence and separately retains 68,253,638 pre-compaction tokens. No persistent processing gap was found. |
| ☑ | Update durable accounting guidance and all affected user documentation. | `AGENTS.md`, README, changelog, documentation index, fact sheet and this handoff define the exact native-counter semantics; focused pricing/documentation tests and Markdown checks pass. |
| ☑ | Run the mandatory gate, review all diffs and publish the next patch release. | Release commit `6db8750` passed all 12 local stages with 401 tests and 99.00% coverage. [CI run 42292402678](https://github.com/marcelpetrick/tokenUsage2/actions/runs/42292402678) and [release run 42292402624](https://github.com/marcelpetrick/tokenUsage2/actions/runs/42292402624) succeeded; public v0.14.1 wheel and source artifacts match their GitHub SHA-256 digests. |
| ☑ | Deploy the released build locally. | The verified public wheel is installed in `.venv`; `.venv/bin/tokenusage2 --version` reports 0.14.1 and a redacted doctor scan completed with zero changed events, zero unparsable lines and no reported problem. |

Handoff: this section is complete. Dependency commit `fa890f0` and release
commit `6db8750` are public; v0.14.1 is installed locally from its verified
wheel. The next agent should start a new plan section for new work. Preserve the
like-for-like reconciliation rules above, use official provider rates only,
keep raw agent sources read-only and sanitize identities from diagnostics. A
future `localPipeline.sh` run will reinstall the repository editable into
`.venv`, replacing the currently deployed wheel as part of its normal setup.

## 17. Quota truthfulness, coverage and mutation gates (November 2026)

Status legend: ☐ pending · ◐ in progress · ☑ verified and committed.

| Status | Work | Acceptance evidence |
|--------|------|---------------------|
| ☑ | Update stale exact dependency pins. | Commit `9c52fe0` updates Ruff 0.17.4 to 0.17.6; every other pin and action was already current. The gate passed all 12 stages. |
| ☑ | Stop presenting a rolled quota window as 0% used. A provider reset timestamp alone does not prove the window is available; show the window as reset with unknown usage until a newer observation arrives. | Real case (24 November 2026): the newest Codex `codex` limit record (14:19Z) reported 80% weekly use resetting at 16:35Z; later turns logged only a window-less `premium` limit. The dashboard then showed `0% reset` while Codex refused work. Commit `f11c628` renders `?% reset`, exports `used_percent: null` and `rolled: true`, and adds view, cell and JSON regressions. |
| ☑ | Raise the coverage gate to at least 99% for lines and 99% for branches, each enforced separately. | Commit `15c6196`: `scripts/quality_gates.py` checks `coverage.xml`; lines 99.33% → 99.55%, branches 97.74% → 99.27% (1229/1238). |
| ☑ | Add mutation testing with a common, exactly pinned Python framework and a mutation-score bar of at least 60%. | mutmut 3.8.1, opt-in `./localPipeline.sh --mutation`. Reference run: 10,935 mutants from scratch in 48 minutes on 20 CPU threads; with the About overlay, 11,146 mutants score 75.17% (8,361 killed, 18 timeouts, 2,762 survived, 5 without tests). Too slow for every CI push, so it is not part of CI. |
| ☑ | Add a C4-style architecture document with Mermaid diagrams and a fuller README badge set. | [`docs/ARCHITECTURE.md`](ARCHITECTURE.md): context, container, component, refresh and quota flows; all five diagrams render with Mermaid CLI. New badges: mutation gate, pytest and last commit. |
| ☑ | Release 0.15.0 (minor bump), full gate, branch review, local deployment; commit without pushing. | `./localPipeline.sh --noRun --mutation` passed all 13 stages (449 tests, lines 99.55%, branches 99.28%, mutation 75.17%). Two branch reviews found a documentation inaccuracy and About-overlay clipping at 80 columns; both are fixed. The 0.15.0 wheel is installed in `.venv`. The `i` About overlay was added before release. Live confirmation: Codex next logged a fresh window at 20:21 local, showing 0% weekly use with a new reset of 1 December 20:20, so the real reset came about three hours after the 17:35 time Codex had reported. Pushed to `master`; the release workflow publishes v0.15.0. |

Handoff: surviving mutants are the next quality lever. List them with
`.venv/bin/mutmut results` and strengthen tests module by module before raising
the 60% bar. Keep the rule that a passed reset time never implies free quota.

## 18. Restore current hosted model pricing (December 2026)

Verdict (2026-12-17): A read-only archive audit found over 15,400 OpenAI-routed
GPT-6.2 Sol requests without a built-in rate. It also found 150 Claude Fable 5.2
requests priced by the older Fable 5 wildcard. The published Opus, Sonnet and
Haiku 5.5 rates already match the built-ins.

| Decision | Basis |
|----------|-------|
| Price GPT-6.2 Sol, GPT-6.2 Astra and GPT-6.3 Astra, and refresh GPT-5.6 Sol and its official alias. | The [OpenAI Standard pricing data](https://developers.openai.com/api/docs/pricing.md) and individual model cards agree on these rates, including the 1.5× long-context output multiplier. The HTML pricing summary gives a different output multiplier. Match the documented IDs so unknown variants stay unpriced. |
| Add specific Fable 5.2 and Mythos 5.2 entries before the family globs. | [Anthropic's standard rates](https://platform.claude.com/docs/en/about-claude/pricing) include updated input, output and cache prices for these models. |
| Reprice at display time using recorded provider routes. | Existing history carries the model, route and token split. OpenAI writes use the published default 30-minute rate, since the archive has no OpenAI retention split. Unknown routes require an explicit override. |

1. Reproduce the missing or stale rates and the Codex cost snapshot across the
   272K threshold with focused regressions.
2. Update the rate tables, expected cost output, documentation and patch version
   together. Review the diff for unexpected rendering changes.
3. Rerun the read-only archive audit and the mandatory local pipeline. Regenerate
   the Git history chart in its own commit. Rollback is a revert of the rate
   change and requires no archive work.

Verification (2026-12-17): The read-only replay priced 15,489 GPT-6.2 Sol
requests and all 150 Claude Fable 5.2 requests at the independently calculated
rates, with zero unpriced tokens for those requests. Reviewed JSON and CSV
fixture changes preserve the token counts.

## 19. Account-name redaction and the 0.16.0 release

- Show tool names in the account table, charts, breakdown, live feed, active
  filter, alerts and source report when redaction is enabled. Keep account
  identities and chart colours distinct internally.
- Mask exported account labels and IDs. Combine same-tool account timeline
  groups when exporting so the reduced labels retain every account's totals.
- Verify the redaction toggle, ordinary output and export totals. Run the full
  local gate, publish 0.16.0 through GitHub Actions, and install the verified
  public wheel locally.

## 20. Claude account metadata after config migration

Claude profiles can store `oauthAccount` in `.config.json`. In the observed
profile, the older adapter missed both the e-mail and Team subscription. Its
`max 5x` quota tier is separate from the Team plan. Prefer the current profile
file when present and retain legacy lookup for older profiles. Verify that a
current file with no identity cannot inherit an older login, then publish the
0.16.1 patch through the release workflow.

## 21. Distinguish stale quotas from today's token activity

The December 18, 2026 mini-trigger replay found four archived requests for
each of the four profiles. The Claude statusline snapshots were still from
December 17, while the Codex rollouts included fresh quota observations.
Mark percentages older than one hour as stale and keep their last reset
countdown. Preserve the unknown state when a quota window has already reset.

## 22. Import headless Claude quota observations

The installed Claude Code CLI emits both quota windows in its
`rate_limit_event` stream, including an explicit zero for a fresh window.
Import measured percentages for one verified archive account at a time.
Connect the parallel mini-trigger to the import and confirm the live archive
shows a current 5-hour reading for each Claude profile after a run.

## 23. Hide explicitly ignored archived accounts

Discovery already skipped ignored paths, but the live source could reintroduce
them from SQLite. Apply the same path exclusion to archived accounts and their
view totals. Verify that reopening a shared archive with an ignore rule leaves
its stored events intact.

## 24. Review every README badge

Audit every badge in `README.md` against the published repository, current
workflow, release and quality data, checking both the displayed value and the
link target. The mutation badge showed the 60 % target instead of a measured
score. Run mutation testing in CI on every push, split into shards by mutant
name, merge the shards in a gate that requires every mutant to be checked
exactly once and an 80 % score that counts only kills, and publish line, branch
and mutation figures as endpoint JSON on the `badges` branch. Releases wait for
that CI run. Verify the badge values after the first master run.

## 25. December 28 maintenance release

- Verify the v0.16.5 baseline on public `master`. The dependency audit found all
  non-mutation pins current and GitHub reported no open Dependabot alerts.
- Checked all maintained Markdown, 44 external link destinations, 14 README
  badge images and five Mermaid diagrams. The measured coverage and mutation
  badges matched the v0.16.5 CI baseline.
- Publish v0.16.7 after both 99% coverage gates and the package checks pass.
  This release explicitly skips mutation testing. Ordinary CI keeps its
  existing mutation gate.

- Review the [Anthropic model rates](https://platform.claude.com/docs/en/about-claude/pricing)
  and the [OpenAI Standard tables](https://developers.openai.com/api/docs/pricing.md).
  The 30-day archive includes both newly released Claude 5.6 IDs. Give them
  their published cache and base rates ahead of the Claude 5 family rules.
  Verify the existing OpenAI flagship rates and add the published rates for
  missing GPT-6 variants and older GPT Pro and nano variants.

## 26. Yearly and lifetime overviews (0.17.0)

- Use local January 1 boundaries for the yearly timeline and one bucket
  through the current instant for lifetime usage.
- Expose both periods in the dashboard, private view preferences and CLI
  exports. Press `y` or `4` for years and `l` or `5` for lifetime.

## 27. December 30 compatibility and pricing audit (0.17.1)

- Replay 6,724 Claude Code 2.1.358 usage records from 45 transcript files and
  632 Codex CLI 0.180.0 usage records from seven rollouts. Three other Codex
  records kept the cumulative usage unchanged and reported only the context
  size after compaction. Add a regression for those records.
- Compare bundled rates with the published [Claude model pricing](https://platform.claude.com/docs/en/about-claude/pricing)
  and [OpenAI Standard tables](https://developers.openai.com/api/docs/pricing.md).
  Direct hosted models seen in the prior 30 days already had rates. Add
  published rates for legacy [GPT-5.1 Codex](https://developers.openai.com/api/docs/models/gpt-5.1-codex)
  and [GPT-5 Codex](https://developers.openai.com/api/docs/models/gpt-5-codex) IDs,
  GPT-5.1, GPT-4.1 and GPT-4o variants, plus the ChatGPT and search IDs.
- Check all six build and development pins against PyPI. Each matches the
  current release. GitHub lists no open Dependabot alerts.
