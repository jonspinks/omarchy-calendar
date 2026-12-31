"""Microsoft 365 through Graph: every calendar, kept current with delta queries.

/me/calendars/{id}/calendarView/delta with a start and end expands series into
occurrences for that window, and hands back a deltaLink. Calling the deltaLink
later returns only what changed: new or updated events, and "@removed" stubs
for deletions. The window is fixed when the delta starts, so a new delta is
begun whenever the window moves on (once a day).

Times are left in UTC, Graph's default: timed events are exact instants, and
all-day events come back as midnight-to-midnight, whose date part is the
all-day date with an exclusive end, the same convention as Google.
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request

from . import files
from .model import find_join, guest, guest_fields, join_kind, parse_instant, plain_notes, utc_iso

API = "https://graph.microsoft.com/v1.0"
RESPONSES = {"accepted": "accepted", "tentativelyAccepted": "tentative", "declined": "declined",
             "notResponded": "needsAction", "organizer": "organizer", "none": "none"}
# A guest's answer. "none" is a guest who hasn't answered yet.
GUEST_RESPONSES = {"accepted": "accepted", "tentativelyAccepted": "tentative", "declined": "declined",
                   "organizer": "accepted"}


class DeltaExpired(Exception):
    """Graph no longer honours this deltaLink (HTTP 410): start a new delta."""


@files.within_deadline
def _get(url, tok, prefer="odata.maxpagesize=100"):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + tok, "Prefer": prefer})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return files.reply_json(r, empty=False)
    except urllib.error.HTTPError as e:
        if e.code == 410:
            raise DeltaExpired()
        from .auth import HttpError, error_text
        raise HttpError("graph.microsoft.com", e.code, error_text(e))


def calendars(tok):
    out, url = [], API + "/me/calendars?$select=id,name,hexColor,canEdit,isDefaultCalendar&$top=100"
    while url:
        r = _get(url, tok)
        for c in r.get("value", []):
            out.append({"id": c["id"], "name": c.get("name", ""), "color": c.get("hexColor") or "",
                        "primary": bool(c.get("isDefaultCalendar")), "editable": bool(c.get("canEdit"))})
        url = r.get("@odata.nextLink")
    return out


def guests(e, organizer, response, me):
    """The guest list's fields. Graph keeps the organiser out of attendees and
    marks nobody as "you", so the account's own address finds you; your own
    answer is the event's responseStatus, which is always current."""
    me = (me or "").lower()
    org = ((e.get("organizer") or {}).get("emailAddress") or {})
    org_addr = (org.get("address") or "").lower()
    out = []
    for x in e.get("attendees") or []:
        ea = x.get("emailAddress") or {}
        addr = ea.get("address") or ""
        mine = bool(me) and addr.lower() == me
        answer = GUEST_RESPONSES.get((x.get("status") or {}).get("response"), "needsAction")
        if mine and not organizer:
            answer = response
        out.append(guest(addr, ea.get("name"), answer, optional=x.get("type") == "optional",
                         organizer=bool(org_addr) and addr.lower() == org_addr, me=mine,
                         room=x.get("type") == "resource"))
    if out and org_addr and not any(g["organizer"] for g in out):
        out.append(guest(org.get("address"), org.get("name"), "accepted", organizer=True,
                         me=organizer or bool(me) and org_addr == me))
    return guest_fields(out, hidden=bool(e.get("hideAttendees")) and not organizer)


