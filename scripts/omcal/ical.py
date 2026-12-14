"""Just enough iCalendar (RFC 5545) to read events from a CalDAV server.

    parse(text)            the components, nested: VCALENDAR > VEVENT > VALARM
    value_time(prop)       DTSTART and friends as a date or an aware datetime
    duration(text)         "-PT15M" as a timedelta
    occurrences(ev, ...)   a series' starts inside a window, when the server
                           handed back a rule instead of expanding it (or
                           couldn't expand it: see caldav.fetch)

Only what the calendar shows is read. VTIMEZONE bodies are skipped: a TZID is
looked up in the system's zoneinfo instead, which is what Fastmail and most
servers write (IANA names like "America/Chicago"). Outlook's Windows names
("GMT Standard Time", or a display name like "(UTC+01:00) Amsterdam, ...")
are looked up in CLDR's table (winzones.py). A TZID that is neither (Outlook's
"Customized Time Zone", or a made-up one) falls back to this machine's own
zone, with a warning: never a crash.
"""

import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import winzones

# Properties whose values are TEXT, and so carry backslash escapes.
TEXT = {"SUMMARY", "LOCATION", "DESCRIPTION", "COMMENT", "CATEGORIES"}


def warn(msg):
    print("calendar: " + msg, file=sys.stderr)


# ------------------------------------------------------------------ parse

class Component:
    """One BEGIN..END block: its properties in order, and the blocks inside."""

    def __init__(self, name):
        self.name, self.props, self.subs = name, [], []

    def get(self, name):
        """The first property called name, as (value, params), or None."""
        return next(((v, p) for n, p, v in self.props if n == name), None)

    def value(self, name, default=""):
        got = self.get(name)
        return got[0] if got else default

    def all(self, name):
        return [(v, p) for n, p, v in self.props if n == name]

    def find(self, name):
        """Every component called name, at any depth below this one."""
        out = []
        for s in self.subs:
            if s.name == name:
                out.append(s)
            out.extend(s.find(name))
        return out


def unfold(text):
    """Logical lines: a line that starts with a space or tab continues the last."""
    out = []
    for line in re.split(r"\r\n|\n|\r", text):
        if line[:1] in (" ", "\t") and out:
            out[-1] += line[1:]
        elif line:
            out.append(line)
    return out


def split_line(line):
    """ "DTSTART;TZID=America/Chicago:20261002T090000" as (name, params, value).

    Parameter values may be quoted, and a quoted one may hold ":" or ";"
    (CN="Smith; Jo"), so this scans rather than splits.
    """
    i, n = 0, len(line)
    while i < n and line[i] not in ";:":
        i += 1
    name, params = line[:i].upper(), {}
    while i < n and line[i] == ";":
        j = i + 1
        while j < n and line[j] not in "=;:":
            j += 1
        key = line[i + 1:j].upper()
        vals, i = [], j
        if i < n and line[i] == "=":
            i += 1
            while True:
                if i < n and line[i] == '"':
                    end = line.find('"', i + 1)
                    end = n if end < 0 else end
                    vals.append(line[i + 1:end])
                    i = end + 1
                else:
                    j = i
                    while j < n and line[j] not in ",;:":
                        j += 1
                    vals.append(line[i:j])
                    i = j
                if i < n and line[i] == ",":
                    i += 1
                    continue
                break
        params[key] = ",".join(vals)
    return name, params, line[i + 1:] if i < n else ""


def unescape(text):
    return re.sub(r"\\([\\;,nN])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), text)


def parse(text):
    """The whole iCalendar text as a root Component holding its VCALENDARs.

    Lenient: an unmatched END is ignored and an unclosed BEGIN is closed at
    the end, so one broken event can't hide the rest.
    """
    root = Component("")
    stack = [root]
    for line in unfold(text):
        name, params, value = split_line(line)
        if name == "BEGIN":
            c = Component(value.strip().upper())
            stack[-1].subs.append(c)
            stack.append(c)
        elif name == "END":
            if len(stack) > 1 and stack[-1].name == value.strip().upper():
                stack.pop()
        elif not _in_zone(stack):
            stack[-1].props.append((name, params, unescape(value) if name in TEXT else value))
    return root


def _in_zone(stack):
    # A VTIMEZONE's STANDARD/DAYLIGHT blocks are never read: see the docstring.
    return any(c.name == "VTIMEZONE" for c in stack)


# ------------------------------------------------------------------ times

def _local_zone():
    """This machine's zone, including the daylight-saving rules for a date.

    datetime.now().astimezone().tzinfo is a fixed offset of today on this
    Python, so an October event read in November would be an hour out.
    """
    current = datetime.now().astimezone().tzinfo
    key = getattr(current, "key", None)
    if key:
        try:
            return ZoneInfo(key)
        except (ZoneInfoNotFoundError, ValueError):
            pass
    name = os.environ.get("TZ") or ""
    if name and name != "localtime":
        try:
            return ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError):
            pass
    try:
        name = os.path.realpath("/etc/localtime").split("/zoneinfo/", 1)[1]
        return ZoneInfo(name)
    except (IndexError, OSError, ZoneInfoNotFoundError, ValueError):
        return current


