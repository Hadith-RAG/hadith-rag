"""Retrieval metrics plus the statistics needed to compare methods honestly."""

import random

CUTOFFS = (1, 3, 5, 10)
RESAMPLES = 10_000


def first_hit_rank(retrieved: list[int], gold: list[int]) -> int | None:
    """Rank (from 1) of the first correct hadith, or None."""
    correct = set(gold)
    return next((i for i, n in enumerate(retrieved, 1) if n in correct), None)


def hit_at(rank: int | None, k: int) -> int:
    return int(rank is not None and rank <= k)


def reciprocal_rank(rank: int | None) -> float:
    return 1 / rank if rank else 0.0


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def bootstrap_ci(values: list[float], seed: int = 0) -> tuple[float, float]:
    """95% confidence interval of the mean, by resampling the questions."""
    rng = random.Random(seed)
    means = sorted(mean(rng.choices(values, k=len(values))) for _ in range(RESAMPLES))
    return means[int(0.025 * RESAMPLES)], means[int(0.975 * RESAMPLES) - 1]


def permutation_p(a: list[float], b: list[float], seed: int = 0) -> float:
    """
    Two-sided paired permutation test on the same questions. Small p = the gap
    between the methods is unlikely to be luck.
    """
    diffs = [x - y for x, y in zip(a, b)]
    observed, rng = abs(sum(diffs)), random.Random(seed)
    extreme = sum(
        abs(sum(d if rng.random() < 0.5 else -d for d in diffs)) >= observed - 1e-12
        for _ in range(RESAMPLES)
    )
    return (extreme + 1) / (RESAMPLES + 1)
