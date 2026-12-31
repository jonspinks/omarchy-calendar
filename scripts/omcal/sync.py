"""Keep a private local copy of every account's events, and one file for the widget.

    python3 -m omcal.sync [--full] [--quiet]

Each account keeps its own state file, and each calendar in it its own cursor:
a Graph deltaLink, the time of the last Google fetch, or a CalDAV calendar's
ctag. A pass fetches only what changed, and a full refresh runs when the
window moves on to a new day, when a cursor has expired, or every six hours
for Google. CalDAV has no delta: a calendar whose ctag has moved is simply
fetched whole, and one whose ctag hasn't isn't fetched at all. An account that
fails (signed out, keyring locked, offline) keeps its last good events and
reports why, and never stops the other accounts syncing. In the same way a
calendar the provider won't serve (an HTTP error for it alone) keeps its last
events and is named in the account's error, and the account's other
calendars still sync; it is fetched whole again on the next pass.

Files, all 0600 in a 0700 directory under $XDG_CACHE_HOME/blacksheep.calendar:
    state-<account>.json   calendars, cursors and events for one account
    events.json            what the widget reads: accounts, calendars, events
"""

import contextlib
import fcntl
import json
import os
import sys
import time
import urllib.error
from datetime import datetime, timedelta, timezone

from . import auth, caldav, files, google, graph
from .model import sort_key

APP = "blacksheep.calendar"
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), APP)
RUNTIME = os.environ.get("XDG_RUNTIME_DIR") or CACHE
DAYS_BACK, DAYS_AHEAD = 35, 120
GOOGLE_FULL_EVERY = 6 * 3600
ACCOUNT_DEADLINE = 300  # seconds for one account's whole sync


# The private write, read and lock helpers live in files.py (see there).
write_private = files.write_private
read_json = files.read_json
LOCK = os.path.join(RUNTIME, APP + ".lock")


def window_now():
    day = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    return day.strftime("%Y-%m-%d"), ((day - timedelta(days=DAYS_BACK)).strftime(fmt),
                                      (day + timedelta(days=DAYS_AHEAD)).strftime(fmt))


