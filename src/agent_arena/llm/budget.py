"""Hard limits on spending and calls, shared by every LLM player in a run."""

from __future__ import annotations

import threading
from typing import Any

# Failures in a row, across all matches, that mean the provider or the network is down.
MAX_FAILURES_IN_A_ROW = 15


class RunStopped(Exception):
    """The run must end now: a limit was reached or the provider cannot be used."""


class Budget:
    """Reserves the most a call could cost before it is sent, so the cap cannot be overshot."""

    def __init__(self, max_usd: float, max_calls: int):
        self.max_usd = max_usd
        self.max_calls = max_calls
        self.spent_usd = 0.0
        self.calls = 0
        self._reserved_usd = 0.0
        self._failures_in_a_row = 0
        self._stopped: str | None = None
        self._lock = threading.Lock()

    def reserve(self, worst_case_usd: float) -> None:
        with self._lock:
            if self._stopped is None:
                if self.calls >= self.max_calls:
                    self._stopped = f"reached the limit of {self.max_calls} calls"
                elif self.spent_usd + self._reserved_usd + worst_case_usd > self.max_usd:
                    self._stopped = f"the next call could pass the ${self.max_usd:g} budget"
            if self._stopped is not None:
                raise RunStopped(self._stopped)
            self.calls += 1
            self._reserved_usd += worst_case_usd

    def settle(self, worst_case_usd: float, actual_usd: float, *, failed: bool = False) -> None:
        with self._lock:
            self._failures_in_a_row = self._failures_in_a_row + 1 if failed else 0
            if self._failures_in_a_row >= MAX_FAILURES_IN_A_ROW and self._stopped is None:
                # Playing on would record lost turns that say nothing about the model.
                self._stopped = f"{MAX_FAILURES_IN_A_ROW} calls failed in a row"
            self._reserved_usd -= worst_case_usd
            self.spent_usd += actual_usd

    def stop(self, reason: str) -> RunStopped:
        """Refuse all further calls, in every thread."""
        with self._lock:
            self._stopped = self._stopped or reason
        return RunStopped(reason)

    def report(self) -> dict[str, Any]:
        return {
            "calls": self.calls,
            "max_calls": self.max_calls,
            "spent_usd": self.spent_usd,
            "max_usd": self.max_usd,
            "stopped": self._stopped,
        }
