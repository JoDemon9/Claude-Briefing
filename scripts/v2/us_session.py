"""NYSE cash equity calendar. Refresh the exchange schedule after 2028."""
from datetime import datetime, time
from zoneinfo import ZoneInfo

NY = ZoneInfo('America/New_York')

# Official US cash equity early closes. Unlisted weekdays use regular hours.
# https://www.nyse.com/trade/hours-calendars
# https://www.nasdaq.com/holidayandtradinghours
_US_EQUITY_EARLY_CLOSES = frozenset({
    '2026-11-27', '2026-12-24',
    '2027-11-26',
    '2028-07-03', '2028-11-24',
})


# Observed closures from the same NYSE calendar, including Good Friday.
HOLIDAYS = frozenset("""
2026-01-01 2026-01-19 2026-02-16 2026-04-03 2026-05-25 2026-06-19 2026-07-03 2026-09-07 2026-11-26 2026-12-25
2027-01-01 2027-01-18 2027-02-15 2027-03-26 2027-05-31 2027-06-18 2027-07-05 2027-09-06 2027-11-25 2027-12-24
2028-01-17 2028-02-21 2028-04-14 2028-05-29 2028-06-19 2028-07-04 2028-09-04 2028-11-23 2028-12-25
""".split())


class CalendarUnavailable(ValueError):
    """No reviewed NYSE schedule for the observation year."""


def closing_time(day):
    if day.year > 2028:
        raise CalendarUnavailable(f'NYSE calendar ends in 2028; refresh before classifying {day}')
    if day.weekday() >= 5 or day.isoformat() in HOLIDAYS:
        return None
    hour = 13 if day.isoformat() in _US_EQUITY_EARLY_CLOSES else 16
    return datetime.combine(day, time(hour), NY)
