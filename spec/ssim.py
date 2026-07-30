#!/usr/bin/env python3
"""Structural similarity between reference and clone checkpoint screenshots.

This is the secondary metric. It exists so Replica Bench is a strict superset
of visual cloning benchmarks: a clone can be scored on how it looks *and* on
whether it works, and the gap between the two numbers is the finding.

Standard Wang et al. SSIM — 11x11 Gaussian window, sigma 1.5, on grayscale —
implemented over numpy so the task image does not need scikit-image.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

C1 = (0.01 * 255) ** 2
C2 = (0.03 * 255) ** 2


def _gaussian_kernel(size: int = 11, sigma: float = 1.5) -> np.ndarray:
    coords = np.arange(size, dtype=np.float64) - (size - 1) / 2.0
    kernel = np.exp(-(coords**2) / (2 * sigma**2))
    return kernel / kernel.sum()


def _blur(img: np.ndarray, kernel: np.ndarray) -> np.ndarray:
    rows = np.apply_along_axis(np.convolve, 1, img, kernel, mode="valid")
    return np.apply_along_axis(np.convolve, 0, rows, kernel, mode="valid")


def ssim(a: np.ndarray, b: np.ndarray) -> float:
    kernel = _gaussian_kernel()
    mu_a, mu_b = _blur(a, kernel), _blur(b, kernel)
    mu_aa, mu_bb, mu_ab = mu_a * mu_a, mu_b * mu_b, mu_a * mu_b
    sigma_aa = _blur(a * a, kernel) - mu_aa
    sigma_bb = _blur(b * b, kernel) - mu_bb
    sigma_ab = _blur(a * b, kernel) - mu_ab
    numerator = (2 * mu_ab + C1) * (2 * sigma_ab + C2)
    denominator = (mu_aa + mu_bb + C1) * (sigma_aa + sigma_bb + C2)
    return float(np.mean(numerator / denominator))


def _load_pair(reference: Path, clone: Path) -> tuple[np.ndarray, np.ndarray]:
    ref = Image.open(reference).convert("L")
    got = Image.open(clone).convert("L")
    if got.size != ref.size:
        # Compare like for like: a clone whose page is a different height is
        # penalised through the pixels, not through a shape mismatch.
        got = got.resize(ref.size, Image.LANCZOS)
    return (
        np.asarray(ref, dtype=np.float64),
        np.asarray(got, dtype=np.float64),
    )


def compare_dirs(reference_dir: Path, clone_dir: Path) -> dict:
    shots = sorted(p.name for p in reference_dir.glob("*.png"))
    per_shot: dict[str, float | None] = {}
    for name in shots:
        clone_shot = clone_dir / name
        if not clone_shot.exists():
            per_shot[name.removesuffix(".png")] = None
            continue
        try:
            ref_arr, clone_arr = _load_pair(reference_dir / name, clone_shot)
            per_shot[name.removesuffix(".png")] = round(ssim(ref_arr, clone_arr), 4)
        except Exception as exc:  # noqa: BLE001 - a broken screenshot scores zero
            print(f"  ssim {name}: {exc}", flush=True)
            per_shot[name.removesuffix(".png")] = None

    # A checkpoint the clone never rendered counts as zero, not as absent —
    # otherwise a clone that only builds one page would score a perfect mean.
    scores = [v if v is not None else 0.0 for v in per_shot.values()]
    return {
        "mean_ssim": round(sum(scores) / len(scores), 4) if scores else 0.0,
        "per_checkpoint": per_shot,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--reference-dir", type=Path, required=True)
    ap.add_argument("--clone-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()

    result = compare_dirs(args.reference_dir, args.clone_dir)
    for name, score in result["per_checkpoint"].items():
        print(f"  SSIM  {name}: {'missing' if score is None else score}", flush=True)
    print(f"\nmean SSIM: {result['mean_ssim']:.4f}", flush=True)
    if args.out:
        args.out.write_text(json.dumps(result, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
