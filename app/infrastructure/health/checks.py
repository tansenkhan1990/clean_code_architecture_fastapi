"""Readiness probes: dependency availability, not business health."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class HealthCheck:
    name: str
    probe: Callable[[], Awaitable[None]]
    critical: bool = True


@dataclass(frozen=True, slots=True)
class CheckResult:
    name: str
    ready: bool
    critical: bool


async def run_checks(checks: list[HealthCheck]) -> list[CheckResult]:
    results = await asyncio.gather(
        *(_probe(check) for check in checks), return_exceptions=False
    )
    return results


async def _probe(check: HealthCheck) -> CheckResult:
    try:
        await asyncio.wait_for(check.probe(), timeout=2.0)
        return CheckResult(name=check.name, ready=True, critical=check.critical)
    except Exception:
        return CheckResult(name=check.name, ready=False, critical=check.critical)
