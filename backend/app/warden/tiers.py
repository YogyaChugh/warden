"""Tier 1 (a CUSUM per agent) and the rule for when a look from the judge is worth its price."""


class Cusum:
    """One-sided: adds up small shortfalls, so slow drift still alarms."""

    def __init__(self, mu: float, slack: float, h: float) -> None:
        self.mu, self.slack, self.h, self.stat = mu, slack, h, 0.0

    def add(self, similarity: float) -> bool:
        self.stat = max(0.0, self.stat + self.mu - similarity - self.slack)
        return self.stat >= self.h

    @property
    def index(self) -> float:
        """The dashboard's drift index, 0 to 1."""
        return min(1.0, self.stat / self.h)


def worth_a_look(p_drift: float, remaining_tokens: float, judge_tokens: float) -> bool:
    return p_drift * remaining_tokens > judge_tokens
