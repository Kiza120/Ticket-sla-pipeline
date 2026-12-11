"""Calculate SLA minutes inside a fixed local weekday support window."""
import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

BUSINESS_FIELDS = ("ticket_id", "queue", "priority", "status", "opened_at", "closed_at")
# Offset-bearing, ISO-style, whole-minute timestamps; optional :00 seconds.
TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(?::00)?(?:Z|[+-][0-9]{2}:[0-9]{2})\Z")
UTC = timezone.utc
DAY = timedelta(days=1)
MAX_AGE = 366 * DAY
SHIFT_START, SHIFT_END = time(9), time(17)


def parse_timestamp(value):
    """Parse an explicit-offset timestamp; normalize before comparisons."""
    if not TIMESTAMP.fullmatch(value):
        raise ValueError("use an offset-bearing ISO 8601 timestamp at whole-minute precision")
    if value[-1] == "Z":
        value = value[:-1] + "+00:00"
    # fromisoformat can normalize an overflowing offset minute component.
    hours, minutes = map(int, value[-5:].split(":"))
    if hours > 23 or minutes > 59 or value.endswith("-00:00"):
        raise ValueError("use an explicit, valid UTC offset")
    try:
        stamp = datetime.fromisoformat(value).astimezone(UTC)
        if not 2 <= stamp.year <= 9998:
            raise ValueError("timestamp out of supported range")
        return stamp
    except OverflowError as error:
        raise ValueError("timestamp out of supported range") from error


def business_minutes(start, end, zone):
    """Count minute overlaps with Mon–Fri 09:00–17:00 in the given timezone.

    Start and end are UTC-normalized. Handle offset changes by comparing
    interval bounds in UTC, never by subtracting local wall-clock times.
    """
    if end < start:
        raise ValueError("end_before_opened")
    if end - start > MAX_AGE:
        raise ValueError("ticket_span_over_366_days")
    if end == start:
        return 0
    day = start.astimezone(zone).date()
    last = end.astimezone(zone).date()
    seconds = 0
    while day <= last:
        if day.weekday() < 5:
            shift_start = datetime.combine(day, SHIFT_START, zone).astimezone(UTC)
            shift_end = datetime.combine(day, SHIFT_END, zone).astimezone(UTC)
            first, final = max(start, shift_start), min(end, shift_end)
            if final > first:
                seconds += (final - first) // timedelta(seconds=1)
        day += DAY
    return seconds // 60


@dataclass(frozen=True)
class BusinessClock:
    zone_name: str
    zone: object
    as_of: datetime

    @classmethod
    def from_options(cls, zone_name, as_of):
        try:
            zone = UTC if zone_name == "UTC" else ZoneInfo(zone_name)
        except (ValueError, ZoneInfoNotFoundError) as error:
            raise ValueError(
                f"Unknown or unavailable timezone: {zone_name}; "
                "install system IANA time-zone data or use --timezone UTC"
            ) from error
        return cls(zone_name, zone, parse_timestamp(as_of))

    def measure(self, status, opened_at, closed_at):
        try:
            opened = parse_timestamp(opened_at)
        except ValueError as error:
            raise ValueError("invalid_opened_at") from error
        if status == "open":
            if closed_at:
                raise ValueError("unexpected_closed_at")
            endpoint = self.as_of
        else:
            try:
                endpoint = parse_timestamp(closed_at)
            except ValueError as error:
                raise ValueError("invalid_closed_at") from error
        if endpoint > self.as_of:
            raise ValueError("closed_after_as_of")
        return business_minutes(opened, endpoint, self.zone)

    def metadata(self):
        return {
            "clock": "business", "timezone": self.zone_name,
            "workdays": ["Mon", "Tue", "Wed", "Thu", "Fri"],
            "shift_start": "09:00", "shift_end": "17:00",
            "public_holidays_excluded": False,
            "as_of_utc": self.as_of.isoformat(), "max_ticket_span_days": 366,
            "sqlite_minutes_column": "elapsed_minutes",
        }
