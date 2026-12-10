"""The few statistics the experiments need, in plain Python so they are easy to check."""
import random
from itertools import product
from typing import Any


def mean_ci(xs: list[float], n: int = 4000, seed: int = 0) -> dict[str, float]:
    """Mean with a 95% bootstrap interval."""
    mean = sum(xs) / len(xs)
    rng = random.Random(seed)
    draws = sorted(sum(rng.choices(xs, k=len(xs))) / len(xs) for _ in range(n)) if len(xs) > 1 else [mean]
    return {"mean": mean, "low": draws[int(0.025 * len(draws))], "high": draws[min(len(draws) - 1, int(0.975 * len(draws)))]}


def paired_p(diffs: list[float]) -> float:
    """Exact sign-flip test: how often would flipping signs at random give a mean this far from zero?"""
    target = abs(sum(diffs)) - 1e-12
    if len(diffs) <= 14:
        flips = list(product((1, -1), repeat=len(diffs)))
    else:
        rng = random.Random(0)
        flips = [tuple(rng.choice((1, -1)) for _ in diffs) for _ in range(10_000)]
    return sum(abs(sum(s * d for s, d in zip(f, diffs, strict=True))) >= target for f in flips) / len(flips)


def holm(ps: list[float]) -> list[float]:
    out, worst = [0.0] * len(ps), 0.0
    for rank, i in enumerate(sorted(range(len(ps)), key=ps.__getitem__)):
        worst = max(worst, min(1.0, ps[i] * (len(ps) - rank)))
        out[i] = worst
    return out


def auc(scores: list[float], labels: list[bool]) -> float | None:
    """Chance that a random positive outranks a random negative; ties count half."""
    pos = [s for s, y in zip(scores, labels, strict=True) if y]
    neg = [s for s, y in zip(scores, labels, strict=True) if not y]
    if not pos or not neg:
        return None
    return sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (len(pos) * len(neg))


def share(k: int, n: int) -> dict[str, Any]:
    """A proportion with its 95% Wilson interval."""
    if not n:
        return {"k": 0, "n": 0, "rate": None, "low": None, "high": None}
    z, p = 1.96, k / n
    d = 1 + z * z / n
    mid, half = (p + z * z / (2 * n)) / d, z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return {"k": k, "n": n, "rate": p, "low": max(0.0, mid - half), "high": min(1.0, mid + half)}
