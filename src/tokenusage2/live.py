# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Data sources for the dashboard: the real machine, or synthetic demo data."""

import time
from collections.abc import Callable, Mapping
from datetime import tzinfo
from pathlib import Path
from typing import Protocol

from tokenusage2.aggregate import Lifetime
from tokenusage2.config import AlertSettings, Config
from tokenusage2.discover import discover, display_path
from tokenusage2.doctor import doctor_lines
from tokenusage2.ingest import Ingestor, Progress, ScanReport
from tokenusage2.model import Account, Event, QuotaWindow, Tool
from tokenusage2.pricing import Pricer, Rates
from tokenusage2.procscan import ProcessScanner, running_by_account
from tokenusage2.projects import ProjectResolver
from tokenusage2.provider_status import ProviderStatus, ProviderStatusMonitor, status_lines
from tokenusage2.store import Store

REDISCOVER_SECONDS = 30.0


class Source(Protocol):
    mode: str

    def scan(self, progress: Progress | None = None) -> ScanReport: ...
    def rediscover(self) -> None: ...
    def events(self) -> list[Event]: ...
    def generation(self) -> int: ...
    def quotas(self) -> list[QuotaWindow]: ...
    def accounts(self) -> list[Account]: ...
    def archived(self) -> set[str]: ...
    def running(self) -> dict[str, int]: ...
    def sources(self, redact: bool = False) -> list[str]: ...
    def backend_of(self, event: Event) -> str: ...
    def project_of(self, path: str) -> str: ...
    def lifetimes(self) -> Mapping[str, Lifetime] | None: ...
    def rates(self, tool: Tool, model: str, route: str) -> Rates | None: ...
    def alert_settings(self) -> AlertSettings: ...
    def provider_statuses(self) -> tuple[ProviderStatus, ...]: ...
    def wait_provider_status(self) -> tuple[ProviderStatus, ...]: ...
    def close(self) -> None: ...


class LiveSource:
    """Discovery + ingestion + process scan against the real home directory."""

    mode = "LIVE"

    def __init__(
        self,
        store: Store,
        home: Path,
        env: Mapping[str, str],
        config: Config,
        tz: tzinfo,
        proc: Path = Path("/proc"),
        clock: Callable[[], float] = time.time,
        provider_status: bool | None = None,
    ) -> None:
        self.store = store
        self.home = home
        self.env = env
        self.config = config
        self.tz = tz
        self.proc = proc
        self.clock = clock
        self.scanner = ProcessScanner(proc)
        self.processes = self.scanner.scan()
        self.discovery = discover(home, env, config, self.processes)
        self.ingestor = Ingestor(store, self.discovery, tz, home, env, clock)
        self.pricer = Pricer(config.prices)
        status = config.provider_status
        self.status_monitor = ProviderStatusMonitor(
            status.enabled if provider_status is None else provider_status,
            refresh_seconds=status.refresh_seconds,
            timeout_seconds=status.timeout_seconds,
        )
        self._project_generation = -1
        self._projects = ProjectResolver(())
        self._discovery_generation = 0
        self._ignored_accounts: set[str] = set()
        self._visible_generation = -1
        self._visible_events: list[Event] = []
        self._discovered_at = clock()
        self._accounts = self._merge_accounts()

    def _merge_accounts(self) -> list[Account]:
        known = {account.id for account in self.discovery.accounts}
        archived = [account for account in self.store.load_accounts() if account.id not in known]
        if self.config.ignore:
            ignored_homes = {path.resolve() for path in self.config.ignore}
            home = self.home.resolve()
            ignored_ids = {
                f"{tool}:{display_path(path, home)}" for path in ignored_homes for tool in Tool
            }
            self._ignored_accounts = {
                account.id
                for account in archived
                if account.id in ignored_ids or account.home.resolve() in ignored_homes
            }
        return list(self.discovery.accounts) + [
            account for account in archived if account.id not in self._ignored_accounts
        ]

    def rediscover(self) -> None:
        self.processes = self.scanner.scan(full=True)
        self.discovery = discover(self.home, self.env, self.config, self.processes)
        self.ingestor.set_discovery(self.discovery)
        self._discovered_at = self.clock()
        self._accounts = self._merge_accounts()
        self._discovery_generation += 1

    def scan(self, progress: Progress | None = None) -> ScanReport:
        if self.clock() - self._discovered_at >= REDISCOVER_SECONDS:
            self.rediscover()
        else:
            self.processes = self.scanner.scan()
        report = self.ingestor.scan(progress)
        if report.external_changes:
            self._accounts = self._merge_accounts()
        return report

    def events(self) -> list[Event]:
        events = self.ingestor.index.events()
        if not self._ignored_accounts:
            return events
        generation = self.generation()
        if generation != self._visible_generation:
            self._visible_events = [
                event for event in events if event.account not in self._ignored_accounts
            ]
            self._visible_generation = generation
        return self._visible_events

    def generation(self) -> int:
        return self.ingestor.index.generation + self._discovery_generation

    def quotas(self) -> list[QuotaWindow]:
        return [
            quota
            for quota in self.ingestor.quotas.values()
            if quota.account not in self._ignored_accounts
        ]

    def accounts(self) -> list[Account]:
        return self._accounts

    def archived(self) -> set[str]:
        known = {account.id for account in self.discovery.accounts}
        return {account.id for account in self._accounts if account.id not in known}

    def running(self) -> dict[str, int]:
        return running_by_account(self.processes, self.discovery.accounts, self.home, self.env)

    def sources(self, redact: bool = False) -> list[str]:
        lines = doctor_lines(
            self.discovery,
            self.ingestor,
            self.processes,
            self.running(),
            self.config,
            self.store.path,
            self.home,
            self.tz,
            self.clock(),
            redact,
            ignored_accounts=self._ignored_accounts,
        )
        lines.extend(("", "PROVIDER STATUS", *status_lines(self.provider_statuses(), self.clock())))
        return lines

    def backend_of(self, event: Event) -> str:
        return self.discovery.backends.label(event.tool, event.model, event.route)

    def project_of(self, path: str) -> str:
        generation = self.generation()
        if generation != self._project_generation:
            self._projects = ProjectResolver(event.project for event in self.events())
            self._project_generation = generation
        return self._projects.label(path)

    def lifetimes(self) -> Mapping[str, Lifetime]:
        lifetimes = self.ingestor.index.lifetimes()
        if not self._ignored_accounts:
            return lifetimes
        return {
            account: lifetime
            for account, lifetime in lifetimes.items()
            if account not in self._ignored_accounts
        }

    def rates(self, tool: Tool, model: str, route: str) -> Rates | None:
        return self.pricer.rates(tool, model, route)

    def alert_settings(self) -> AlertSettings:
        return self.config.alerts

    def provider_statuses(self) -> tuple[ProviderStatus, ...]:
        return self.status_monitor.statuses()

    def wait_provider_status(self) -> tuple[ProviderStatus, ...]:
        timeout = self.status_monitor.timeout_seconds * len(self.status_monitor.endpoints) + 0.5
        return self.status_monitor.wait(timeout)

    def close(self) -> None:
        self.store.close()