def sync_account(a, full, log):
    path = os.path.join(CACHE, "state-%s.json" % a["name"])
    st = read_json(path, {"calendars": {}, "events": {}})
    day, window = window_now()
    moved = st.get("windowDay") != day
    now = time.time()
    status, error = "ok", ""
    try:
        # One account can hold the sync (and its lock) only so long: past
        # it, the account is offline this time and the others still sync.
        with files.deadline(ACCOUNT_DEADLINE):
            if a["provider"] == "google":
                tok, prov = auth.google_access(a), google
            elif a["provider"] == "caldav":
                tok, prov = caldav.login(a), caldav
            else:
                tok, prov = auth.ms_access(a), graph
            # Hidden calendars are not fetched at all; their cached events go too,
            # so a shown-again calendar starts with a full fetch.
            hidden = auth.hidden_calendars().get(a["name"], set())
            listed = prov.calendars(tok)
            if prov is caldav and (full or moved or "scheduling" not in st):
                # Asked once a day: whether the server sends the mail
                # (invitations, replies) the editor offers.
                st["scheduling"] = caldav.schedules(tok, st.get("scheduling", True))
            # Who the account is decides which events are yours (CalDAV and
            # Graph read "organizer" and "your answer" against its address,
            # and whether its server schedules), so a change refetches
            # everything at once, not at the next day's refresh.
            me = identity(a, st)
            if st.get("identity") != me:
                full = True
            st["known"] = [dict(c, shown=c["id"] not in hidden) for c in listed]
            cals = [c for c in listed if c["id"] not in hidden]
            keep = {c["id"] for c in cals}
            # A calendar that was removed or hidden takes its events with it.
            for cid in list(st["calendars"]):
                if cid not in keep:
                    del st["calendars"][cid]
            st["events"] = {u: e for u, e in st["events"].items() if e["calendar"] in keep}
            failed = []
            for cal in cals:
                prev = st["calendars"].get(cal["id"], {})
                cursor = prev.get("cursor")
                if prov is caldav and cursor != caldav.cursor(cal):
                    # The calendar changed since it was fetched: a moved ctag is as
                    # good as no cursor, and the whole calendar is read again.
                    cursor = None
                stale = a["provider"] == "google" and now - prev.get("fullAt", 0) > GOOGLE_FULL_EVERY
                whole = full or moved or not cursor or stale
                unread = []
                try:
                    try:
                        events, removed, cursor = _fetch(a, prov, tok, cal, window, None if whole else cursor, st, unread)
                    except (graph.DeltaExpired, auth.HttpError) as e:
                        if whole or (isinstance(e, auth.HttpError) and e.code != 410):
                            raise
                        whole, unread = True, []
                        events, removed, cursor = _fetch(a, prov, tok, cal, window, None, st, unread)
                except auth.HttpError as e:
                    # This calendar alone: it keeps the events it had, and
                    # without a cursor it is fetched whole next time.
                    name = cal.get("name") or cal["id"]
                    reason = _reason(prov, e)
                    failed.append("%s: %s" % (name, reason))
                    st["calendars"][cal["id"]] = dict(cal, cursor=None, fullAt=prev.get("fullAt", 0), error=reason)
                    log("  %s / %s: couldn't sync (%s)" % (a["name"], name, e))
                    continue
                if whole:
                    st["events"] = {u: e for u, e in st["events"].items() if e["calendar"] != cal["id"] or u in unread}
                for u in removed:
                    st["events"].pop(u, None)
                for e in events:
                    st["events"][e["uid"]] = with_notes(e, st["events"].get(e["uid"]))
                st["calendars"][cal["id"]] = dict(cal, cursor=cursor,
                                                  fullAt=now if whole else prev.get("fullAt", now))
                if unread:
                    # The rest is up to date; these keep the copy they had. No
                    # cursor, so the next sync reads the whole calendar again.
                    reason = "%d event%s couldn't be read" % (len(unread), "" if len(unread) == 1 else "s")
                    failed.append("%s: %s" % (cal.get("name") or cal["id"], reason))
                    st["calendars"][cal["id"]].update(cursor=None, error=reason)
                log("  %s / %s: %s, %d changed, %d removed" % (a["name"], cal["name"] or cal["id"],
                    "full" if whole else "delta", len(events), len(removed)))
            st["windowDay"], st["window"] = day, window
            st["identity"] = me
            st["lastSync"] = now
            if failed:
                status, error = "error", "; ".join(failed)
    except auth.AuthError as e:
        status, error = "signin", str(e)
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
        status, error = "offline", str(getattr(e, "reason", e))
    except (auth.HttpError, auth.KeyringError) as e:
        status, error = "error", str(e)
    st["status"], st["error"] = status, error
    write_private(path, st)
    return st


def identity(a, st):
    """What the account's events were read as: its own address (and for
    CalDAV any validated extra "addresses"), and whether its server
    schedules (see caldav.schedules)."""
    out = {"email": (a.get("email") or "").strip().lower(), "scheduling": st.get("scheduling", True)}
    if a.get("provider") == "caldav":
        extra = caldav.extra_addresses(a)
        if extra:
            out["addresses"] = extra
    return out


def _reason(prov, e):
    """A calendar's HTTP error in a few words (CalDAV), or as the provider said it."""
    return caldav.short_reason(e) if prov is caldav else str(e)


def with_notes(fresh, stored):
    """A delta item that left the body out keeps the notes already saved."""
    if "notes" in fresh:
        return fresh
    fresh = dict(fresh)
    fresh["notes"] = (stored or {}).get("notes") or ""
    return fresh


def _fetch(a, prov, tok, cal, window, cursor, st, unread):
    if prov is google:
        events, removed, at = google.fetch(a["name"], tok, cal, window, cursor)
        return events, removed, google.since(at)
    if prov is caldav:
        return caldav.fetch(a["name"], tok, cal, window, cursor, a.get("email", ""),
                            st.get("scheduling", True) is not False, caldav.extra_addresses(a))
    return graph.fetch(a["name"], tok, cal, window, cursor, a.get("email", ""), unread)


