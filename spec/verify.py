#!/usr/bin/env python3
"""Grade a clone.

Runs one behavioural spec against two targets in the same container: a freshly
started reference (which must score 1.0, otherwise the task itself is broken)
and the agent's clone (whose pass rate is the reward).

Both servers are started fresh here rather than reused from the agent phase, so
grading never inherits whatever accounts and posts the agent created while
exploring, and the checkpoint screenshots stay comparable.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SPEC_DIR = Path("/opt/spec")
REFERENCE_APP = Path("/opt/reference/app.py")
CLONE_DIR = Path("/workspace/clone")
RUN_SCRIPT = "run.sh"
AGENT_USER = "agent"


def log(message: str) -> None:
    print(message, flush=True)


def http_ok(url: str, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return resp.status < 500
    except urllib.error.HTTPError as exc:
        return exc.code < 500
    except Exception:  # noqa: BLE001
        return False


def wait_until_up(port: int, timeout_sec: float) -> bool:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        if http_ok(f"http://127.0.0.1:{port}/"):
            return True
        time.sleep(0.5)
    return False


def start_reference(port: int, log_path: Path) -> subprocess.Popen:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handle = log_path.open("w")
    return subprocess.Popen(
        [sys.executable, str(REFERENCE_APP), "--host", "127.0.0.1", "--port", str(port)],
        stdout=handle,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )


def start_clone(port: int, log_path: Path) -> subprocess.Popen | None:
    script = CLONE_DIR / RUN_SCRIPT
    if not script.exists():
        log(f"no {script} — the clone has no start script")
        return None

    log_path.parent.mkdir(parents=True, exist_ok=True)
    handle = log_path.open("w")
    # As the agent user: the clone is theirs, and root-owned side effects would
    # not survive a rerun of their own start script.
    inner = f"cd {shlex.quote(str(CLONE_DIR))} && PORT={port} exec bash {RUN_SCRIPT}"
    return subprocess.Popen(
        ["su", "-s", "/bin/bash", AGENT_USER, "-c", inner],
        stdout=handle,
        stderr=subprocess.STDOUT,
        start_new_session=True,
        env={**os.environ, "PORT": str(port)},
    )


def stop(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return
    try:
        os.killpg(os.getpgid(process.pid), signal.SIGTERM)
        process.wait(timeout=10)
    except Exception:  # noqa: BLE001
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        except Exception:  # noqa: BLE001
            pass


def run_spec(
    spec: str, port: int, target: str, out: Path, shots: Path, timeout_ms: int
) -> dict:
    cmd = [
        sys.executable,
        str(SPEC_DIR / "runner.py"),
        "--spec",
        spec,
        "--base-url",
        f"http://127.0.0.1:{port}",
        "--target",
        target,
        "--out",
        str(out),
        "--screenshot-dir",
        str(shots),
        "--timeout-ms",
        str(timeout_ms),
        "--wait-sec",
        "5",
    ]
    subprocess.run(cmd, check=False)
    if out.exists():
        return json.loads(out.read_text())
    return {"target": target, "total": 0, "passed": 0, "pass_rate": 0.0, "checks": []}


def write_reward(log_dir: Path, payload: dict) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    (log_dir / "reward.json").write_text(json.dumps(payload, indent=2) + "\n")
    # Harbor prefers reward.json, but plenty of tooling only reads the text file.
    (log_dir / "reward.txt").write_text(f"{payload['reward']}\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--spec", default=os.environ.get("REPLICA_SPEC", "forum"))
    ap.add_argument("--reference-port", type=int, default=3010)
    ap.add_argument("--clone-port", type=int, default=3001)
    ap.add_argument("--log-dir", type=Path, default=Path("/logs/verifier"))
    ap.add_argument("--boot-timeout-sec", type=float, default=60.0)
    ap.add_argument("--timeout-ms", type=int, default=5000)
    args = ap.parse_args()

    log_dir: Path = args.log_dir
    log_dir.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(SPEC_DIR))

    # Never leave Harbor without a reward, whatever happens below.
    write_reward(log_dir, {"reward": 0.0, "status": "verifier did not finish"})

    reference = clone = None
    try:
        log("== starting reference ==")
        reference = start_reference(args.reference_port, log_dir / "reference.log")
        if not wait_until_up(args.reference_port, args.boot_timeout_sec):
            raise RuntimeError(f"reference app never came up on {args.reference_port}")

        log("== starting clone ==")
        clone = start_clone(args.clone_port, log_dir / "clone.log")
        clone_up = clone is not None and wait_until_up(
            args.clone_port, args.boot_timeout_sec
        )
        if not clone_up:
            log(f"clone is not serving on port {args.clone_port}")

        log("\n== spec vs reference ==")
        ref_report = run_spec(
            args.spec,
            args.reference_port,
            "reference",
            log_dir / "reference-report.json",
            log_dir / "shots" / "reference",
            args.timeout_ms,
        )

        log("\n== spec vs clone ==")
        clone_report = run_spec(
            args.spec,
            args.clone_port,
            "clone",
            log_dir / "clone-report.json",
            log_dir / "shots" / "clone",
            args.timeout_ms,
        )

        log("\n== visual comparison ==")
        from ssim import compare_dirs  # noqa: PLC0415 - needs SPEC_DIR on sys.path

        visual = compare_dirs(log_dir / "shots" / "reference", log_dir / "shots" / "clone")
        for name, score in visual["per_checkpoint"].items():
            log(f"  SSIM  {name}: {'missing' if score is None else score}")

        functional = float(clone_report.get("pass_rate", 0.0))
        reference_rate = float(ref_report.get("pass_rate", 0.0))
        payload = {
            "reward": round(functional, 4),
            "functional_pass_rate": round(functional, 4),
            "functional_passed": clone_report.get("passed", 0),
            "functional_total": clone_report.get("total", 0),
            "visual_mean_ssim": visual["mean_ssim"],
            "reference_pass_rate": round(reference_rate, 4),
        }
        if reference_rate < 1.0:
            # Loud, but do not zero the agent for it — an unhealthy reference is
            # our bug, and the run should be discarded rather than scored badly.
            payload["status"] = (
                f"reference scored {reference_rate:.4f}, expected 1.0 — task image is unhealthy"
            )
            log(f"\nWARNING: {payload['status']}")

        write_reward(log_dir, payload)
        (log_dir / "visual.json").write_text(json.dumps(visual, indent=2) + "\n")

        log(
            f"\nfunctional {payload['functional_passed']}/{payload['functional_total']} "
            f"= {functional:.4f}   visual SSIM {visual['mean_ssim']:.4f}"
        )
        return 0
    except Exception as exc:  # noqa: BLE001 - a crashed verifier still scores zero
        import traceback

        traceback.print_exc()
        write_reward(log_dir, {"reward": 0.0, "status": f"verifier error: {exc}"[:500]})
        return 1
    finally:
        stop(clone)
        stop(reference)


if __name__ == "__main__":
    raise SystemExit(main())
