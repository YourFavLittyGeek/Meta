"""How far two reviewers agree beyond chance: Cohen's kappa, unweighted, as `kappa2` in the R package irr."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Agreement:
    n: int
    same: int
    kappa: float | None  # None when both only ever used one and the same answer: there is nothing to agree on beyond chance
    low: float | None  # None as well when the interval cannot be estimated
    high: float | None

    @property
    def share(self) -> float:
        return self.same / self.n if self.n else 0.0


def cohen_kappa(pairs: Sequence[tuple[str, str]]) -> Agreement:
    """With a 95% interval from the large-sample standard error of Fleiss, Cohen and Everitt (1969)."""
    n = len(pairs)
    same = sum(a == b for a, b in pairs)
    if not n:
        return Agreement(0, 0, None, None, None)
    kinds = sorted({x for p in pairs for x in p})
    first = {k: sum(a == k for a, _ in pairs) / n for k in kinds}
    second = {k: sum(b == k for _, b in pairs) / n for k in kinds}
    observed, chance = same / n, sum(first[k] * second[k] for k in kinds)
    if chance >= 1 - 1e-12:
        return Agreement(n, same, None, None, None)
    kappa = (observed - chance) / (1 - chance)
    share = {(i, j): sum(p == (i, j) for p in pairs) / n for i in kinds for j in kinds}
    a = sum(share[k, k] * (1 - (first[k] + second[k]) * (1 - kappa)) ** 2 for k in kinds)
    b = (1 - kappa) ** 2 * sum(share[i, j] * (second[i] + first[j]) ** 2 for i in kinds for j in kinds if i != j)
    c = (kappa - chance * (1 - kappa)) ** 2
    if a + b - c < 1e-12:  # too few or too uniform answers: an interval without any width would only look exact
        return Agreement(n, same, kappa, None, None)
    error = math.sqrt(a + b - c) / ((1 - chance) * math.sqrt(n))
    return Agreement(n, same, kappa, max(-1.0, kappa - 1.959963984540054 * error), min(1.0, kappa + 1.959963984540054 * error))