def normalise(account, cal, e, me=""):
    all_day = bool(e.get("isAllDay"))
    s, en = e["start"]["dateTime"], e["end"]["dateTime"]
    if all_day:
        start, end = s[:10], en[:10]
    else:
        start = utc_iso(parse_instant(s, assume_utc=True))
        end = utc_iso(parse_instant(en, assume_utc=True))
    organizer = bool(e.get("isOrganizer"))
    response = RESPONSES.get((e.get("responseStatus") or {}).get("response", "none"), "none")
    if organizer:
        response = "organizer"
    join = None
    url = (e.get("onlineMeeting") or {}).get("joinUrl")
    if url and url.startswith("https://"):
        join = {"url": url, "kind": join_kind(url)}
    body = e.get("body") if isinstance(e.get("body"), dict) else None
    notes = None
    if body is not None and "content" in body:
        # "text" is already plain. Anything else (HTML, or omitted) is an
        # invitation page: the Zoom id and passcode live in there.
        notes = plain_notes(body.get("content") or "", html=(body.get("contentType") or "").lower() != "text")
    if not join:
        join = find_join((e.get("location") or {}).get("displayName"),
                         None if notes is None else (body or {}).get("content"))
    status = "cancelled" if e.get("isCancelled") else ("tentative" if e.get("showAs") == "tentative" else "confirmed")
    event = {
        "uid": "%s/%s/%s" % (account, cal["id"], e["id"]),
        "account": account, "calendar": cal["id"],
        "title": e.get("subject") or "(no title)",
        "allDay": all_day, "start": start, "end": end,
        "location": (e.get("location") or {}).get("displayName", ""),
        "join": join,
        "response": response,
        "organizer": organizer,
        "status": status,
        "busy": e.get("showAs") not in ("free", "workingElsewhere"),
        "recurring": e.get("type") in ("occurrence", "exception"),
        "seriesId": e.get("seriesMasterId"),
        # An attendee's copy can be changed in Outlook, but the change stays
        # in that one mailbox: only the organiser's edits reach anyone.
        "editable": cal["editable"] and organizer,
        "webLink": e.get("webLink", ""),
        "etag": e.get("@odata.etag") or e.get("changeKey", ""),
        # Outlook's reminder: on or off, and how long before the start.
        "remind": [int(e.get("reminderMinutesBeforeStart") or 0)] if e.get("isReminderOn") else [],
        **guests(e, organizer, response, me),
    }
    # No "notes" key when this delta item left the body out, so a later merge
    # can keep the notes already saved instead of wiping them.
    if notes is not None:
        event["notes"] = notes
    return event


# A delta can report a changed event with only the fields that changed (seen
# after a guest was added to one occurrence of a series: its later occurrences
# came back without subject or isOrganizer). Normalised as they stand, those
# read as untitled events someone else organised, which hides Edit and Delete.
# An untitled event still carries "subject": "", so a missing key means a
# partial item, not an empty title.
IDENTITY_FIELDS = ("subject", "isOrganizer")


def partial(e):
    return any(k not in e for k in IDENTITY_FIELDS)


RETRY_WAITS = (1, 3)   # seconds before each new try at reading one event


def full_event(tok, event_id, waits=RETRY_WAITS):
    """The whole event, in UTC like the delta, or None if it no longer exists.

    A busy server (429, 5xx) or a dropped connection is tried again after each
    of `waits`. What still fails is raised, so the caller can tell an event it
    couldn't read from one that is gone.
    """
    from .auth import HttpError
    url = API + "/me/events/" + urllib.parse.quote(event_id, safe="")
    for wait in (*waits, None):
        try:
            return _get(url, tok, prefer='outlook.timezone="UTC"')
        except DeltaExpired:
            return None
        except files.ReplyTooLarge:
            raise   # out of time: trying again would outlast the deadline
        except HttpError as e:
            if e.code == 404:
                return None
            if wait is None or not (e.code == 429 or e.code >= 500):
                raise
        except OSError:
            if wait is None:
                raise
        time.sleep(wait)


def fetch(account, tok, cal, window, delta_link=None, me="", unread=None):
    """Returns (events, removed_ids, next_delta_link).

    With no delta_link this is a full fetch of the window, and starts a delta.
    me is the account's own address, to find you in each guest list.
    unread, a list, is given the uid of each event the server wouldn't hand
    over: neither changed nor removed, so the caller keeps the copy it has.
    """
    from .auth import HttpError
    waits = RETRY_WAITS
    if delta_link:
        url = delta_link
    else:
        url = API + "/me/calendars/%s/calendarView/delta?%s" % (
            urllib.parse.quote(cal["id"], safe=""),
            urllib.parse.urlencode({"startDateTime": window[0], "endDateTime": window[1]}))
    events, removed = [], []
    while True:
        r = _get(url, tok)
        for e in r.get("value", []):
            uid = "%s/%s/%s" % (account, cal["id"], e["id"])
            if "@removed" in e or e.get("isCancelled"):
                removed.append(uid)
            elif "start" in e:
                if partial(e):
                    try:
                        e = full_event(tok, e["id"], waits)
                    except HttpError:
                        waits = ()   # don't wait again for every other event
                        if unread is not None:
                            unread.append(uid)
                        continue
                    if not e:
                        removed.append(uid)
                        continue
                if e.get("type") == "seriesMaster":
                    # The delta sends a series' master next to its occurrences.
                    # It carries the first one's time, so kept it is a double
                    # that edits or deletes the whole series. Removed, not just
                    # skipped: a one-off made to repeat keeps its id.
                    removed.append(uid)
                    continue
                events.append(normalise(account, cal, e, me))
        if r.get("@odata.nextLink"):
            url = r["@odata.nextLink"]
            continue
        return events, removed, r.get("@odata.deltaLink")
