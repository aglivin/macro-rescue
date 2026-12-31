import datetime as dt
import re
from dataclasses import dataclass

PERIOD = re.compile(r"20\d{2}-Q[1-4]")


def macro_week(day: dt.date) -> int:
    new_year = dt.date(day.year, 1, 1)
    return ((day - new_year).days + new_year.isoweekday() % 7) // 7 + 1


def iso_week(day: dt.date) -> int:
    return day.isocalendar().week


@dataclass(frozen=True)
class Quarter:
    period: str
    iso_weeks: tuple[tuple[int, int], ...]

    @property
    def weeks(self) -> tuple[int, ...]:
        return tuple(week for _, week in self.iso_weeks)

    def contains(self, day: dt.date) -> bool:
        return day.isocalendar()[:2] in self.iso_weeks


def quarter(period: str) -> Quarter:
    year, number = int(period[:4]), int(period[-1])
    first = dt.date(year, number * 3 - 2, 1)
    following = dt.date(year + number // 4, number * 3 % 12 + 1, 1)
    days = (first + dt.timedelta(n) for n in range((following - first).days))
    return Quarter(period, tuple(dict.fromkeys(tuple(day.isocalendar()[:2]) for day in days)))