def zone_name(tzid):
    """The IANA name a TZID stands for, or "" when it names no zone known here."""
    # Some writers prefix the IANA name ("/mozilla.org/20050126_1/America/Chicago").
    parts = (tzid or "").strip().strip('"').strip("/").split("/")
    for k in range(len(parts)):
        name = "/".join(parts[k:])
        try:
            ZoneInfo(name)
            return name
        except (ZoneInfoNotFoundError, ValueError):
            continue
    return winzones.iana(tzid)


_unknown = set()


def zone(tzid):
    """A TZID as a tzinfo; this machine's zone when nothing here knows it."""
    if tzid:
        name = zone_name(tzid)
        if name:
            return ZoneInfo(name)
        if tzid not in _unknown:
            _unknown.add(tzid)
            warn("unknown time zone %r; reading its times as this machine's" % tzid)
    return _local_zone()


def parse_time(text, tzid=None, is_date=False):
    """One DATE or DATE-TIME value: a date, or an aware datetime.

    "...Z" is UTC; a TZID is that zone; neither is "floating", the same wall
    time wherever you are, so it's taken in this machine's zone.
    """
    t = text.strip()
    if is_date or len(t) == 8:
        return date(int(t[:4]), int(t[4:6]), int(t[6:8]))
    dt = datetime(int(t[:4]), int(t[4:6]), int(t[6:8]), int(t[9:11]), int(t[11:13]), int(t[13:15] or 0))
    if t.endswith("Z"):
        return dt.replace(tzinfo=timezone.utc)
    return dt.replace(tzinfo=zone(tzid))


def value_time(prop):
    """A (value, params) property as a date or datetime, or None."""
    if not prop or not prop[0].strip():
        return None
    value, params = prop
    return parse_time(value.split(",")[0], params.get("TZID"), params.get("VALUE", "").upper() == "DATE")


def value_times(props):
    """Every value of properties that may list several (EXDATE, RDATE).

    An RDATE may be a PERIOD ("20261204T150000Z/PT1H"); its start is the time.
    """
    out = []
    for value, params in props:
        for v in value.split(","):
            v = v.split("/", 1)[0]
            if v.strip():
                out.append(parse_time(v, params.get("TZID"), params.get("VALUE", "").upper() == "DATE"))
    return out


def duration(text):
    """An iCalendar duration ("P1D", "-PT15M", "P1W") as a timedelta, or None."""
    m = re.match(r"^([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$", (text or "").strip())
    if not m or not any(m.groups()[1:]):
        return None
    w, d, h, mi, s = (int(x or 0) for x in m.groups()[1:])
    td = timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=s)
    return -td if m.group(1) == "-" else td


def instant_key(t):
    """A start as a comparable key: the date for all-day, the UTC instant otherwise."""
    if isinstance(t, datetime):
        return t.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return t.strftime("%Y%m%d")


# ------------------------------------------------------------- recurrence

DAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
FREQS = {"DAILY", "WEEKLY", "MONTHLY", "YEARLY"}
# The rule parts this expander follows. Anything else (BYWEEKNO, BYYEARDAY,
# BYHOUR and the finer frequencies...) gets the first occurrence only.
UNDERSTOOD = {"FREQ", "INTERVAL", "COUNT", "UNTIL", "WKST", "BYDAY", "BYMONTHDAY", "BYMONTH", "BYSETPOS"}
# However odd the rule, the expander stops after this many periods.
MAX_STEPS = 5000
# Nor does it follow a BY* list longer than this (after repeats are dropped):
# each entry is looked at in every period, so a rule from someone else's
# calendar listing thousands of days that never come ("6MO,6MO,...") would
# otherwise cost seconds of every sync.
MAX_PARTS = 64