def publish(accounts, states):
    out = {"schema": 1, "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "window": window_now()[1], "accounts": [], "calendars": [], "events": []}
    for a in accounts:
        st = states[a["name"]]
        # scheduling: whether the provider sends invitations and replies;
        # always for Google and Microsoft, and for CalDAV what the server says.
        out["accounts"].append({"name": a["name"], "provider": a["provider"], "email": a.get("email", ""),
                                "status": st.get("status", "ok"), "error": st.get("error", ""),
                                "lastSync": st.get("lastSync"), "signin": auth.signin_command(a),
                                "scheduling": st.get("scheduling", True) is not False})
        # Every calendar the account has, shown or not, so the widget can offer
        # the same choice as calendar-ctl hide/show.
        # error says why a calendar couldn't be read on the last pass ("" when it was).
        for c in st.get("known", []):
            out["calendars"].append({"account": a["name"], "id": c["id"], "name": c.get("name", ""),
                                     "color": c.get("color", ""), "primary": c.get("primary", False),
                                     "editable": c.get("editable", False), "shown": c.get("shown", True),
                                     "error": (st.get("calendars", {}).get(c["id"]) or {}).get("error", "")})
        out["events"].extend(e for e in st.get("events", {}).values() if e["status"] != "cancelled")
    out["events"] = dedupe(out["events"], out["calendars"])
    out["events"].sort(key=sort_key)
    write_private(os.path.join(CACHE, "events.json"), out)
    return out


def dedupe(events, calendars):
    """One copy of an event that appears in several calendars.

    Subscribed calendars mirror others (a read-only copy of a calendar that is
    also shared in full), and every account brings its own holiday calendar, so
    the same event can arrive many times. The copy kept is the one that can be
    edited, then the one on a primary calendar; the rest are listed in alsoIn.
    The state files keep every copy: this only shapes what is displayed.

    Two look-alikes in one calendar are two events (two "Focus" blocks at the
    same time), never copies of one: each is kept, and takes at most one copy
    from each other calendar.
    """
    cals = {(c["account"], c["id"]): c for c in calendars}

    def rank(e):
        c = cals.get((e["account"], e["calendar"]), {})
        return (not e["editable"], not c.get("primary", False), e["account"], c.get("name", ""))

    groups = {}
    for e in events:
        groups.setdefault((e["title"].strip().lower(), e["start"], e["end"], e["allDay"]), []).append(e)
    out = []
    for group in groups.values():
        group.sort(key=rank)
        # Each copy joins the first kept event with nothing yet from its calendar.
        kept = []
        for e in group:
            where = (e["account"], e["calendar"])
            home = next((k for k in kept if where not in k[1]), None)
            if home is None:
                kept.append((e, {where}, []))
            else:
                home[1].add(where)
                home[2].append(e)
        for first, _, copies in kept:
            keep = dict(first)
            keep["alsoIn"] = ["%s: %s" % (e["account"], cals.get((e["account"], e["calendar"]), {}).get("name", ""))
                              for e in copies]
            out.append(keep)
    return out


@contextlib.contextmanager
def locked():
    """Wait for any running sync, and hold the lock meanwhile."""
    with files.open_lock(LOCK) as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def republish():
    """events.json again from the state files as they are, without fetching."""
    accounts = auth.load_accounts()
    states = {a["name"]: read_json(os.path.join(CACHE, "state-%s.json" % a["name"]), {}) for a in accounts}
    return publish(accounts, states)


def main(argv):
    full = "--full" in argv
    quiet = "--quiet" in argv
    log = (lambda *_: None) if quiet else print
    lock = files.open_lock(LOCK)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log("another sync is running")
        return 0
    accounts = auth.load_accounts()
    states = {a["name"]: sync_account(a, full, log) for a in accounts}
    out = publish(accounts, states)
    for acc in out["accounts"]:
        log("%-12s %-8s %s" % (acc["name"], acc["status"], acc["error"]))
    log("%d events from %d calendars" % (len(out["events"]), len(out["calendars"])))
    return 0 if all(a["status"] == "ok" for a in out["accounts"]) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
