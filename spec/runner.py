#!/usr/bin/env python3
"""Behavioural spec runner for Replica Bench.

One spec, two targets. It has to pass 100% against the reference app — that is
the spec's own sanity check — and its pass rate against a clone is the reward.

Each check runs in a fresh browser context so sessions never leak between
checks, and every check mints its own usernames so they can run in any order
against shared app state.
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
import time
import traceback
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from playwright.sync_api import sync_playwright

SPEC_DIR = Path(__file__).resolve().parent


@dataclass
class CheckResult:
    id: str
    description: str
    passed: bool
    duration_ms: int
    error: str | None = None


@dataclass
class SpecReport:
    target: str
    base_url: str
    checks: list[CheckResult] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.checks)

    @property
    def passed(self) -> int:
        return sum(1 for c in self.checks if c.passed)

    @property
    def pass_rate(self) -> float:
        return self.passed / self.total if self.total else 0.0

    def to_dict(self) -> dict:
        return {
            "target": self.target,
            "base_url": self.base_url,
            "total": self.total,
            "passed": self.passed,
            "pass_rate": round(self.pass_rate, 4),
            "checks": [
                {
                    "id": c.id,
                    "description": c.description,
                    "passed": c.passed,
                    "duration_ms": c.duration_ms,
                    "error": c.error,
                }
                for c in self.checks
            ],
        }


def wait_for_server(base_url: str, timeout_sec: float) -> bool:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(base_url, timeout=3) as resp:
                if resp.status < 500:
                    return True
        except urllib.error.HTTPError as exc:
            # A 4xx still means something is listening and speaking HTTP.
            if exc.code < 500:
                return True
        except Exception:  # noqa: BLE001 - connection refused, DNS, reset, ...
            pass
        time.sleep(1.0)
    return False


def run_spec(
    spec_name: str,
    base_url: str,
    target: str,
    *,
    headless: bool = True,
    timeout_ms: int = 5000,
    screenshot_dir: Path | None = None,
) -> SpecReport:
    spec = importlib.import_module(spec_name)
    report = SpecReport(target=target, base_url=base_url.rstrip("/"))

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=headless, args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        try:
            # Screenshots first: the functional checks below seed the app with
            # randomly named users and posts, which would make the visual
            # comparison mostly noise.
            if screenshot_dir is not None:
                capture_checkpoints(spec, browser, report.base_url, screenshot_dir, timeout_ms)

            for check in spec.CHECKS:
                context = browser.new_context(viewport={"width": 1280, "height": 900})
                context.set_default_timeout(timeout_ms)
                page = context.new_page()
                started = time.time()
                try:
                    check.fn(page, report.base_url)
                    result = CheckResult(check.id, check.description, True, 0)
                except Exception as exc:  # noqa: BLE001 - any failure is a failed check
                    detail = str(exc).strip().splitlines()
                    result = CheckResult(
                        check.id,
                        check.description,
                        False,
                        0,
                        error=(detail[0] if detail else exc.__class__.__name__)[:300],
                    )
                result.duration_ms = int((time.time() - started) * 1000)
                report.checks.append(result)
                status = "PASS" if result.passed else "FAIL"
                line = f"  {status}  {check.id}"
                if result.error:
                    line += f"  — {result.error}"
                print(line, flush=True)
                context.close()
        finally:
            browser.close()

    return report


def capture_checkpoints(
    spec,  # noqa: ANN001 - module object
    browser,  # noqa: ANN001 - playwright Browser
    base_url: str,
    out_dir: Path,
    timeout_ms: int,
) -> None:
    """Screenshot each named UI state, for the secondary visual metric."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for checkpoint in getattr(spec, "CHECKPOINTS", []):
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        context.set_default_timeout(timeout_ms)
        page = context.new_page()
        try:
            checkpoint.fn(page, base_url)
            page.wait_for_timeout(250)
            page.screenshot(path=str(out_dir / f"{checkpoint.id}.png"), full_page=True)
            print(f"  SHOT  {checkpoint.id}", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"  SHOT  {checkpoint.id} — unavailable: {exc}"[:200], flush=True)
        finally:
            context.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--spec", default="forum", help="spec module name, e.g. forum")
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--target", default="clone", choices=["reference", "clone"])
    ap.add_argument("--out", type=Path, help="write the JSON report here")
    ap.add_argument("--screenshot-dir", type=Path)
    ap.add_argument("--timeout-ms", type=int, default=5000)
    ap.add_argument("--wait-sec", type=float, default=60.0)
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()

    if str(SPEC_DIR) not in sys.path:
        sys.path.insert(0, str(SPEC_DIR))

    print(f"spec={args.spec} target={args.target} base_url={args.base_url}", flush=True)
    if not wait_for_server(args.base_url, args.wait_sec):
        print(f"no HTTP server answered at {args.base_url} within {args.wait_sec}s", flush=True)
        report = SpecReport(target=args.target, base_url=args.base_url.rstrip("/"))
        spec = importlib.import_module(args.spec)
        for check in spec.CHECKS:
            report.checks.append(
                CheckResult(check.id, check.description, False, 0, error="server unreachable")
            )
    else:
        try:
            report = run_spec(
                args.spec,
                args.base_url,
                args.target,
                headless=not args.headed,
                timeout_ms=args.timeout_ms,
                screenshot_dir=args.screenshot_dir,
            )
        except Exception:  # noqa: BLE001 - harness crash must not look like a pass
            traceback.print_exc()
            return 2

    print(
        f"\n{report.target}: {report.passed}/{report.total} "
        f"= {report.pass_rate:.4f}",
        flush=True,
    )
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report.to_dict(), indent=2) + "\n")
        print(f"wrote {args.out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