def rule(text):
    """ "FREQ=WEEKLY;BYDAY=MO,WE" as {"FREQ": "WEEKLY", "BYDAY": "MO,WE"}."""
    out = {}
    for part in text.split(";"):
        k, _, v = part.partition("=")
        if k.strip():
            out[k.strip().upper()] = v.strip().upper()
    return out


def _ints(text, lo, hi):
    """ "1,-1" as [1, -1]: each within lo..hi and never 0, or ValueError."""
    out = _parts([int(x) for x in text.split(",")])
    if any(not x or not lo <= x <= hi for x in out):
        raise ValueError(text)
    return out


def _parts(values):
    """A BY* list without its repeats, in order, or ValueError past MAX_PARTS."""
    out = list(dict.fromkeys(values))
    if len(out) > MAX_PARTS:
        raise ValueError("%d values" % len(out))
    return out


def occurrences(start, rrule, window_end, uid="", window_start=None):
    """A series' occurrence starts, from its first through window_end.

    start is the series' DTSTART (a date or an aware datetime); occurrences
    keep its wall-clock time in its own zone, so a 9:00 meeting stays at 9:00
    across a DST change. COUNT counts from the first occurrence, wherever the
    window starts. window_start, when given, lets a rule without COUNT skip
    the years before the window (a daily series begun in 2010 would otherwise
    run out of steps before it got there); starts before it may still come
    back, so the caller filters. A rule this can't follow yields just the
    first occurrence, with a warning: a calendar with one event too few beats
    a wrong one.
    """
    r = rule(rrule)
    freq = r.get("FREQ")
    if freq not in FREQS or set(r) - UNDERSTOOD:
        warn("can't follow the rule %r of %s; showing only its first occurrence" % (rrule, uid or "an event"))
        return [start]
    try:
        interval = max(1, int(r.get("INTERVAL", "1")))
        count = int(r["COUNT"]) if "COUNT" in r else None
        until = _until(r.get("UNTIL"), start)
        days = _parts(_byday(x) for x in r["BYDAY"].split(",")) if "BYDAY" in r else []
        monthdays = _ints(r["BYMONTHDAY"], -31, 31) if "BYMONTHDAY" in r else []
        months = _ints(r["BYMONTH"], 1, 12) if "BYMONTH" in r else []
        setpos = _ints(r["BYSETPOS"], -366, 366) if "BYSETPOS" in r else []
    except (ValueError, KeyError):
        warn("can't read the rule %r of %s; showing only its first occurrence" % (rrule, uid or "an event"))
        return [start]
    if freq in ("DAILY", "WEEKLY") and any(n for n, _ in days):
        # "2TU" means something only within a month or a year.
        warn("a %s rule with numbered days (%r) in %s; showing only its first occurrence"
             % (freq.lower(), rrule, uid or "an event"))
        return [start]
    if not isinstance(start, datetime) and isinstance(window_end, datetime):
        window_end = window_end.date()
    d0 = start.date() if isinstance(start, datetime) else start
    first = _skip(freq, d0, window_start, interval) if count is None and window_start is not None else 0
    wkst = DAYS.get(r.get("WKST"), 0)
    out = []
    for step in range(first, first + MAX_STEPS):
        try:
            found = sorted(set(_period(freq, d0, step * interval, days, monthdays, months, wkst)))
        except (ValueError, OverflowError):
            # Past the year 9999: a rule that never matches, with a long interval.
            return out
        if setpos:
            found = sorted({found[p - 1 if p > 0 else p] for p in setpos if -len(found) <= p <= len(found)})
        for day in found:
            t = _at(start, day)
            if t < start:
                continue
            if (until is not None and t > until) or (count is not None and len(out) >= count) or t > window_end:
                return out
            out.append(t)
    return out


