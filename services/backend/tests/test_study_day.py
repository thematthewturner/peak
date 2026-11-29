"""Days are Addison's days (APP_TIMEZONE), not UTC days or the host's days."""
from datetime import date, datetime, timezone

from peak.db import study_day


def test_evening_utc_timestamp_is_still_today_in_eastern_time():
    # 8:30 pm Eastern on Nov 28 is 01:30 UTC on Nov 29.
    assert study_day("2026-11-29T01:30:00+00:00") == date(2026, 11, 28)
    assert study_day("2026-11-29T01:30:00.000Z") == date(2026, 11, 28)
    assert study_day(datetime(2026, 11, 29, 1, 30, tzinfo=timezone.utc)) == date(2026, 11, 28)


def test_morning_utc_timestamp_and_bare_dates():
    assert study_day("2026-11-28T14:00:00+00:00") == date(2026, 11, 28)
    assert study_day("2026-11-28") == date(2026, 11, 28)  # a stored study day stays as-is
    assert study_day(datetime(2026, 11, 29, 1, 30)) == date(2026, 11, 28)  # naive means UTC


def test_now_is_a_date():
    assert isinstance(study_day(), date)
