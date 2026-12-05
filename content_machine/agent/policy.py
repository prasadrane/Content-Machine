"""Routing after a review: a pure function, deliberately not a model call.

The model proposes (drafts, critiques); code disposes (whether to spend another
round). Keeping this deterministic makes the agent's control flow testable and
explainable: every stop has a named reason recorded in the run timeline.
"""
from __future__ import annotations

from dataclasses import dataclass

DEFAULT_MAX_REVISIONS = 2
# A revision that gains less than this on the 0-10 composite is a stall.
MIN_IMPROVEMENT = 0.1


@dataclass(frozen=True)
class RouteDecision:
    action: str  # "revise" | "stop"
    reason: str  # "passed_gate" | "max_revisions" | "stalled" | "no_actions" | "needs_revision"

    def as_dict(self) -> dict:
        return {"action": self.action, "reason": self.reason}


def decide(
    composites: list[float],
    required_actions: list[str],
    *,
    gate: float,
    revisions_done: int,
    max_revisions: int = DEFAULT_MAX_REVISIONS,
) -> RouteDecision:
    """Decide what happens after the latest review.

    ``composites`` is every review composite so far, oldest first.
    """
    if not composites:
        raise ValueError("decide() needs at least one review composite")
    latest = composites[-1]
    if latest >= gate:
        return RouteDecision("stop", "passed_gate")
    if revisions_done >= max_revisions:
        return RouteDecision("stop", "max_revisions")
    if len(composites) >= 2 and latest - composites[-2] < MIN_IMPROVEMENT:
        return RouteDecision("stop", "stalled")
    if not [action for action in required_actions if action.strip()]:
        return RouteDecision("stop", "no_actions")
    return RouteDecision("revise", "needs_revision")
