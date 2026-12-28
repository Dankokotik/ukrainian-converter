from collections import Counter
from datetime import date


class Limits:
    """Per-user limits, kept in memory: a restart resets them."""

    def __init__(self, daily_limit: int, max_active: int) -> None:
        self.daily_limit = daily_limit
        self.max_active = max_active
        self.active: set[int] = set()
        self._day = date.today()
        self._used: Counter[int] = Counter()

    def daily_reached(self, user_id: int) -> bool:
        if self._day != date.today():
            self._day = date.today()
            self._used.clear()
        return self._used[user_id] >= self.daily_limit

    def overloaded(self) -> bool:
        return len(self.active) >= self.max_active

    def count_video(self, user_id: int) -> None:
        self._used[user_id] += 1
