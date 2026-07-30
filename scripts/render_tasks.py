#!/usr/bin/env python3
"""Assemble self-contained Harbor task directories under dist/tasks.

The reference apps, the spec harness and the image plumbing are shared, but a
Harbor task has to be a single directory whose Docker build context is its own
`environment/`. Rendering keeps one copy of each shared file in the repo
instead of three drifting ones in the task directories.
"""

from __future__ import annotations

import argparse
import json
import shutil
import stat
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist" / "tasks"

# Shared harness modules, copied into every task image.
SHARED_SPEC = ["runner.py", "speclib.py", "ssim.py", "verify.py"]

APPS = ["forum", "todo", "kanban"]


def discover_apps() -> list[str]:
    return [
        name
        for name in APPS
        if (ROOT / "apps" / name / "app.py").exists()
        and (ROOT / "spec" / f"{name}.py").exists()
        and (ROOT / "tasks" / name).is_dir()
    ]


def write(path: Path, text: str, *, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    if executable:
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def render_app(app: str, image: str) -> Path:
    task_dir = DIST / f"replica-bench__{app}"
    if task_dir.exists():
        shutil.rmtree(task_dir)
    env_dir = task_dir / "environment"

    # environment/
    shutil.copyfile(ROOT / "image" / "Dockerfile", _mk(env_dir / "Dockerfile"))
    for name in ("start-reference", "replica-boot.sh"):
        target = _mk(env_dir / "bin" / name)
        shutil.copyfile(ROOT / "image" / "bin" / name, target)
        target.chmod(0o755)
    shutil.copyfile(ROOT / "apps" / app / "app.py", _mk(env_dir / "reference" / "app.py"))
    for name in [*SHARED_SPEC, f"{app}.py"]:
        shutil.copyfile(ROOT / "spec" / name, _mk(env_dir / "spec" / name))

    # task root
    shutil.copyfile(ROOT / "tasks" / app / "instruction.md", _mk(task_dir / "instruction.md"))
    toml = (ROOT / "tasks" / app / "task.toml").read_text().replace("{{IMAGE}}", image)
    write(task_dir / "task.toml", toml)

    write(
        task_dir / "tests" / "test.sh",
        (ROOT / "image" / "test.sh").read_text().replace("{{SPEC}}", app),
        executable=True,
    )
    write(
        task_dir / "solution" / "solve.sh",
        (ROOT / "image" / "solve.sh").read_text(),
        executable=True,
    )
    # Harbor uploads solution/ only for oracle runs, so the reference source can
    # ride along here without an agent ever seeing it.
    shutil.copyfile(ROOT / "apps" / app / "app.py", _mk(task_dir / "solution" / "app.py"))
    return task_dir


def _mk(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--image-repo",
        default="us-east1-docker.pkg.dev/fystash/replica-bench",
        help="registry repo; each app becomes <repo>/<app>:<tag>",
    )
    ap.add_argument("--tag", default="0.1.0")
    ap.add_argument("--apps", nargs="*", help="defaults to every app that exists")
    args = ap.parse_args()

    apps = args.apps or discover_apps()
    if not apps:
        print("no complete apps found")
        return 1

    DIST.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for app in apps:
        image = f"{args.image_repo}/{app}:{args.tag}"
        task_dir = render_app(app, image)
        manifest[app] = {"task_dir": str(task_dir), "image": image}
        print(f"rendered {task_dir.relative_to(ROOT)}  image={image}")

    (DIST / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
