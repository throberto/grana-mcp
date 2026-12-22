"""Brazilian banking business days (national holidays, no state or city ones). Pure."""

from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache

FIXED = ((1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (11, 20), (12, 25))
# Days from Easter: Carnival Monday and Tuesday, Good Friday, Corpus Christi.
FROM_EASTER = (-48, -47, -2, 60)


def easter(year: int) -> date:
    """Gregorian Easter (anonymous algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (a + 11 * h) // 319
    r = (2 * e + 2 * i - k - h + m + 32) % 7
    month = (h - m + r + 90) // 25
    return date(year, month, (h - m + r + month + 19) % 32)


@lru_cache(maxsize=16)
def holidays(year: int) -> frozenset[date]:
    sunday = easter(year)
    return frozenset(
        [date(year, m, d) for m, d in FIXED] + [sunday + timedelta(days=n) for n in FROM_EASTER]
    )


def is_business_day(d: date) -> bool:
    return d.weekday() < 5 and d not in holidays(d.year)


def next_business_day(d: date) -> date:
    """``d`` itself when it is a business day."""
    while not is_business_day(d):
        d += timedelta(days=1)
    return d
