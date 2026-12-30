<!--
SPDX-FileCopyrightText: 2026 Marcel Petrick

SPDX-License-Identifier: GPL-3.0-or-later
-->

# tokenUsage2

[![tokenUsage2 CI](https://github.com/marcelpetrick/tokenUsage2/actions/workflows/tokenUsage2.yml/badge.svg?branch=master)](https://github.com/marcelpetrick/tokenUsage2/actions/workflows/tokenUsage2.yml)
[![Latest release](https://img.shields.io/github/v/release/marcelpetrick/tokenUsage2?sort=semver&display_name=tag)](https://github.com/marcelpetrick/tokenUsage2/releases/latest)
[![Release workflow](https://github.com/marcelpetrick/tokenUsage2/actions/workflows/release.yml/badge.svg?branch=master)](https://github.com/marcelpetrick/tokenUsage2/actions/workflows/release.yml)
[![Python 3.14](https://img.shields.io/badge/Python-3.14-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![Runtime dependencies: none](https://img.shields.io/badge/runtime%20dependencies-none-2ea44f.svg)](pyproject.toml)
[![Coverage gate: 99% lines and branches](https://img.shields.io/badge/coverage%20gate-99%25%20lines%20%26%20branches-2ea44f.svg)](localPipeline.sh)
[![Measured line coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fmarcelpetrick%2FtokenUsage2%2Fbadges%2Fcoverage-lines.json)](https://github.com/marcelpetrick/tokenUsage2/actions/workflows/tokenUsage2.yml)
[![Measured branch coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fmarcelpetrick%2FtokenUsage2%2Fbadges%2Fcoverage-branches.json)](https://github.com/marcelpetrick/tokenUsage2/actions/workflows/tokenUsage2.yml)
[![Mutation score measured by CI on master](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fmarcelpetrick%2FtokenUsage2%2Fbadges%2Fmutation-score.json)](https://github.com/marcelpetrick/tokenUsage2/actions/workflows/tokenUsage2.yml?query=branch%3Amaster)
[![Tested with pytest](https://img.shields.io/badge/tested%20with-pytest-0A9EDC.svg?logo=pytest&logoColor=white)](https://docs.pytest.org/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Platform: Linux](https://img.shields.io/badge/platform-Linux-555.svg?logo=linux&logoColor=white)](#requirements)
[![License: GPL v3 or later](https://img.shields.io/badge/license-GPLv3%20or%20later-blue.svg)](LICENSE)
[![Last commit](https://img.shields.io/github/last-commit/marcelpetrick/tokenUsage2/master)](https://github.com/marcelpetrick/tokenUsage2/commits/master)

A live, btop-style terminal dashboard for the tokens your coding agents burn —
**Claude Code, Codex CLI and OpenCode**, across **every local account and
backend**, with daily, weekly, monthly, yearly and lifetime views. Read-only, offline by default,
and no API keys.

**Author: Marcel Petrick <mail@marcelpetrick.it>**

**Note: this project is generated with AI.**

**License: GPLv3 or later. See [`LICENSE`](LICENSE).**

**History:** started in [codingWithGPT](https://github.com/marcelpetrick/codingWithGPT)
and moved here with its full history (see `CHANGELOG.md` 0.3.8); all work
continues in this repository.

See the [latest stable release](https://github.com/marcelpetrick/tokenUsage2/releases/latest)
for the current version, release notes, wheel and source downloads.
See the [documentation index](docs/README.md) for current guides and historical material.

## New in 0.14.2: accounting and reliability

All-time cost now respects each model's long-context threshold, future events
stay out of current totals, and separate dashboards synchronize their shared
archive. Unknown Claude routes remain unpriced until configured; malformed
source records no longer abort ingestion.

## Pricing and reconciliation from 0.14.1

OpenAI-routed `gpt-6.1-terra` usage now has its published standard input,
output, cached-input, cache-write and long-context rates. The source/accounting
audit also confirms that all current Claude records reach the archive and both
Codex homes reconcile with their native comparable totals. See
[why native counters can differ](#why-native-counters-can-differ) for the exact
boundaries.

## Palette exploration from 0.14.0

Keep pressing **`p`** to try shuffled category palettes while the dashboard runs.
The timeline, legend and matching breakdown change together, with 20 distinct
colours before repetition. Stop on a combination you like: it is saved privately
and restored on your next launch.

**`t`** cycles the overall theme, **`Space`** now pauses/resumes refresh, and
**`Shift+R`** restores the factory view. The plain theme stays uncoloured.
Try it with `.venv/bin/tokenusage2 --demo`.

## See tokenUsage2 in action

Redacted live view captured with v0.13.33 in a minimal terminal:
![Redacted tokenUsage2 live dashboard with accounts, project timeline, cache reuse, model breakdown and live feed](media/tokenUsage2_0.13.33.png)

### Periods, metrics, palettes and colour themes

![tokenUsage2 switches between daily, weekly and monthly periods, token metrics, shuffled palettes and colour themes](media/tokenUsage2-tour.gif)

### Timeline groupings, breakdowns and account filters

![tokenUsage2 changes timeline groupings, breakdown dimensions and account filters](media/tokenUsage2-groupings.gif)

### Live feed, heatmap, history and keyboard help

![tokenUsage2 opens its heatmap and keyboard help while exploring historical buckets](media/tokenUsage2-explore.gif)

*Every frame above comes from the real dashboard renderer and deterministic
synthetic data. Identities are fictional and remain redacted throughout. The
animations use LinkedIn's feed-friendly 4:5 format (720 × 900); matching
[tour](media/tokenUsage2-tour.mp4), [groupings](media/tokenUsage2-groupings.mp4)
and [exploration](media/tokenUsage2-explore.mp4) MP4s are included for platforms
that handle video more reliably than animated GIFs. The three tours are also
available as one [42.8-second LinkedIn cut](media/tokenUsage2-linkedin.mp4).
Reproduce all seven files with [`scripts/record_gifs.py`](scripts/record_gifs.py),
or explore the same data interactively with `tokenusage2 --demo`.*

## Quick start

```bash
git clone https://github.com/marcelpetrick/tokenUsage2.git && cd tokenUsage2
./localPipeline.sh               # set up .venv, run every check, build, then launch
.venv/bin/tokenusage2            # afterwards: the live dashboard
.venv/bin/tokenusage2 --doctor   # what was found, and does it add up?
```

`localPipeline.sh` needs nothing but Python 3.14 on the `PATH` (or
`PYTHON=/path/to/python3.14`): it creates `.venv`, installs the project with
its pinned development tools (through uv when it is installed, pip otherwise),
runs every quality gate, builds and verifies the wheel, times each stage and
ends with a verdict — see [Development](#development). Once it says
`VERDICT: PASS`, `.venv/bin/tokenusage2` is all you run.

To update an existing checkout, run `git pull --ff-only` followed by
`./localPipeline.sh --noRun`, then restart `.venv/bin/tokenusage2`.

By hand: `python3.14 -m venv .venv && .venv/bin/pip install -e .`. Without
installing anything: `PYTHONPATH=src python3.14 -m tokenusage2`.

The first start indexes every transcript once into a local archive; every later
start and refresh only reads what was appended. The latest reference run covered
2,135 logs (3.18 GiB): cold indexing took 21.7 s and an unchanged rescan 39 ms.

## What it shows

| Panel | Content |
|-------|---------|
| **Header** | Clock, trailing 5-minute rates shown as `<total>/min incl cache · <fresh>/min fresh · 5m avg`, today / week / month / all-time totals, and optional separate Claude/OpenAI health bubbles. Green means fully operational, yellow means a partial issue or maintenance, red means all tracked components are down, and grey means unknown/checking. |
| **Accounts** | One row per discovered account: tool, label, e-mail, plan, today/week/month/all, a 24 h sparkline, idle time, total and fresh 5-minute rates, and **5 h and weekly quotas** with reset countdowns. A `stale` percentage was observed more than an hour ago. `?% reset` means the window passed its reset time and current use is unknown. `●` marks accounts with a running agent process. |
| **Timeline** | Stacked bars for days, ISO weeks, months, calendar years, or all recorded usage in a single lifetime bar. Colours group usage by account, tool, backend, model or project, with 20 distinct series colours before the palette repeats. The cursor selects a bar and scrolls back through the whole history. Retained history whose split is unknown is drawn hatched (`▒`) — in the fresh, output and cost views, which cannot count it, a bucket holding it is marked `░`. The neutral `cache%` row below the dates is aligned with the buckets and shows cache reads / (fresh input + cache reads + cache writes); it is a reuse ratio, not a health status. |
| **Breakdown** | The selected bar by model (with backend), project, session (with its first and last request), backend, account or tool: calls, fresh input, cache read, cache write, output, total, share, and the same cache-read share of prompt tokens. |
| **Live feed** | The newest requests as they land — model, project and token split; rows younger than 20 s are highlighted. |
| **Heatmap** | Hour-of-day × weekday activity over the last four weeks (replaces the feed on `h`). |
| **Sources** | Discovered homes and *how* each was found, file/event counts, archive path, quota freshness, backend hints, provider health, a reconciliation against Codex's own thread totals, and where Claude's tokens come from with the stats-cache scale (`s`, or `--doctor`). |

Four metrics are available: all tokens including cache (the raw total), fresh
input + output, output only, and the standard-rate cost estimate.

**Alerts** appear in the status line when a 5 h or weekly quota reaches 90 %
or the five-minute average total-token burn (including cache) climbs far above
the typical active minute of the last seven days — optionally also as a desktop
notification (`notify-send`) and a terminal bell. Each fires once per quota
window or burn episode; `--json` lists them.

## Keys

| Key | Action |
|-----|--------|
| `d` `w` `m` (or `1` `2` `3`) | daily / weekly / monthly buckets |
| `y` (or `4`) | calendar-year buckets in the dashboard time zone |
| `l` (or `5`) | lifetime summary across all recorded dates |
| `←` `→` `[` `]` | move the bucket cursor · `PgUp` `PgDn` page · `Home` oldest · `End` now |
| `g` | colour the timeline by account → tool → backend → model → project |
| `b` | breakdown by model → project → session → backend → account → tool |
| `v` | metric: total incl. cache → fresh → output → standard-rate cost estimate |
| `a` | filter to one account (cycles, then back to all) |
| `h` | heatmap ↔ live feed |
| `s` | sources overlay · `i` about (author, licence, dependencies, project page) · `?` / `F1` help · `Esc` closes overlays |
| `e` | export the timeline and the breakdown as CSV (to `$XDG_DATA_HOME/tokenusage2/exports`) |
| `p` | shuffle category colours; keep pressing to explore palettes |
| `t` | theme: default, midnight, amber, plain |
| `x` | mask e-mail addresses and show account names as `claude`, `codex` or `opencode` |
| `r` | rescan now (re-runs discovery) · `Space` pause · `+` `-` refresh interval |
| `Shift+R` | restore factory view settings and forget saved preferences |
| `q` | quit |

Interactive choices are restored on the next launch: period, timeline grouping,
breakdown, metric, account filter, theme, category palette, redaction,
heatmap/feed view and refresh interval. Each press of `p` selects a repeatable
shuffled arrangement of the 20 category colours for the timeline, legend and matching breakdown. `t` changes
the overall theme; the plain theme stays uncoloured. The selected palette stays
stable during refreshes. Preferences are written atomically to
`$XDG_STATE_HOME/tokenusage2/view.json` (normally
`~/.local/state/tokenusage2/view.json`) with private permissions. Cursor position,
open overlays, pause state and notices are deliberately session-only. Explicit
CLI options override saved choices; non-interactive `--once`, `--json`, `--csv`
and `--doctor` keep stable factory defaults unless flags are supplied.

`Shift+R` immediately restores the factory view and deletes this state file. It
does not modify `config.toml`, discovered accounts, prices, alert thresholds or
the usage archive.

## How accounts are found — nothing is hardcoded

A home only becomes an account when its content proves it (`projects/` for
Claude Code, `sessions/` or `auth.json` for Codex, the database file for
OpenCode). Candidates come from:

1. **The config file** — extra homes you want included.
2. **The environment** — `CLAUDE_CONFIG_DIR`, `CODEX_HOME`.
3. **Running agent processes** — the same variables read from
   `/proc/<pid>/environ` of every running `claude`/`codex`, because a shell
   function such as `codex-work() { CODEX_HOME=~/.codex-work codex; }` is gone
   once the process starts but its environment is not. Only these named
   variables are extracted; nothing else of a process environment is kept.
4. **Shell rc files** — assignments of those variables in `~/.zshrc`,
   `~/.bashrc`, `~/.profile`, fish config, … (functions, aliases, exports).
5. **Default locations** — `~/.claude`, `$XDG_CONFIG_HOME/claude`, `~/.codex`,
   `$XDG_DATA_HOME/opencode/opencode.db`.
6. **A scan of `$HOME`** for `.claude*` / `.codex*` directories (and
   `claude*` / `codex*` under `$XDG_CONFIG_HOME`).

One directory reached through several spellings — a symlink, a path in a
running agent's environment — is one account. Its id is where the directory
really lives, and its name comes from its steadiest spelling: the config file,
rc files, default locations and the scan come before the environment and
running processes. So neither changes with which agents happen to be running.

Profiles whose directories disappear remain available from the archive. Add
the exact path to `[discovery].ignore` to hide a live or archived profile and
its usage from the dashboard and exports. Remove the entry to show its stored
history again.

Claude account metadata comes from `oauthAccount` in the profile's
`.config.json` or the legacy `.claude.json`. Team and Enterprise seats use
the organization plan even when the profile carries a personal rate-limit tier
such as `max 5x`. Codex e-mail and plan come from claims in `auth.json`.

### Backends: which service answered?

Claude Code can be pointed at Ollama or a proxy with `ANTHROPIC_BASE_URL`, and
the transcripts then still say "Claude Code". tokenUsage2 separates them:

- Anthropic's API stamps every response with a `req_…` request id; local
  Anthropic-compatible servers do not.
- Launchers that set `ANTHROPIC_BASE_URL` and a model — in rc files or in the
  environment of a running process — map each model to its host, shown as
  `ollama@192.168.1.10` or `localhost:4747`. Credentials in URLs are dropped.
- The config file can pin model globs to a label and overrides both.

Labels are resolved when the dashboard draws, not stored: the archive keeps
only what the log says, so a config change or a newly found launcher
relabels the whole history.

Codex reports its provider per session (`model_provider`), OpenCode per message.

## Where the numbers come from

| Tool | Source | Rule |
|------|--------|------|
| Claude Code | `<home>/projects/**/*.jsonl` | Every content block rewrites the same message, and streaming copies still carry `output_tokens: 0`: one request per `(message.id, requestId)` across all homes, keeping the **largest** copy — a copied home adds nothing and is flagged by `--doctor`. |
| Claude Code | `<home>/stats-cache.json` | Daily totals of UTC days, used only for days *before* the first surviving transcript's; the split is unknown, so they count toward the raw total only and are drawn hatched. The cache adds up every transcript line — about two per request — so its totals are scaled by the ratio measured on the whole days it shares with transcripts. |
| Claude Code | statusline snapshots or explicitly imported `stream-json` quota events | 5 h / weekly quota, newest observation wins. Statusline files are read from `<home>/*rate-limit*.json` and `$XDG_STATE_HOME/*/quota/claude.json`. |
| Codex CLI | `<home>/sessions/**/rollout-*.jsonl`, `archived_sessions/` | `token_count` events. Repeated totals from rate-limit refreshes and copied homes count once. When a cumulative counter restarts, later increments stay separate from earlier ones with the same total. `input_tokens` includes the cached part and is split. |
| Codex CLI | the same events | `rate_limits` per account — live 5 h and weekly quota for each `CODEX_HOME`. |
| OpenCode | `opencode.db`, table `message` | per assistant message, read past a watermark. A row whose columns do not hold what the schema promises is skipped, like any other unreadable record. |

### Why native counters can differ

Claude Code's `stats-cache.json` adds the usage attached to every transcript
line. One response is commonly written once per content block, so the native
cache total is often about twice the billed-request total. tokenUsage2 keeps one
largest copy per `(message.id, requestId)` and uses the measured ratio only when
scaling old cache-only days. On 6 November 2026 the measured whole-day ratios
were 0.481 for `claude` across 43 days and 0.522 for `claude-dmo` across 44 days;
every currently surviving Claude source key was present in the archive.

Claude's 5-hour and weekly percentages are server-side subscription quota
windows, not raw token totals, so they cannot be derived from or compared
directly with the token columns. The Codex `threads.tokens_used` comparison
covers threads present in both sources and uses usage since the most recent
counter restart, if one occurred. Codex CLI 0.180.0 can report the new context
size at compaction with the same cumulative usage, which contributes no new
request. Use `s` or `--doctor` for the per-account reconciliation.

On 30 December 2026, a read-only replay verified usage records from Claude Code
2.1.358 and Codex CLI 0.180.0. The installed tools report their versions with
`claude --version` and `codex --version`.

All tools are normalised to *fresh input · cache read · cache write · output*
(reasoning is a subset of output). Every request is attributed to its own
timestamp and bucketed by local midnights, so 23- and 25-hour DST days stay
one day. Records dated after the current snapshot time are retained but do not
enter current buckets, summaries, activity or the live feed until their time
arrives. Anthropic's `input_tokens` contains only fresh tokens after the last
cache breakpoint; total prompt input is fresh + cache read + cache write, which
is why a `fresh` value can be tiny beside `cache r`. Exact counts below 1,000
carry the `tok` suffix; larger values use `k`, `M`, `B` or `T`.

Project views collapse nested working directories to their Git worktree root.
Claude-created Codex scratchpads are attributed back to their encoded source
project; other temporary working directories are shown as `(temporary)`. The
archive keeps the original working directory unchanged. When unrelated Git
worktrees have the same basename, their labels gain the shortest parent suffix
that distinguishes them (for example `work/api` and `personal/api`).

### Cost

The `cost` metric (`v`) and the breakdown's cost column estimate usage at
standard token rates. Anthropic-routed requests use the published per-model
input, output and cache rates, with separate prices for 5-minute and 1-hour
cache writes. Recognized local routes have zero token cost. Claude records
without a known route require a price override. [Claude pricing](https://platform.claude.com/docs/en/about-claude/pricing)

OpenAI-routed Codex and OpenCode records use the published standard rates,
including default 30-minute cache writes and the higher full-request tier above
272K prompt tokens where offered. Models without a bundled or configured rate
show as `—`. [OpenAI pricing](https://developers.openai.com/api/docs/pricing.md)

Cost timelines use dollar-scaled bars. Built-in rates include Claude Opus and
Sonnet 5.6, Fable and Mythos 5.2, GPT-6.2 Sol and Astra, and GPT-6.3 Astra. The
30 December 2026 audit checked the providers' standard rates and added published
rates for older GPT and Codex models, plus ChatGPT and search model IDs. Rates
apply to archived requests at display time.
Model recognition itself is not allow-list based: the parsers retain every
model ID reported by the tools. An unfamiliar model stays visible, but its cost
is marked unpriced until a built-in or `[prices]` entry supplies a rate.
Recognized local OpenCode routes such as Ollama and LM Studio have a zero token
price; unknown hosted or custom providers remain unpriced rather than assumed free.
An aggregate that mixes priced and unpriced usage is prefixed with `≥`, because
the displayed amount is a known lower bound rather than a complete estimate.
Fast/batch service tiers, regional-processing uplifts and non-token tool-call
fees are deliberately excluded from this standard-rate estimate. `[prices]`
entries override all built-in rates. Retained daily totals stay unpriced
because their split is unknown.

### The archive

Events are kept in `$XDG_DATA_HOME/tokenusage2/archive.sqlite`. Files are
tailed from their last offset; a truncated or replaced file is re-read, and
keys make every re-read idempotent. Claude Code deletes old transcripts after
its cleanup period — the archive keeps their history, and accounts whose home
disappeared are listed as archived. An archive that another tokenusage2 is
writing to, that a newer build already migrated, or that is corrupt is reported
as a single line on stderr with exit status 2; a corrupt one names the file to
move aside so the next start rebuilds it.
If an existing archive contains an invalid event timestamp, the dashboard
reports an error and preserves the archive for maintainer-assisted recovery.
Keep that archive: rebuilding from surviving sources can lose retained history.

## Performance

Measured on 2026-10-11 with
[`scripts/profile_app.py`](scripts/profile_app.py) against the reference
corpus: 2,135 Claude Code and Codex logs, 3.18 GiB of source data and 113,430
events in the retained archive, on Python 3.14. The values below are one
reference run, not latency guarantees; historical ranges remain in the
changelog.

| Stage | Latest measurement | Why steady-state work stays bounded |
|-------|-------------------:|-------------------------------------|
| Cold index (first start) | 21.7 s | JSONL is streamed; irrelevant Codex lines are rejected from a 256-byte head |
| Warm start (load archive) | 1.85 s | one archive load and one in-memory index build |
| Idle rescan | 39 ms | append-only offsets, sampled checkpoints and incremental `/proc` scanning |
| Snapshot · day / week / month | 204–275 ms | lifetime totals are maintained incrementally; only visible periods are walked |
| Render 160 × 48 | 6.5 ms | fixed-size cell canvas; no network or archive work in rendering |

## Original design comparison

This table records the original design context; it is not a current feature
audit of the other projects. The tokenUsage2 column describes its current scope.

| | [`tokenUsage`](https://github.com/marcelpetrick/codingWithGPT/tree/master/tokenUsage) | abtop | AgentWhileTrue | **tokenUsage2** |
|-|-|-|-|-|
| Purpose | one-shot HTML/PNG reports | live per-session monitor | resume agents after quota resets | live usage observability |
| Data | Token Use binary + stats-cache + `threads.tokens_used` | open transcripts of running sessions | rollout quota + statusline bridge | all transcripts, own archive |
| Codex accounts | `~/.codex` only | `~/.codex` only | per process via `CODEX_HOME` | every `CODEX_HOME`, found automatically |
| Claude backends | not separated | not separated | n/a | Anthropic vs. each Ollama host / proxy |
| History | a snapshot | current sessions | none | daily / weekly / monthly / yearly / lifetime, survives cleanup |
| Claude dedup | Token Use (by message) | sums every line | n/a | by message, largest copy wins |

## Command line

```text
tokenusage2 [--once | --json | --csv | --doctor | --import-claude-quota ACCOUNT] [--demo]
            [--period day|week|month|year|lifetime]
            [--group account|tool|backend|model|project|session]
            [--breakdown account|tool|backend|model|project|session]
            [--metric total|fresh|output|cost] [--account LABEL_OR_ID]
            [--theme default|midnight|amber|plain] [--interval SECONDS]
            [--archive PATH] [--no-archive] [--config PATH] [--home DIR] [--tz ZONE]
            [--width N] [--height N] [--color auto|always|never]
            [--redact | --no-redact]
            [--provider-status | --no-provider-status]
            [--version]
```

- `--once` prints one frame (great in scripts or `watch`), `--json` a
  machine-readable snapshot, `--csv` the timeline as CSV, `--doctor` the
  sources report.
- Pipe Claude Code's `-p --output-format stream-json --verbose` output into
  `tokenusage2 --import-claude-quota ACCOUNT`. Use the Claude account's
  archived label or ID. The import saves only measured quota percentages and
  reset times in the archive and keeps newer readings.
- `--demo` uses deterministic synthetic data, for screenshots and trying it out.
- `--provider-status` opts into non-blocking checks of the official Claude API,
  Claude Code, Codex API and Codex CLI components. Separate Claude and OpenAI
  bubbles show green when all tracked components are operational, yellow for a
  partial issue or maintenance, red when every tracked component has a major
  outage, and grey while checking or when status is unknown. Known problems also
  take the footer. `--no-provider-status` overrides an enabled config for one run.
- `NO_COLOR` selects the plain theme.

## Configuration (optional)

`$XDG_CONFIG_HOME/tokenusage2/config.toml` is the hand-written configuration —
separate from the automatically saved view preferences. It is only needed for
homes that cannot be discovered, or to rename and pin things:

```toml
[discovery]
claude_homes = ["~/clients/acme/.claude"]
codex_homes = []
opencode_dbs = []
ignore = ["~/.codex-old"]
scan_home = true              # look for ~/.claude* and ~/.codex*
# rc_files = ["~/.zshrc"]     # override the default rc file list

[labels]
"~/.codex-work" = "codex · company"

[backends]
"qwen3*" = "ollama@gpu-box"   # model glob → backend label

[prices."custom-model-*"]     # optional override, USD per 1M tokens
input = 1.0
output = 8.0
cache_read = 0.1              # optional: cache_read, cache_write, cache_write_1h

[alerts]
quota_percent = 90           # a 5 h or weekly quota at or above this
burn_factor = 5              # a burn rate above 5x the typical active minute …
burn_floor = 250000          # … and above this many tokens per minute
notify = true                # desktop notification through notify-send
bell = false                 # terminal bell

[provider_status]
enabled = false              # opt in; or pass --provider-status
refresh_seconds = 300        # 30–3600; refresh runs off the TUI thread
timeout_seconds = 2          # 0.1–10 per official status endpoint
```

## Privacy

- Read-only: it never writes into any tool's directory. By default it makes no
  network requests.
- Provider health is explicitly opt-in. When enabled, it sends unauthenticated
  GET requests—without account, token or usage data—to the official
  [Claude](https://status.claude.com/) and [OpenAI](https://status.openai.com/)
  status APIs. Requests have a strict timeout and run outside the rendering
  thread.
- Only usage metadata is retained — timestamps, model, backend, working
  directory, session id and token counts. Prompt and response text is never
  stored. Identity discovery decodes e-mail/plan claims locally; credential
  values are never stored or shown.
- `--redact` / `x` masks e-mail addresses and uses tool names for account labels
  on screen, in alerts and in the sources/doctor report. Each account keeps its
  own dashboard row and remains selectable with `a`. Redacted CSV and JSON
  timeline exports combine accounts of the same tool when grouped by account.
  Redacted JSON uses export-local account IDs.

## Development

```bash
./localPipeline.sh                    # set up, check, build, verify, then launch
./localPipeline.sh --noRun            # the same without the launch (what CI and releases run)
./localPipeline.sh --noRun --mutation # additionally gate on the mutmut mutation score (slow)
./localPipeline.sh --fix              # apply ruff lint and format fixes first
./localPipeline.sh --verbose          # stream every stage's output, not only failures
./localPipeline.sh --report-dir build/pipeline-logs   # keep every stage log plus summary.txt
.venv/bin/python scripts/profile_app.py   # time and cProfile every stage on your real data
```

The pipeline's fourteen stages: find Python 3.14 → create or reuse `.venv` →
install the project editable with the pinned tools → verify the generated
project-history chart → ruff lint → ruff format check → ShellCheck on the script
itself (skipped when it is not installed) → pytest, where line coverage and
branch coverage must each reach 99 % → one `--demo` frame → mutation testing
(opt-in) → sdist and wheel → install that wheel into a clean throwaway venv and
run it → check that `.venv/bin/tokenusage2` reports the current version →
launch. A failing stage
prints the tail of its log and skips the stages that depend on it. Every stage
is timed, and the run ends with a summary and a verdict; the exit status is 0
only on `PASS`.

Mutation testing uses [mutmut](https://github.com/boxed/mutmut), pinned in the
development extras. It injects small faults into `src/tokenusage2/` and reruns
the tests that cover each one; the gate requires that at least 80 % of all
eligible mutants are killed. Survived, timed-out, suspicious and untested
mutants all count against the score; only mutants mutmut deliberately skips are
not eligible. Tests that check repository files rather than the package are
excluded from that run. Locally the stage is opt-in (`--mutation`) because a
run from scratch is slow; later runs reuse the results kept in the ignored
`mutants/` directory.

Golden files in [`tests/golden/`](tests/golden) pin the complete output of
deterministic scenarios: demo frames, the test home's frame, `--doctor` report,
sources overlay, JSON and CSV exports. After an intentional output change,
regenerate them with
`TOKENUSAGE2_UPDATE_GOLDEN=1 .venv/bin/python -m pytest -q tests/test_golden.py`
and review the diff.

CI ([`.github/workflows/tokenUsage2.yml`](.github/workflows/tokenUsage2.yml))
runs `./localPipeline.sh --noRun` on Python 3.14 for every push and pull
request, puts the pipeline's summary table and a demo frame in the job summary,
and uploads coverage, stage logs and built distributions. The same workflow
splits mutation testing into parallel shards by mutant name; a gate job merges
their reported counts, checks that the counts account for the reported total,
and enforces the 80 %
bar. For a maintenance release explicitly requested without mutation testing,
end the pushed HEAD commit message with `[skip mutation]`. CI still runs the
quality gate and publishes the measured coverage. The mutation badge keeps the
last measured score.

On `master` the measured line coverage, branch coverage and mutation score
are published as [shields.io endpoint](https://shields.io/badges/endpoint-badge)
JSON on the separate `badges` branch, which feeds the badges at the top of this
page without committing to `master`. Once that workflow succeeds for a push to
`master` whose version has no tag yet, the version also becomes a
[GitHub release](https://github.com/marcelpetrick/tokenUsage2/releases) with
sdist, wheel and that version's changelog section as the notes
([`release.yml`](.github/workflows/release.yml)). The C4-style architecture
diagrams are in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), and the design
rationale is in [`docs/PLAN.md`](docs/PLAN.md); the latest documentation audit and release verification are in
[`docs/review.md`](docs/review.md). Current and archived documentation is indexed in
[`docs/README.md`](docs/README.md).

## Project history

![Lines of code per area across the tokenUsage2 project history](docs/history/loc-history.svg)

The chart measures every first-parent commit without checking out or changing
the working tree. It stacks non-blank, non-comment-only lines for core logic,
terminal UI, tests, tooling and documentation; the black line uses the right
axis for the test-to-product-code ratio. Red lines are public release tags and
the blue marker is the current version. Generated chart files are excluded from
their own count.

- Current counts: [`docs/history/loc-current.md`](docs/history/loc-current.md).
- Refresh: `git fetch --tags && .venv/bin/python scripts/history_chart.py` so
  release markers match the public repository even immediately after a release.
- Enforcement: `localPipeline.sh` runs the generator in `--check` mode, so a
  stale chart fails local CI and the release workflow.

The SVG and current-count table are documentation only; neither is packaged in
the runtime wheel.

## Requirements

Linux (process discovery reads `/proc`; the dashboard uses `termios`), Python
3.14+, a terminal of at least 70 × 16 cells — 120 columns and more shows the
breakdown and the live feed side by side. No third-party runtime packages.
