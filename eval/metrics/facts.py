"""Fact metrics: precision, junk rate, recall (ADR 0016).

A fact counts as right when its key is in the truth set. Pure functions, no dependency.
Precision and junk rate have no value when no fact was derived: that is `None`, never 0 or 1.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class FactScore:
    derived: int
    correct: int
    true_total: int

    @property
    def precision(self) -> float | None:
        return None if self.derived == 0 else self.correct / self.derived

    @property
    def junk_rate(self) -> float | None:
        precision = self.precision
        return None if precision is None else 1.0 - precision

    @property
    def recall(self) -> float | None:
        return None if self.true_total == 0 else self.correct / self.true_total


def fact_score(derived: set[str], truth: set[str]) -> FactScore:
    return FactScore(len(derived), len(derived & truth), len(truth))