def _skip(freq, d0, window_start, interval):
    """Whole periods (of the rule's interval) to pass over before window_start,
    less one to spare, so nothing near its start is missed."""
    lo = window_start.date() if isinstance(window_start, datetime) else window_start
    if lo <= d0:
        return 0
    if freq == "DAILY":
        n = (lo - d0).days
    elif freq == "WEEKLY":
        n = (lo - d0).days // 7
    elif freq == "MONTHLY":
        n = (lo.year - d0.year) * 12 + lo.month - d0.month
    else:
        n = lo.year - d0.year
    return max(0, n // interval - 1)


def _byday(text):
    """ "2TU" as (2, 1), "-1FR" as (-1, 4), "MO" as (0, 0)."""
    m = re.match(r"^([+-]?\d{1,2})?(MO|TU|WE|TH|FR|SA|SU)$", text.strip())
    if not m or abs(int(m.group(1) or 0)) > 53:
        raise ValueError(text)
    return int(m.group(1) or 0), DAYS[m.group(2)]


def _until(text, start):
    """UNTIL in start's own terms: a date for an all-day series, else an instant."""
    if not text:
        return None
    t = parse_time(text)
    if isinstance(start, datetime):
        if not isinstance(t, datetime):
            # A date-only UNTIL on a timed series: through the end of that day.
            t = datetime(t.year, t.month, t.day, 23, 59, 59, tzinfo=start.tzinfo)
        elif t.tzinfo is None:
            t = t.replace(tzinfo=start.tzinfo)
        return t
    return t.date() if isinstance(t, datetime) else t


def _at(start, day):
    """start's time of day (and zone) on another date."""
    if isinstance(start, datetime):
        return start.replace(year=day.year, month=day.month, day=day.day)
    return day


def _period(freq, d0, n, days, monthdays, months, wkst):
    """Every candidate day in the n-th period (day, week, month, year) after d0's.

    RFC 5545 3.3.10: in a DAILY rule BYMONTH, BYMONTHDAY and BYDAY only limit
    the day; WEEKLY expands BYDAY within the week (BYMONTHDAY, which the RFC
    doesn't allow there, limits it as dateutil does: every day of the week
    when there's no BYDAY); MONTHLY expands BYMONTHDAY
    or BYDAY within the month (both: the days that are both); YEARLY expands
    BYMONTH, then BYMONTHDAY or BYDAY within those months, or BYDAY alone
    within the whole year. Without them a period's day is d0's own.
    """
    if freq == "DAILY":
        d = d0 + timedelta(days=n)
        ok = (not months or d.month in months) and (not days or d.weekday() in {wd for _, wd in days}) \
            and (not monthdays or d.day in _month_days(d.year, d.month, [], monthdays, None))
        return [d] if ok else []
    if freq == "WEEKLY":
        week = d0 - timedelta(days=(d0.weekday() - wkst) % 7) + timedelta(weeks=n)
        wanted = {wd for _, wd in days} or (set(range(7)) if monthdays else {d0.weekday()})
        out = [week + timedelta(days=(wd - wkst) % 7) for wd in wanted]
        return [d for d in out if (not months or d.month in months)
                and (not monthdays or d.day in _month_days(d.year, d.month, [], monthdays, None))]
    if freq == "MONTHLY":
        y, m = d0.year + (d0.month - 1 + n) // 12, (d0.month - 1 + n) % 12 + 1
        if months and m not in months:
            return []
        return [date(y, m, d) for d in _month_days(y, m, days, monthdays, d0.day)]
    y = d0.year + n
    if days and not months and not monthdays:
        return _year_days(y, days)
    out = []
    for m in months or (range(1, 13) if monthdays or days else [d0.month]):
        out.extend(date(y, m, d) for d in _month_days(y, m, days, monthdays, d0.day))
    return out


def _month_days(y, m, days, monthdays, default):
    """The days of one month a rule picks: BYMONTHDAY, BYDAY ("2TU" is the
    month's second Tuesday), both (the days in each), or else default (the
    series' own day of the month, skipped where the month is shorter, as RFC
    5545 says)."""
    last = (date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)).day
    by_date = {d if d > 0 else last + 1 + d for d in monthdays} & set(range(1, last + 1))
    by_day = set()
    first_wd = date(y, m, 1).weekday()
    for nth, wd in days:
        all_wd = list(range(1 + (wd - first_wd) % 7, last + 1, 7))
        if nth == 0:
            by_day.update(all_wd)
        elif -len(all_wd) <= nth <= len(all_wd):
            by_day.add(all_wd[nth - 1] if nth > 0 else all_wd[nth])
    if monthdays and days:
        return sorted(by_date & by_day)
    if monthdays or days:
        return sorted(by_date or by_day)
    return [default] if default is not None and default <= last else []


def _year_days(y, days):
    """BYDAY across a whole year: "MO" is every Monday, "20MO" the 20th."""
    jan1 = date(y, 1, 1)
    every = [jan1 + timedelta(days=k) for k in range((date(y + 1, 1, 1) - jan1).days)]
    by_wd = {wd: every[(wd - jan1.weekday()) % 7::7] for wd in range(7)}
    out = []
    for nth, wd in days:
        all_wd = by_wd[wd]
        if nth == 0:
            out.extend(all_wd)
        elif -len(all_wd) <= nth <= len(all_wd):
            out.append(all_wd[nth - 1] if nth > 0 else all_wd[nth])
    return out
