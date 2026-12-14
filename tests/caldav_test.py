"""CalDAV: listing calendars, reading iCalendar, series, and the ctag cursor.

    python3 -B -m unittest discover -s tests -p '*_test.py'

Every reply here is made up; nothing talks to a server.
"""
import io
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from omcal import auth, caldav, edit, ical, sync, winzones  # noqa: E402

HOME = "https://caldav.example.com/dav/calendars/user/me@example.com/"
CAL = {"id": "work", "href": HOME + "work/", "editable": False, "ctag": "c1"}
WINDOW = ("2026-09-01T00:00:00Z", "2026-11-01T00:00:00Z")
ME = "me@example.com"

# Odd prefixes on purpose: nothing may assume "d:".
PROPFIND = """<?xml version="1.0" encoding="UTF-8"?>
<multistatus xmlns="DAV:" xmlns:C="urn:ietf:params:xml:ns:caldav"
             xmlns:x1="http://calendarserver.org/ns/" xmlns:ap="http://apple.com/ns/ical/">
 <response><href>/dav/calendars/user/me@example.com/</href>
  <propstat><prop><resourcetype><collection/></resourcetype><displayname>me</displayname></prop>
   <status>HTTP/1.1 200 OK</status></propstat></response>
 <response><href>/dav/calendars/user/me@example.com/Inbox/</href>
  <propstat><prop><resourcetype><collection/><C:schedule-inbox/></resourcetype>
   <C:schedule-default-calendar-URL><href>/dav/calendars/user/me@example.com/work/</href></C:schedule-default-calendar-URL>
  </prop><status>HTTP/1.1 200 OK</status></propstat></response>
 <response><href>/dav/calendars/user/me@example.com/Outbox/</href>
  <propstat><prop><resourcetype><collection/><C:schedule-outbox/></resourcetype></prop>
   <status>HTTP/1.1 200 OK</status></propstat></response>
 <response><href>/dav/calendars/user/me@example.com/Default/</href>
  <propstat><prop><resourcetype><collection/><C:calendar/></resourcetype>
   <displayname>Personal</displayname><ap:calendar-color>#3A429CFF</ap:calendar-color>
   <x1:getctag>ctag-1</x1:getctag>
   <C:supported-calendar-component-set><C:comp name="VEVENT"/><C:comp name="VTODO"/></C:supported-calendar-component-set>
   <current-user-privilege-set><privilege><read/></privilege><privilege><write/></privilege></current-user-privilege-set>
  </prop><status>HTTP/1.1 200 OK</status></propstat>
  <propstat><prop><sync-token/></prop><status>HTTP/1.1 404 Not Found</status></propstat></response>
 <response><href>/dav/calendars/user/me@example.com/work/</href>
  <propstat><prop><resourcetype><collection/><C:calendar/></resourcetype>
   <displayname>Work</displayname><ap:calendar-color>#00aa00</ap:calendar-color>
   <sync-token>https://example.com/sync/7</sync-token>
   <current-user-privilege-set><privilege><read/></privilege></current-user-privilege-set>
  </prop><status>HTTP/1.1 200 OK</status></propstat></response>
 <response><href>/dav/calendars/user/me@example.com/tasks/</href>
  <propstat><prop><resourcetype><collection/><C:calendar/></resourcetype><displayname>Tasks</displayname>
   <C:supported-calendar-component-set><C:comp name="VTODO"/></C:supported-calendar-component-set>
  </prop><status>HTTP/1.1 200 OK</status></propstat></response>
</multistatus>"""


def ics(*vevents, extra=""):
    return "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//test//EN", extra.strip()]
                       + [v.strip().replace("\n", "\r\n") for v in vevents] + ["END:VCALENDAR", ""])


MEETING = """BEGIN:VEVENT
UID:meet-1@example.com
DTSTAMP:20260901T000000Z
DTSTART;TZID=America/Chicago:20261002T090000
DTEND;TZID=America/Chicago:20261002T100000
SUMMARY:Plan\\, review\\; and ship
LOCATION:Room 4
DESCRIPTION:Agenda:\\nOne\\nJoin: https://acme.zoom.us/j/123456789?p
 wd=abc
ORGANIZER;CN=Olive:mailto:olive@example.com
ATTENDEE;CN="Smith; Amy";PARTSTAT=ACCEPTED;ROLE=OPT-PARTICIPANT:mailto:amy@example.com
ATTENDEE;PARTSTAT=TENTATIVE;RSVP=TRUE:MAILTO:Me@Example.com
ATTENDEE;CUTYPE=ROOM;PARTSTAT=ACCEPTED;CN=Room 4:mailto:room4@example.com
TRANSP:OPAQUE
STATUS:CONFIRMED
BEGIN:VALARM
ACTION:DISPLAY
TRIGGER:-PT15M
DESCRIPTION:x
END:VALARM
BEGIN:VALARM
ACTION:EMAIL
TRIGGER:-PT1H
END:VALARM
BEGIN:VALARM
ACTION:AUDIO
TRIGGER;VALUE=DATE-TIME:20261002T130000Z
END:VALARM
END:VEVENT"""

CHICAGO = """BEGIN:VTIMEZONE
TZID:America/Chicago
BEGIN:DAYLIGHT
TZOFFSETFROM:-0600
TZOFFSETTO:-0500
DTSTART:19700308T020000
SUMMARY:should never be read
END:DAYLIGHT
END:VTIMEZONE"""


def utc(t):
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def events(data, window=WINDOW, cal=CAL):
    return caldav.resource_events("F", cal, ics(*data) if isinstance(data, list) else data, '"e1"', window, ME)


class Listing(unittest.TestCase):
    def test_calendars_from_a_multistatus(self):
        with mock.patch.object(caldav, "_request", return_value=PROPFIND.encode()):
            cals = caldav.calendars(caldav.Session(HOME, ME, "pw"))
        self.assertEqual([c["id"] for c in cals], ["Default", "work"])   # no Inbox, Outbox or task list
        personal, work = cals
        self.assertEqual((personal["name"], personal["color"], personal["ctag"]), ("Personal", "#3A429C", "ctag-1"))
        self.assertEqual(personal["syncToken"], "")   # a 404 propstat is not a blank value
        self.assertEqual(personal["href"], HOME + "Default/")
        # Editable where the server grants write; Work grants only read.
        self.assertEqual([c["editable"] for c in cals], [True, False])
        # The default calendar, named on the Inbox, is the primary one.
        self.assertEqual([c["primary"] for c in cals], [False, True])
        self.assertEqual(caldav.cursor(work), "3:https://example.com/sync/7")

    def test_401_is_a_sign_in_problem(self):
        import io
        import urllib.error
        err = urllib.error.HTTPError(HOME, 401, "Unauthorized", {}, io.BytesIO(b""))
        with mock.patch.object(caldav._OPENER, "open", side_effect=err):
            with self.assertRaises(auth.AuthError):
                caldav.calendars(caldav.Session(HOME, ME, "wrong"))

    def test_over_real_http(self):
        # A stub server on this machine: the method, Depth and Basic
        # credentials really go over the wire, and a 207 is a success.
        import base64
        import http.server
        import threading
        seen = {}

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_PROPFIND(self):
                seen.update(method=self.command, depth=self.headers["Depth"], auth=self.headers["Authorization"],
                            body=self.rfile.read(int(self.headers["Content-Length"])))
                self.send_response(207)
                self.send_header("Content-Type", "application/xml")
                self.end_headers()
                self.wfile.write(PROPFIND.encode())

            def log_message(self, *a):
                pass

        srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=srv.handle_request, daemon=True).start()
        try:
            cals = caldav.calendars(caldav.Session("http://127.0.0.1:%d/home/" % srv.server_port, ME, "s3cret"))
        finally:
            srv.server_close()
        self.assertEqual(len(cals), 2)
        self.assertEqual((seen["method"], seen["depth"]), ("PROPFIND", "1"))
        self.assertEqual(seen["auth"], "Basic " + base64.b64encode(b"me@example.com:s3cret").decode())
        self.assertIn(b"getctag", seen["body"])
        self.assertEqual(cals[0]["href"], "http://127.0.0.1:%d/dav/calendars/user/me@example.com/Default/" % srv.server_port)

    def test_only_https(self):
        with self.assertRaises(auth.AuthError):
            caldav.check_url("http://caldav.example.com/")
        caldav.check_url("http://localhost:5232/me/")

    def test_fastmail_home(self):
        self.assertEqual(caldav.fastmail_home("kyle@example.com"),
                         "https://caldav.fastmail.com/dav/calendars/user/kyle@example.com/")


class Parsing(unittest.TestCase):
    def test_folded_lines_params_and_escapes(self):
        cal = ical.parse(ics(MEETING)).find("VEVENT")[0]
        self.assertEqual(cal.value("SUMMARY"), "Plan, review; and ship")
        self.assertEqual(cal.value("DESCRIPTION"), "Agenda:\nOne\nJoin: https://acme.zoom.us/j/123456789?pwd=abc")
        amy = cal.all("ATTENDEE")[0]
        self.assertEqual((amy[1]["CN"], amy[1]["PARTSTAT"], amy[0]), ("Smith; Amy", "ACCEPTED", "mailto:amy@example.com"))

    def test_a_meeting_in_the_model(self):
        [e] = events(ics(MEETING, extra=CHICAGO))
        self.assertEqual(e["uid"], "F/work/meet-1@example.com")
        self.assertEqual((e["start"], e["end"], e["allDay"]), ("2026-10-02T14:00:00Z", "2026-10-02T15:00:00Z", False))
        self.assertEqual(e["title"], "Plan, review; and ship")
        self.assertEqual(e["notes"], "Agenda:\nOne\nJoin: https://acme.zoom.us/j/123456789?pwd=abc")
        self.assertEqual(e["join"], {"url": "https://acme.zoom.us/j/123456789?pwd=abc", "kind": "zoom"})
        self.assertEqual((e["response"], e["organizer"]), ("tentative", False))
        self.assertEqual(e["remind"], [15, 60])   # not the email alarm; the fixed-time one is an hour before
        self.assertEqual((e["busy"], e["status"], e["recurring"], e["seriesId"]), (True, "confirmed", False, None))
        self.assertEqual((e["editable"], e["webLink"], e["etag"]), (False, "", '"e1"'))
        g = {x["email"].lower(): x for x in e["guests"]}
        self.assertEqual(e["guests"][0]["email"], "olive@example.com")   # the organiser, added and first
        self.assertTrue(g["olive@example.com"]["organizer"])
        self.assertTrue(g["amy@example.com"]["optional"])
        self.assertEqual(g["amy@example.com"]["name"], "Smith; Amy")
        self.assertTrue(g["me@example.com"]["me"])
        self.assertEqual(g["me@example.com"]["response"], "tentative")
        self.assertTrue(g["room4@example.com"]["room"])
        self.assertEqual(e["guestTotal"], 4)

    def test_all_day_duration_and_defaults(self):
        got = events([
            "BEGIN:VEVENT\nUID:a\nDTSTART;VALUE=DATE:20261005\nDTEND;VALUE=DATE:20261007\nSUMMARY:Trip\nTRANSP:TRANSPARENT\nEND:VEVENT",
            "BEGIN:VEVENT\nUID:b\nDTSTART;VALUE=DATE:20261010\nEND:VEVENT",
            "BEGIN:VEVENT\nUID:c\nDTSTART:20261003T120000Z\nDURATION:PT1H30M\nSTATUS:TENTATIVE\nEND:VEVENT",
            "BEGIN:VEVENT\nUID:d\nDTSTART:20261004T120000Z\nEND:VEVENT",
        ])
        by = {e["uid"].rsplit("/", 1)[1]: e for e in got}
        self.assertEqual((by["a"]["start"], by["a"]["end"], by["a"]["allDay"], by["a"]["busy"]),
                         ("2026-10-05", "2026-10-07", True, False))
        self.assertEqual((by["b"]["end"], by["b"]["title"]), ("2026-10-11", "(no title)"))
        self.assertEqual((by["c"]["end"], by["c"]["status"]), ("2026-10-03T13:30:00Z", "tentative"))
        self.assertEqual(by["d"]["end"], by["d"]["start"])
        # Your own event: no organiser, no guests.
        self.assertEqual((by["a"]["response"], by["a"]["organizer"], by["a"]["guests"]), ("organizer", True, []))

    def test_alarms_on_the_day_at_a_fixed_time_and_from_the_end(self):
        # Apple's all-day defaults: on the day at 9 AM, the day before at 9 AM,
        # and one at a fixed time (15:00Z the day before: 9:00 in Denver, MDT).
        apple = ("BEGIN:VEVENT\nUID:ad\nDTSTART;VALUE=DATE:20261018\nDTEND;VALUE=DATE:20261019\n"
                 "BEGIN:VALARM\nACTION:DISPLAY\nTRIGGER:PT9H\nEND:VALARM\n"
                 "BEGIN:VALARM\nACTION:DISPLAY\nTRIGGER:-PT15H\nEND:VALARM\n"
                 "BEGIN:VALARM\nACTION:DISPLAY\nTRIGGER;VALUE=DATE-TIME:20261017T150000Z\nEND:VALARM\n"
                 "BEGIN:VALARM\nACTION:DISPLAY\nTRIGGER:P1DT1H\nEND:VALARM\nEND:VEVENT")   # past its day: dropped
        with mock.patch.object(ical, "_local_zone", return_value=ZoneInfo("America/Denver")):
            [e] = events([apple])
        self.assertEqual(e["remind"], [-540, 900])   # the fixed one is 900 too: 15 h before midnight
        timed = ("BEGIN:VEVENT\nUID:tm\nDTSTART:20261003T120000Z\nDTEND:20261003T130000Z\n"
                 "BEGIN:VALARM\nACTION:AUDIO\nTRIGGER;RELATED=END:-PT75M\nEND:VALARM\n"
                 "BEGIN:VALARM\nACTION:DISPLAY\nTRIGGER;RELATED=END:-PT5M\nEND:VALARM\n"   # after the start
                 "BEGIN:VALARM\nACTION:DISPLAY\nTRIGGER;VALUE=DATE-TIME:20261003T114500Z\nEND:VALARM\nEND:VEVENT")
        [e] = events([timed])
        self.assertEqual(e["remind"], [15])
        # A fixed time on a series fires once, not for every occurrence: skipped there.
        series = timed.replace("UID:tm", "UID:ts\nRRULE:FREQ=DAILY;COUNT=2").replace(
            "BEGIN:VALARM\nACTION:AUDIO\nTRIGGER;RELATED=END:-PT75M\nEND:VALARM\n", "")
        self.assertEqual([e["remind"] for e in events([series])], [[], []])
        # Apple's location ("arrive/leave") alarms carry X-APPLE-PROXIMITY and
        # a 1976 sentinel trigger; neither is a timed reminder.
        geofence = ("BEGIN:VEVENT\nUID:geo\nDTSTART:20261003T120000Z\nDTEND:20261003T130000Z\n"
                    "BEGIN:VALARM\nACTION:DISPLAY\nTRIGGER;VALUE=DATE-TIME:19760401T005545Z\n"
                    "X-APPLE-PROXIMITY:ARRIVE\nEND:VALARM\n"
                    "BEGIN:VALARM\nACTION:DISPLAY\nTRIGGER:-PT5M\nX-APPLE-PROXIMITY:DEPART\nEND:VALARM\n"
                    "BEGIN:VALARM\nACTION:DISPLAY\nTRIGGER;VALUE=DATE-TIME:19760401T005545Z\nEND:VALARM\n"
                    "BEGIN:VALARM\nACTION:DISPLAY\nTRIGGER:-PT10M\nEND:VALARM\nEND:VEVENT")
        [e] = events([geofence])
        self.assertEqual(e["remind"], [10])

    def test_organised_by_me(self):
        [e] = events(["BEGIN:VEVENT\nUID:o\nDTSTART:20261003T120000Z\nORGANIZER:mailto:me@example.com\n"
                      "ATTENDEE;PARTSTAT=ACCEPTED:mailto:me@example.com\nATTENDEE:mailto:bob@example.com\nEND:VEVENT"])
        self.assertEqual((e["response"], e["organizer"]), ("organizer", True))
        self.assertEqual(e["guests"][0]["email"], "me@example.com")
        self.assertEqual(e["guests"][1]["response"], "needsAction")

    def test_invited_but_not_by_this_address(self):
        [e] = events(["BEGIN:VEVENT\nUID:n\nDTSTART:20261003T120000Z\nORGANIZER:mailto:olive@example.com\n"
                      "ATTENDEE:mailto:alias@example.com\nEND:VEVENT"])
        self.assertEqual((e["response"], e["organizer"]), ("none", False))

    def test_everything_is_editable_where_the_server_sends_no_mail(self):
        # Radicale: an imported meeting organised by another address, and
        # someone else's invitation, are both just your copy to change. The
        # organiser stays the organiser, and your answer stays yours.
        def read(cal, me=""):
            return caldav.resource_events("R", cal, ics(MEETING, extra=CHICAGO), '"e1"', WINDOW, me, "", False)
        [e] = read(dict(CAL, editable=True))
        self.assertEqual((e["organizer"], e["editable"], e["response"]), (False, True, "none"))
        self.assertEqual(e["guestTotal"], 4)   # the guest list is still shown as it is
        [e] = read(dict(CAL, editable=True), ME)
        self.assertEqual((e["organizer"], e["editable"], e["response"]), (False, True, "tentative"))
        [e] = read(dict(CAL, editable=False))   # a read-only mirror stays read-only
        self.assertEqual((e["organizer"], e["editable"]), (False, False))

    def test_unknown_zone_falls_back_to_local(self):
        with mock.patch.object(ical, "warn") as warn:
            t = ical.parse_time("20261002T090000", "Customized Time Zone (test)")
            ical.parse_time("20261003T090000", "Customized Time Zone (test)")
        self.assertEqual(t.utcoffset(), datetime(2026, 10, 2, 9).astimezone().utcoffset())
        warn.assert_called_once()   # said once, not for every event
        self.assertEqual(ical.parse_time("20261002T090000", "/mozilla.org/20050126_1/America/Chicago").tzinfo,
                         ZoneInfo("America/Chicago"))

    def test_windows_zone_names(self):
        # Outlook's ids and display names: the instant, whatever zone this machine is in.
        for tzid, instant in (("GMT Standard Time", "2026-12-11T10:00:00Z"),
                              ("Pacific Standard Time", "2026-12-11T18:00:00Z"),
                              ("W. Europe Standard Time", "2026-12-11T09:00:00Z"),
                              ("(UTC+01:00) Amsterdam, Berlin, Bern, Rome, Stockholm, Vienna", "2026-12-11T09:00:00Z"),
                              ("(GMT-08:00) Pacific Time (US & Canada)", "2026-12-11T18:00:00Z")):
            self.assertEqual(utc(ical.parse_time("20261211T100000", tzid)), instant, tzid)
        # London's summer time too, not a fixed offset.
        self.assertEqual(utc(ical.parse_time("20260710T100000", "GMT Standard Time")), "2026-07-10T09:00:00Z")
        self.assertEqual(ical.zone_name("Customized Time Zone"), "")
        # Every Windows zone has a display name too, Central Asia's old and new.
        self.assertEqual(set(winzones.DISPLAY.values()) >= set(winzones.WINDOWS.values()), True)
        self.assertEqual([ical.zone_name(x) for x in ("(UTC+06:00) Astana", "(UTC+06:00) Bishkek")],
                         ["Asia/Bishkek", "Asia/Bishkek"])

    def test_outside_the_window_is_dropped(self):
        self.assertEqual(events(["BEGIN:VEVENT\nUID:x\nDTSTART:20270101T120000Z\nEND:VEVENT"]), [])


class Series(unittest.TestCase):
    def test_server_expanded_occurrences(self):
        # What calendar-data with <expand> looks like: one VEVENT per
        # occurrence, each with its RECURRENCE-ID, in UTC, and no RRULE.
        occ = ("BEGIN:VEVENT\nUID:standup\nRECURRENCE-ID:{d}T140000Z\nDTSTART:{d}T140000Z\n"
               "DTEND:{d}T141500Z\nSUMMARY:{t}\nEND:VEVENT")
        data = [occ.format(d="20261005", t="Standup"), occ.format(d="20261006", t="Standup (moved room)")]
        first = events(data)
        self.assertEqual([e["uid"] for e in first],
                         ["F/work/standup@20261005T140000Z", "F/work/standup@20261006T140000Z"])
        self.assertTrue(all(e["recurring"] and e["seriesId"] == "standup" for e in first))
        self.assertEqual([e["uid"] for e in events(data)], [e["uid"] for e in first])   # stable

    def test_expanded_first_occurrence_without_its_recurrence_id(self):
        # Fastmail sends a series' first occurrence bare: no RECURRENCE-ID and
        # no RRULE. Its siblings' UID is what marks it as part of the series.
        bare = "BEGIN:VEVENT\nUID:s\nDTSTART:20261005T140000Z\nDTEND:20261005T143000Z\nSUMMARY:S\nEND:VEVENT"
        occ = ("BEGIN:VEVENT\nUID:s\nRECURRENCE-ID:20261012T140000Z\nDTSTART:20261012T140000Z\n"
               "DTEND:20261012T143000Z\nSUMMARY:S\nEND:VEVENT")
        got = sorted(events([bare, occ]), key=lambda e: e["start"])
        self.assertEqual([e["uid"] for e in got], ["F/work/s@20261005T140000Z", "F/work/s@20261012T140000Z"])
        self.assertTrue(all(e["recurring"] and e["seriesId"] == "s" for e in got))
        self.assertEqual(got[0]["recurrenceId"], "20261005T140000Z")

    def test_weekly_byday_count_with_exdate_and_an_override(self):
        master = ("BEGIN:VEVENT\nUID:w\nDTSTART;TZID=America/Chicago:20260928T090000\n"
                  "DTEND;TZID=America/Chicago:20260928T093000\nSUMMARY:Sync\n"
                  "RRULE:FREQ=WEEKLY;BYDAY=MO,WE;COUNT=6\n"
                  "EXDATE;TZID=America/Chicago:20261005T090000\nEND:VEVENT")
        moved = ("BEGIN:VEVENT\nUID:w\nRECURRENCE-ID;TZID=America/Chicago:20260930T090000\n"
                 "DTSTART;TZID=America/Chicago:20260930T110000\nDTEND;TZID=America/Chicago:20260930T113000\n"
                 "SUMMARY:Sync (moved)\nEND:VEVENT")
        got = sorted(events([master, moved]), key=lambda e: e["start"])
        # Six from the rule (Sep 28, 30; Oct 5, 7, 12, 14), less the EXDATE,
        # with the 30th replaced by its override. November's DST change
        # doesn't reach them: all at 9:00 CDT = 14:00Z.
        self.assertEqual([(e["start"], e["title"]) for e in got], [
            ("2026-09-28T14:00:00Z", "Sync"), ("2026-09-30T16:00:00Z", "Sync (moved)"),
            ("2026-10-07T14:00:00Z", "Sync"), ("2026-10-12T14:00:00Z", "Sync"), ("2026-10-14T14:00:00Z", "Sync")])
        self.assertEqual(got[1]["uid"], "F/work/w@20260930T140000Z")   # keyed by the occurrence it replaces
        self.assertEqual(len({e["uid"] for e in got}), 5)
        self.assertTrue(all(e["seriesId"] == "w" for e in got))

    def test_daily_until_across_dst_in_the_window(self):
        master = ("BEGIN:VEVENT\nUID:d\nDTSTART;TZID=America/Chicago:20261029T080000\nDURATION:PT1H\n"
                  "RRULE:FREQ=DAILY;UNTIL=20261102T140000Z\nEND:VEVENT")
        got = sorted(events([master]), key=lambda e: e["start"])
        # 8:00 local every day: 13:00Z until DST ends on 1 November, then 14:00Z.
        self.assertEqual([e["start"] for e in got], ["2026-10-29T13:00:00Z", "2026-10-30T13:00:00Z",
                                                     "2026-10-31T13:00:00Z"])  # Nov 1 is past the window end
        wide = ("2026-10-01T00:00:00Z", "2026-12-01T00:00:00Z")
        got = sorted(events([master], window=wide), key=lambda e: e["start"])
        self.assertEqual([e["start"] for e in got][-2:], ["2026-11-01T14:00:00Z", "2026-11-02T14:00:00Z"])

    def test_monthly_and_all_day_yearly(self):
        self.assertEqual(ical.occurrences(date(2026, 1, 31), "FREQ=MONTHLY;COUNT=3", datetime(2027, 1, 1, tzinfo=timezone.utc)),
                         [date(2026, 1, 31), date(2026, 3, 31), date(2026, 5, 31)])   # no 31st in Feb or April
        self.assertEqual(ical.occurrences(date(2026, 9, 1), "FREQ=MONTHLY;BYDAY=-1FR;COUNT=2", date(2027, 1, 1)),
                         [date(2026, 9, 25), date(2026, 10, 30)])
        self.assertEqual(ical.occurrences(date(2024, 2, 29), "FREQ=YEARLY", date(2028, 12, 31)),
                         [date(2024, 2, 29), date(2028, 2, 29)])

    def test_unsupported_rule_gives_the_first_and_says_so(self):
        start = datetime(2026, 10, 1, 9, tzinfo=timezone.utc)
        with mock.patch.object(ical, "warn") as warn:
            got = ical.occurrences(start, "FREQ=YEARLY;BYWEEKNO=20", datetime(2027, 1, 1, tzinfo=timezone.utc))
        self.assertEqual(got, [start])
        warn.assert_called_once()

    # What edit.py puts in the local copy straight after a write, and what a
    # calendar the server can't expand shows (caldav.fetch): it has to match
    # the server's own expansion, not wait for it.

    def test_rdate_exdate_and_overrides_together(self):
        master = ("BEGIN:VEVENT\nUID:so\nDTSTART;TZID=America/Chicago:20260907T100000\n"
                  "DTEND;TZID=America/Chicago:20260907T110000\nRRULE:FREQ=WEEKLY;BYDAY=MO;COUNT=4\n"
                  "EXDATE;TZID=America/Chicago:20260914T100000\n"
                  "RDATE;TZID=America/Chicago:20261002T150000\n"
                  "RDATE;VALUE=PERIOD:20261009T200000Z/PT1H\nSUMMARY:Standup\nEND:VEVENT")
        moved = ("BEGIN:VEVENT\nUID:so\nRECURRENCE-ID;TZID=America/Chicago:20260921T100000\n"
                 "DTSTART;TZID=America/Chicago:20260922T140000\nDTEND;TZID=America/Chicago:20260922T150000\n"
                 "SUMMARY:Standup (Tuesday)\nEND:VEVENT")
        got = sorted(events([master, moved]), key=lambda e: e["start"])
        self.assertEqual([(e["start"], e["title"]) for e in got], [
            ("2026-09-07T15:00:00Z", "Standup"), ("2026-09-22T19:00:00Z", "Standup (Tuesday)"),
            ("2026-09-28T15:00:00Z", "Standup"), ("2026-10-02T20:00:00Z", "Standup"),
            ("2026-10-09T20:00:00Z", "Standup")])
        self.assertTrue(all(e["seriesId"] == "so" for e in got))
        self.assertEqual(got[3]["recurrenceId"], "20261002T200000Z")

    def test_rdate_alone_makes_a_series(self):
        one = ("BEGIN:VEVENT\nUID:rd\nDTSTART:20261001T120000Z\nDTEND:20261001T130000Z\n"
               "RDATE:20261015T120000Z,20261020T120000Z\nEND:VEVENT")
        got = sorted(events([one]), key=lambda e: e["start"])
        self.assertEqual([e["recurrenceId"] for e in got], ["20261001T120000Z", "20261015T120000Z", "20261020T120000Z"])

    def test_weekly_by_monthday_limits_the_days(self):
        # RFC 5545 doesn't allow it, dateutil reads it as a limit: the 15th, monthly.
        got = ical.occurrences(date(2026, 1, 15), "FREQ=WEEKLY;BYMONTHDAY=15", date(2027, 1, 1))
        self.assertEqual(got, [date(2026, m, 15) for m in range(1, 13)])
        got = ical.occurrences(date(2026, 1, 15), "FREQ=WEEKLY;BYDAY=TH;BYMONTHDAY=15", date(2027, 1, 1))
        self.assertEqual(got, [date(2026, 1, 15), date(2026, 10, 15)])   # the 15ths that are Thursdays

    def test_bysetpos_last_weekday(self):
        got = ical.occurrences(datetime(2026, 9, 30, 16, tzinfo=ZoneInfo("America/Chicago")),
                               "FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1", datetime(2027, 1, 1, tzinfo=timezone.utc))
        self.assertEqual([t.date() for t in got], [date(2026, 9, 30), date(2026, 10, 30), date(2026, 11, 30), date(2026, 12, 31)])

    def test_yearly_by_month(self):
        end = date(2031, 1, 1)
        # A birthday written the long way, Thanksgiving, and a quarterly first Monday.
        self.assertEqual(ical.occurrences(date(1990, 1, 15), "FREQ=YEARLY;BYMONTH=1;BYMONTHDAY=15", end)[-2:],
                         [date(2029, 1, 15), date(2030, 1, 15)])
        self.assertEqual(ical.occurrences(date(2026, 11, 26), "FREQ=YEARLY;BYMONTH=11;BYDAY=4TH;COUNT=3", end),
                         [date(2026, 11, 26), date(2027, 11, 25), date(2028, 11, 23)])
        self.assertEqual(ical.occurrences(date(2026, 1, 5), "FREQ=YEARLY;BYMONTH=1,4,7,10;BYDAY=1MO;COUNT=4", end),
                         [date(2026, 1, 5), date(2026, 4, 6), date(2026, 7, 6), date(2026, 10, 5)])
        self.assertEqual(ical.occurrences(date(2026, 3, 9), "FREQ=YEARLY;BYMONTH=3,9;COUNT=3", end),
                         [date(2026, 3, 9), date(2026, 9, 9), date(2027, 3, 9)])

    def test_daily_on_weekdays_and_monthly_friday_13th(self):
        got = ical.occurrences(date(2026, 10, 2), "FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR;COUNT=3", date(2027, 1, 1))
        self.assertEqual(got, [date(2026, 10, 2), date(2026, 10, 5), date(2026, 10, 6)])
        got = ical.occurrences(date(2026, 1, 1), "FREQ=MONTHLY;BYDAY=FR;BYMONTHDAY=13", date(2027, 12, 31))
        self.assertEqual(got, [date(2026, 2, 13), date(2026, 3, 13), date(2026, 11, 13), date(2027, 8, 13)])

    def test_a_series_begun_long_ago_still_reaches_the_window(self):
        old = ("BEGIN:VEVENT\nUID:od\nDTSTART;TZID=America/Chicago:20100101T070000\n"
               "DTEND;TZID=America/Chicago:20100101T073000\nRRULE:FREQ=DAILY\nEND:VEVENT")
        got = events([old])
        self.assertEqual(len(got), 61)   # every day of September and October 2026
        self.assertEqual(min(e["start"] for e in got), "2026-09-01T12:00:00Z")
        weekly = ("BEGIN:VEVENT\nUID:ow\nDTSTART;VALUE=DATE:19950103\nRRULE:FREQ=WEEKLY;INTERVAL=2\nEND:VEVENT")
        self.assertEqual(len(events([weekly])), 5)   # every other Tuesday: 1, 15, 29 Sep, 13, 27 Oct

    def test_endless_rule_stops(self):
        start = datetime(2000, 1, 1, tzinfo=timezone.utc)
        got = ical.occurrences(start, "FREQ=DAILY", datetime(2100, 1, 1, tzinfo=timezone.utc))
        self.assertEqual(len(got), ical.MAX_STEPS)

    def test_repeated_days_count_once(self):
        got = ical.occurrences(date(2026, 1, 5), "FREQ=MONTHLY;BYDAY=" + ",".join(["1MO"] * 500) + ";COUNT=3",
                               date(2027, 1, 1))
        self.assertEqual(got, [date(2026, 1, 5), date(2026, 2, 2), date(2026, 3, 2)])

    def test_a_rule_with_too_many_days_gives_the_first(self):
        # Days that never come (a sixth Monday), listed many times over: every
        # period would look at each, so it isn't followed at all.
        start = datetime(2026, 1, 5, 9, tzinfo=timezone.utc)
        never = ",".join("%dMO" % n for n in range(-53, 54) if n)
        for rrule in ("FREQ=MONTHLY;BYDAY=" + never, "FREQ=YEARLY;BYDAY=" + never,
                      "FREQ=MONTHLY;BYMONTHDAY=1;BYSETPOS=" + ",".join(str(n) for n in range(1, 200))):
            with mock.patch.object(ical, "warn") as warn:
                got = ical.occurrences(start, rrule, datetime(2027, 1, 1, tzinfo=timezone.utc))
            self.assertEqual(got, [start], rrule[:30])
            warn.assert_called_once()

    def test_a_rule_running_off_the_calendar_stops(self):
        # A 30 February every other year, and a long interval: the periods pass
        # the year 9999 before MAX_STEPS.
        start = date(2026, 1, 1)
        self.assertEqual(ical.occurrences(start, "FREQ=YEARLY;INTERVAL=2;BYMONTH=2;BYMONTHDAY=30", date(2030, 1, 1)), [])
        self.assertEqual(ical.occurrences(start, "FREQ=DAILY;INTERVAL=999999", date(2030, 1, 1)), [start])
        self.assertEqual(ical.occurrences(start, "FREQ=MONTHLY;INTERVAL=999", date(2030, 1, 1)), [start])

    def test_numbered_days_past_53_are_not_read(self):
        start = date(2026, 1, 1)
        with mock.patch.object(ical, "warn"):
            self.assertEqual(ical.occurrences(start, "FREQ=YEARLY;BYDAY=60MO", date(2030, 1, 1)), [start])

    def test_days_that_never_come_stop_in_time(self):
        # Within the limits, a rule nothing ever matches still runs every
        # period; it has to stay cheap.
        import time
        days = ",".join("%dMO" % n for n in range(6, 6 + ical.MAX_PARTS // 2)) + "," + \
            ",".join("%dTU" % n for n in range(-6, -6 - ical.MAX_PARTS // 2, -1))
        t = time.monotonic()
        self.assertEqual(ical.occurrences(date(2026, 1, 1), "FREQ=MONTHLY;BYDAY=" + days, date(2030, 1, 1)), [])
        self.assertLess(time.monotonic() - t, 2)


class Syncing(unittest.TestCase):
    """A caldav account through sync_account and publish, with the server stubbed."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.patches = [mock.patch.object(sync, "CACHE", self.dir),
                        mock.patch.object(auth, "hidden_calendars", return_value={}),
                        mock.patch.object(caldav, "login", return_value=caldav.Session(HOME, ME, "pw")),
                        mock.patch.object(caldav, "schedules", return_value=True)]
        for p in self.patches:
            p.start()
        self.account = {"name": "F", "provider": "caldav", "email": ME, "url": HOME}
        self.cal = dict(CAL, name="Work", color="#00aa00", primary=True)
        self.reports = 0

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.dir)

    def run_sync(self, ctag, data, full=False):
        def report(session, method, url, body, depth):
            self.reports += 1
            return ('<d:multistatus xmlns:d="DAV:" xmlns:cal="urn:ietf:params:xml:ns:caldav"><d:response>'
                    '<d:href>/dav/work/x.ics</d:href><d:propstat><d:prop><d:getetag>"e9"</d:getetag>'
                    '<cal:calendar-data>%s</cal:calendar-data></d:prop><d:status>HTTP/1.1 200 OK</d:status>'
                    '</d:propstat></d:response></d:multistatus>' % ics(*data).replace("&", "&amp;")).encode()
        with mock.patch.object(caldav, "calendars", return_value=[dict(self.cal, ctag=ctag)]), \
                mock.patch.object(caldav, "_request", side_effect=report):
            return sync.sync_account(self.account, full, lambda *_: None)

    def test_ctag_unchanged_is_not_fetched(self):
        # The events are in October 2026: pin today, or they fall out of the window.
        with mock.patch.object(sync, "window_now", return_value=("2026-09-28", WINDOW)):
            one = ["BEGIN:VEVENT\nUID:u1\nDTSTART:20261003T120000Z\nDTEND:20261003T130000Z\nSUMMARY:One\nEND:VEVENT"]
            st = self.run_sync("c1", one)
            self.assertEqual((st["status"], self.reports), ("ok", 1))
            self.assertEqual(list(st["events"]), ["F/work/u1"])
            self.assertEqual(st["calendars"]["work"]["cursor"], "3:c1")
            st = self.run_sync("c1", [])   # the server would say nothing is there: never asked
            self.assertEqual((self.reports, list(st["events"])), (1, ["F/work/u1"]))
            # A moved ctag refetches the calendar whole: what's gone is gone.
            two = ["BEGIN:VEVENT\nUID:u2\nDTSTART:20261004T120000Z\nSUMMARY:Two\nEND:VEVENT"]
            st = self.run_sync("c2", two)
            self.assertEqual((self.reports, list(st["events"])), (2, ["F/work/u2"]))
            self.assertEqual(st["calendars"]["work"]["cursor"], "3:c2")
            st = self.run_sync("c2", two, full=True)   # --full always fetches
            self.assertEqual(self.reports, 3)

    def test_a_new_email_is_read_at_the_next_sync(self):
        # Organised by an address the account didn't have till now.
        mine = ["BEGIN:VEVENT\nUID:o\nDTSTART:20261003T120000Z\nORGANIZER:mailto:new@example.com\n"
                "ATTENDEE:mailto:bob@example.com\nEND:VEVENT"]
        with mock.patch.object(sync, "window_now", return_value=("2026-09-28", WINDOW)):
            st = self.run_sync("c1", mine)
            self.assertEqual((self.reports, st["events"]["F/work/o"]["organizer"]), (1, False))
            self.run_sync("c1", mine)
            self.assertEqual(self.reports, 1)   # nothing changed: not fetched
            self.account["email"] = "New@Example.com"
            st = self.run_sync("c1", mine)   # same ctag, same day: fetched for the new address
            self.assertEqual((self.reports, st["events"]["F/work/o"]["organizer"]), (2, True))
            self.run_sync("c1", mine)
            self.assertEqual(self.reports, 2)

    def test_a_server_without_scheduling_makes_every_event_editable(self):
        self.cal["editable"] = True
        with mock.patch.object(sync, "window_now", return_value=("2026-09-28", WINDOW)), \
                mock.patch.object(caldav, "schedules", return_value=False):
            st = self.run_sync("c1", [MEETING])
        e = st["events"]["F/work/meet-1@example.com"]
        self.assertEqual((st["scheduling"], e["organizer"], e["editable"]), (False, False, True))

    def test_without_scheduling_an_invitation_still_says_if_you_answered(self):
        # A mirror of a work calendar: the work address is one of the account's
        # "addresses", not its email. The event is yours to edit, and your
        # answer is the invitation's PARTSTAT, which the views mark.
        self.cal["editable"] = True
        self.account["email"] = ""
        invite = ("BEGIN:VEVENT\nUID:inv\nDTSTART:20261003T150000Z\nDTEND:20261003T160000Z\n"
                  "ORGANIZER:mailto:boss@corp.example\nATTENDEE;PARTSTAT=%s:mailto:Me@Corp.Example\n"
                  "ATTENDEE;PARTSTAT=ACCEPTED:mailto:boss@corp.example\nEND:VEVENT")
        with mock.patch.object(sync, "window_now", return_value=("2026-09-28", WINDOW)), \
                mock.patch.object(caldav, "schedules", return_value=False):
            st = self.run_sync("c1", [invite % "NEEDS-ACTION"])
            e = st["events"]["F/work/inv"]
            self.assertEqual((e["response"], e["organizer"], e["editable"]), ("none", False, True),
                             "no address of yours on it yet: nothing to answer")
            self.account["addresses"] = ["me@corp.example"]
            st = self.run_sync("c1", [invite % "NEEDS-ACTION"])   # a new address: read again
            e = st["events"]["F/work/inv"]
            self.assertEqual((e["response"], e["organizer"], e["editable"]), ("needsAction", False, True))
            self.assertEqual([g["me"] for g in e["guests"]], [False, True])
            st = self.run_sync("c2", [invite % "TENTATIVE"])
            self.assertEqual(st["events"]["F/work/inv"]["response"], "tentative")
            # Organised by an extra address, not the account's own email: still
            # not yours as organiser, and carries your ATTENDEE answer.
            mine = invite.replace("mailto:boss@corp.example\nATTENDEE;PARTSTAT=%s", "mailto:me@corp.example\nATTENDEE;PARTSTAT=%s")
            st = self.run_sync("c3", [mine % "NEEDS-ACTION"])
            e = st["events"]["F/work/inv"]
            self.assertEqual((e["response"], e["organizer"], e["editable"]), ("needsAction", False, True))
            # Moving that address into the account's own email makes it yours
            # (and refetches even with an unchanged ctag).
            self.account["email"] = "me@corp.example"
            st = self.run_sync("c3", [mine % "NEEDS-ACTION"])
            e = st["events"]["F/work/inv"]
            self.assertEqual((e["response"], e["organizer"], e["editable"]), ("organizer", True, True))

    def test_extra_address_does_not_make_you_organiser(self):
        # On a server that schedules, an event organised by one of "addresses"
        # is not yours (not editable, and deleting it goes quietly with
        # Schedule-Reply: F instead of cancelling for guests), while still
        # reading your answer from your ATTENDEE line under that address.
        from omcal import davedit
        self.cal["editable"] = True
        self.account["email"] = ME
        self.account["addresses"] = ["me@corp.example"]
        by_extra = ("BEGIN:VEVENT\nUID:ext\nDTSTART:20261003T150000Z\nDTEND:20261003T160000Z\n"
                    "ORGANIZER:mailto:me@corp.example\nATTENDEE;PARTSTAT=TENTATIVE:mailto:me@corp.example\n"
                    "ATTENDEE;PARTSTAT=ACCEPTED:mailto:bob@corp.example\nEND:VEVENT")
        by_email = ("BEGIN:VEVENT\nUID:own\nDTSTART:20261003T170000Z\nDTEND:20261003T180000Z\n"
                    "ORGANIZER:mailto:me@example.com\nATTENDEE;PARTSTAT=NEEDS-ACTION:mailto:me@example.com\n"
                    "ATTENDEE;PARTSTAT=ACCEPTED:mailto:bob@corp.example\nEND:VEVENT")
        solo = ("BEGIN:VEVENT\nUID:solo\nDTSTART:20261003T190000Z\nDTEND:20261003T200000Z\n"
                "SUMMARY:Focus\nEND:VEVENT")
        with mock.patch.object(sync, "window_now", return_value=("2026-09-28", WINDOW)):
            st = self.run_sync("c1", [by_extra, by_email, solo])
        ext = st["events"]["F/work/ext"]
        own = st["events"]["F/work/own"]
        bare = st["events"]["F/work/solo"]
        self.assertEqual((ext["organizer"], ext["editable"], ext["response"]), (False, False, "tentative"))
        self.assertEqual((own["organizer"], own["editable"], own["response"]), (True, True, "organizer"))
        self.assertEqual((bare["organizer"], bare["editable"], bare["response"]), (True, True, "organizer"))
        # Deleting the extra-address event sends Schedule-Reply: F, not an organiser cancellation.
        sent = []
        session = mock.Mock()
        session.send.side_effect = lambda m, u, b=None, h=None: (
            (200, {"etag": '"e9"'}, ics(by_extra).encode()) if m == "GET" else (sent.append((m, h)) or (204, {}, b""))
        )
        davedit.delete(self.account, session, ext, series=False)
        self.assertEqual(sent, [("DELETE", {"If-Match": '"e9"', "Schedule-Reply": "F"})])

    def test_extra_addresses_plain_string(self):
        self.assertEqual(caldav.extra_addresses({"email": "a@x.co", "addresses": "me@work.example"}), [])
        for bad in (42, None, {"a": "me@work.example"}):
            self.assertEqual(caldav.extra_addresses({"email": "a@x.co", "addresses": bad}), [])

    def test_extra_addresses_number_entry(self):
        self.assertEqual(caldav.extra_addresses({"addresses": [123, 4.5, "me@work.example"]}), ["me@work.example"])

    def test_extra_addresses_null_entry(self):
        self.assertEqual(caldav.extra_addresses({"addresses": [None, "me@work.example"]}), ["me@work.example"])

    def test_extra_addresses_entry_without_at(self):
        self.assertEqual(caldav.extra_addresses({"addresses": ["not-an-address", "", "   ", "me@work.example"]}),
                         ["me@work.example"])

    def test_extra_addresses_entry_with_comma(self):
        self.assertEqual(caldav.extra_addresses({"addresses": ["a@x.co,b@y.co", "a@x.co, b@y.co", "me@work.example"]}),
                         ["me@work.example"])

    def test_extra_addresses_valid_list(self):
        self.assertEqual(caldav.extra_addresses({"email": "A@x.co", "addresses": [" b@Y.co ", "c@z.co", "B@y.co"]}),
                         ["b@y.co", "c@z.co"])
        self.assertEqual(caldav.extra_addresses({"email": ""}), [])

    def test_sync_ignores_invalid_addresses_without_raising(self):
        invite = ("BEGIN:VEVENT\nUID:inv\nDTSTART:20261003T150000Z\nDTEND:20261003T160000Z\n"
                  "ORGANIZER:mailto:boss@corp.example\nATTENDEE;PARTSTAT=TENTATIVE:mailto:me@corp.example\n"
                  "ATTENDEE;PARTSTAT=ACCEPTED:mailto:boss@corp.example\nEND:VEVENT")
        with mock.patch.object(sync, "window_now", return_value=("2026-09-28", WINDOW)):
            for bad in ("me@corp.example", 42, None, {"a": "me@corp.example"}):
                self.account["addresses"] = bad
                st = self.run_sync("c1", [invite], full=True)
                self.assertEqual((st["status"], st["events"]["F/work/inv"]["response"]), ("ok", "none"))
            self.account["addresses"] = [123, None, "no-at", "a@x.co,b@y.co", "me@corp.example"]
            st = self.run_sync("c1", [invite], full=True)
            self.assertEqual((st["status"], st["events"]["F/work/inv"]["response"]), ("ok", "tentative"))

    def test_into_events_json(self):
        with mock.patch.object(sync, "window_now", return_value=("2026-09-28", WINDOW)):
            st = self.run_sync("c1", [MEETING])
            out = sync.publish([self.account], {"F": st})
        self.assertEqual(out["accounts"][0]["provider"], "caldav")
        self.assertEqual(out["accounts"][0]["status"], "ok")
        self.assertEqual(out["calendars"][0], {"account": "F", "id": "work", "name": "Work", "color": "#00aa00",
                                               "primary": True, "editable": False, "shown": True, "error": ""})
        [e] = out["events"]
        self.assertEqual((e["uid"], e["etag"], e["alsoIn"]), ("F/work/meet-1@example.com", '"e9"', []))
        self.assertEqual(e["href"], "https://caldav.example.com/dav/work/x.ics")
        self.assertIsNone(e["recurrenceId"])
        # The model's shape, plus the two fields only CalDAV needs for writing back.
        self.assertEqual(set(e) - {"alsoIn", "href", "recurrenceId"}, set(_google_shape()))
        self.assertTrue(os.path.exists(os.path.join(self.dir, "events.json")))

    def test_signin_hint_is_one_runnable_command(self):
        cmd = lambda **a: caldav.auth.signin_command(dict({"name": "N", "provider": "caldav"}, **a))
        self.assertEqual(cmd(url="https://dav.example.com/cal/", user="me"), "signin N")
        self.assertEqual(caldav.auth.signin_command({"name": "W", "provider": "microsoft"}), "signin W")
        with mock.patch.object(sync, "window_now", return_value=("2026-09-28", WINDOW)):
            out = sync.publish([self.account], {"F": self.run_sync("c1", [MEETING])})
        self.assertEqual(out["accounts"][0]["signin"], "signin F")

    def test_caldav_service_names_the_host(self):
        svc = lambda url: caldav.auth.caldav_service({"url": url})
        self.assertEqual(svc("https://caldav.fastmail.com/dav/calendars/user/me@fastmail.com/"), "Fastmail")
        self.assertEqual(svc("https://p42-caldav.icloud.com/1234/calendars/"), "iCloud")
        self.assertEqual(svc("https://dav.example.com/cal/"), "the server")
        self.assertEqual(svc("https://notfastmail.com/"), "the server")

    def test_device_code_is_shown_before_the_page_opens(self):
        auth = caldav.auth
        out = io.StringIO()
        with mock.patch.object(auth.subprocess, "run") as run, \
             mock.patch.object(auth.subprocess, "Popen") as popen, \
             mock.patch.object(auth.shutil, "which", return_value="/usr/bin/x"), \
             mock.patch.object(auth.sys.stdin, "isatty", return_value=True), \
             mock.patch("builtins.input", side_effect=lambda prompt: self.assertFalse(popen.called)) as ask, \
             mock.patch("sys.stdout", out):
            run.return_value.returncode = 0
            auth.hand_over_code("https://microsoft.com/devicelogin", "ABCD1234")
        self.assertIn("ABCD1234", out.getvalue())
        self.assertIn("clipboard", out.getvalue())
        ask.assert_called_once()
        popen.assert_called_once()
        # The code goes in on stdin: a command line is readable by every local account.
        self.assertEqual(run.call_args[0][0], ["wl-copy"])
        self.assertEqual(run.call_args[1]["input"], "ABCD1234")

    def test_device_code_without_a_terminal_opens_nothing(self):
        auth = caldav.auth
        out = io.StringIO()
        with mock.patch.object(auth.subprocess, "run") as run, \
             mock.patch.object(auth.subprocess, "Popen") as popen, \
             mock.patch.object(auth.sys.stdin, "isatty", return_value=False), \
             mock.patch("sys.stdout", out):
            run.return_value.returncode = 0
            auth.hand_over_code("https://microsoft.com/devicelogin", "ABCD1234")
        popen.assert_not_called()
        self.assertIn("https://microsoft.com/devicelogin", out.getvalue())

    def _ms_signin(self, upn, expect):
        auth = caldav.auth
        replies = [{"device_code": "d", "user_code": "C", "verification_uri": "https://microsoft.com/devicelogin",
                    "interval": 0, "expires_in": 60},
                   {"access_token": "a", "refresh_token": "r"}]
        with mock.patch.object(auth, "post_form", side_effect=replies), \
             mock.patch.object(auth, "get_json", return_value={"userPrincipalName": upn}), \
             mock.patch.object(auth, "hand_over_code"), \
             mock.patch.object(auth.time, "sleep"), \
             mock.patch.object(auth, "secret_store") as store, \
             mock.patch.object(auth, "save_account") as save, \
             mock.patch("sys.stdout", io.StringIO()), mock.patch("sys.stderr", io.StringIO()) as err:
            try:
                auth.add_microsoft("W", "t1", "c1", expect=expect)
                code = 0
            except SystemExit as e:
                code = e.code
        return code, store, save, err.getvalue()

    def test_signing_in_again_as_someone_else_saves_nothing(self):
        code, store, save, err = self._ms_signin("other@x", "w@x")
        self.assertEqual(code, 1)
        store.assert_not_called()
        save.assert_not_called()
        self.assertIn("other@x", err)
        self.assertIn("w@x", err)

    def test_signing_in_again_as_the_same_account_saves(self):
        code, store, save, _ = self._ms_signin("W@X", "w@x")
        self.assertEqual(code, 0)
        store.assert_called_once_with("W", {"refresh_token": "r"})
        save.assert_called_once()

    def test_google_sign_in_as_someone_else_saves_nothing(self):
        auth = caldav.auth
        with mock.patch.object(auth, "get_json", return_value={"email": "other@example.com"}), \
             mock.patch.object(auth, "secret_store") as store, \
             mock.patch.object(auth, "save_account") as save, \
             mock.patch("sys.stderr", io.StringIO()):
            with self.assertRaises(SystemExit):
                auth.same_account("G", "g@example.com", auth.get_json("u", "t").get("email"))
        store.assert_not_called()
        save.assert_not_called()
        # Adding an account (no saved address yet) takes whoever signs in.
        auth.same_account("G", None, "anyone@example.com")

    def test_a_new_account_takes_whoever_signs_in(self):
        code, store, save, _ = self._ms_signin("new@x", None)
        self.assertEqual(code, 0)
        store.assert_called_once()
        self.assertEqual(save.call_args[0][0]["email"], "new@x")

    def test_a_new_account_with_no_address_saves_nothing(self):
        # A record without an address could never be checked when it is signed in again.
        for upn in ("", None, "  "):
            code, store, save, _ = self._ms_signin(upn, None)
            self.assertEqual(code, 1)
            store.assert_not_called()
            save.assert_not_called()

    def test_signing_in_again_with_no_saved_address_saves_nothing(self):
        # Even if the up-front check in signin() were skipped, a blank saved
        # address is not the "new account" case: nothing is stored.
        for expect in ("", "  "):
            code, store, save, err = self._ms_signin("anyone@x", expect)
            self.assertEqual(code, 1)
            store.assert_not_called()
            save.assert_not_called()
            self.assertIn("calendar-ctl remove W", err)

    def test_a_blank_legacy_record_cant_be_signed_in_again(self):
        # Saved by an older add when the provider gave no address: "email"
        # empty or missing. signin refuses before any sign-in starts.
        auth = caldav.auth
        for prov, extra in (("microsoft", {"tenant": "t1", "clientId": "c1"}),
                            ("google", {"clientId": "gc"})):
            for blank in ({"email": ""}, {}):
                entry = dict({"name": "B", "provider": prov}, **extra, **blank)
                with mock.patch.object(auth, "load_accounts", return_value=[entry]), \
                     mock.patch.object(auth, "add_microsoft") as ms, \
                     mock.patch.object(auth, "google_signin") as gs, \
                     mock.patch.object(auth, "secret_load", return_value={"client_secret": "s"}), \
                     mock.patch.object(auth, "secret_store") as store, \
                     mock.patch.object(auth, "save_account") as save, \
                     mock.patch("sys.stdout", io.StringIO()), mock.patch("sys.stderr", io.StringIO()) as err:
                    with self.assertRaises(SystemExit):
                        auth.signin("B")
                ms.assert_not_called()
                gs.assert_not_called()
                store.assert_not_called()
                save.assert_not_called()
                self.assertIn("calendar-ctl add-" + prov + " B", err.getvalue())

    def test_adding_a_name_already_saved_replaces_nothing(self):
        # First-time setup is separate: adding never overwrites a saved
        # account; signing it in again is `signin`, which checks the identity.
        from importlib.machinery import SourceFileLoader
        import importlib.util
        loader = SourceFileLoader("calendar_ctl", os.path.join(os.path.dirname(__file__), "..", "scripts",
                                                               "calendar-ctl"))
        ctl = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(ctl)
        saved = [{"name": "W", "provider": "microsoft", "tenant": "t1", "clientId": "c1", "email": "w@x"}]
        for argv in (["add-microsoft", "W", "--tenant", "t2", "--client-id", "c2"],
                     ["add-google", "W", "client.json"],
                     ["add-fastmail", "W", "w@x"]):
            with mock.patch.object(caldav.auth, "load_accounts", return_value=saved), \
                 mock.patch.object(ctl, "add_microsoft") as ms, \
                 mock.patch.object(ctl, "add_google") as gg, \
                 mock.patch.object(ctl, "add_fastmail") as fm, \
                 mock.patch("sys.stderr", io.StringIO()) as err:
                with self.assertRaises(SystemExit):
                    ctl.main(["calendar-ctl"] + argv)
            ms.assert_not_called(); gg.assert_not_called(); fm.assert_not_called()
            self.assertIn("calendar-ctl signin W", err.getvalue())
        # A new name goes through.
        with mock.patch.object(caldav.auth, "load_accounts", return_value=saved), \
             mock.patch.object(ctl, "add_microsoft") as ms:
            ctl.main(["calendar-ctl", "add-microsoft", "N", "--tenant", "t", "--client-id", "c"])
        ms.assert_called_once_with("N", "t", "c")

    def test_signin_reuses_the_saved_account(self):
        accounts = [{"name": "W", "provider": "microsoft", "tenant": "t1", "clientId": "c1", "email": "w@x"},
                    {"name": "G", "provider": "google", "clientId": "gc", "email": "g@x"},
                    {"name": "F", "provider": "caldav", "url": "https://caldav.fastmail.com/dav/x/", "user": "f@x"}]
        auth = caldav.auth
        with mock.patch.object(auth, "load_accounts", return_value=accounts), \
             mock.patch.object(auth, "add_microsoft") as ms, \
             mock.patch.object(auth, "google_signin") as gs, \
             mock.patch.object(auth, "add_caldav") as cd, \
             mock.patch.object(auth, "secret_load", return_value={"refresh_token": "r", "client_secret": "s"}), \
             mock.patch("builtins.print"):
            auth.signin("W")
            auth.signin("G")
            auth.signin("F")
        ms.assert_called_once_with("W", "t1", "c1", expect="w@x")
        gs.assert_called_once_with("G", "gc", "s", expect="g@x")
        cd.assert_called_once_with("F", "https://caldav.fastmail.com/dav/x/", "f@x", what="Fastmail")

    def test_a_broken_event_is_skipped(self):
        bad = ["BEGIN:VEVENT\nUID:bad\nDTSTART:2026-10-03\nEND:VEVENT"]
        with mock.patch.object(caldav.ical, "warn") as warn:
            st = self.run_sync("c1", bad)
        self.assertEqual((st["status"], st["events"]), ("ok", {}))
        warn.assert_called_once()

    def test_signed_out(self):
        with mock.patch.object(caldav, "calendars", side_effect=auth.AuthError("refused")):
            st = sync.sync_account(self.account, False, lambda *_: None)
        self.assertEqual(st["status"], "signin")


def _options_server(*dav_lines, status=200):
    """A one-request stub on this machine answering OPTIONS with these DAV lines."""
    import http.server
    import threading

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_OPTIONS(self):
            self.send_response(status)
            for line in dav_lines:
                self.send_header("DAV", line)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    return srv, caldav.Session("http://127.0.0.1:%d/me/" % srv.server_port, "me", "pw")


class Scheduling(unittest.TestCase):
    """Does the server send invitations and replies (RFC 6638 calendar-auto-schedule)?"""

    def ask(self, *lines, status=200, unknown=True):
        srv, session = _options_server(*lines, status=status)
        try:
            return caldav.schedules(session, unknown)
        finally:
            srv.server_close()

    def test_from_the_dav_header(self):
        # Radicale 3.9.2's header, word for word: it stores, it doesn't schedule.
        self.assertFalse(self.ask("1, 2, 3, calendar-access, addressbook, extended-mkcol"))
        self.assertTrue(self.ask("1, 2, 3, calendar-access, calendar-auto-schedule"))
        # Features over several DAV lines are all read.
        self.assertTrue(self.ask("1, 2, 3, access-control", "calendar-access, Calendar-Auto-Schedule"))
        # No DAV header at all is a proxy's answer, not the server's: as unknown.
        self.assertTrue(self.ask())
        self.assertFalse(self.ask(unknown=False))

    def test_a_server_that_wont_say_keeps_the_last_answer(self):
        self.assertFalse(self.ask(status=405, unknown=False))
        self.assertTrue(self.ask(status=501, unknown=True))

    def test_fastmail_and_icloud_always_schedule(self):
        with mock.patch.object(caldav.Session, "send", side_effect=AssertionError("asked")):
            for url in ("https://caldav.fastmail.com/dav/calendars/user/me@fastmail.com/",
                        "https://p42-caldav.icloud.com/1234/calendars/"):
                self.assertTrue(caldav.schedules(caldav.Session(url, "me", "pw")))

    def test_kept_with_the_account_and_published(self):
        d = tempfile.mkdtemp()
        asked = []
        account = {"name": "R", "provider": "caldav", "email": "", "url": HOME}
        with mock.patch.object(sync, "CACHE", d), \
                mock.patch.object(sync, "window_now", return_value=("2026-09-28", WINDOW)), \
                mock.patch.object(auth, "hidden_calendars", return_value={}), \
                mock.patch.object(caldav, "login", return_value=caldav.Session(HOME, ME, "pw")), \
                mock.patch.object(caldav, "calendars", return_value=[dict(CAL, name="Work")]), \
                mock.patch.object(caldav, "_request", return_value=_multistatus([])), \
                mock.patch.object(caldav, "schedules", side_effect=lambda s, u=True: asked.append(u) or False):
            st = sync.sync_account(account, False, lambda *_: None)
            self.assertEqual((st["status"], st["scheduling"], asked), ("ok", False, [True]))
            st = sync.sync_account(account, False, lambda *_: None)
            self.assertEqual(asked, [True])   # once a day, not every pass
            out = sync.publish([account, {"name": "G", "provider": "google"}], {"R": st, "G": {}})
        shutil.rmtree(d)
        self.assertEqual([a["scheduling"] for a in out["accounts"]], [False, True])


def _multistatus(data, href="/dav/x.ics"):
    return ('<d:multistatus xmlns:d="DAV:" xmlns:cal="urn:ietf:params:xml:ns:caldav"><d:response>'
            '<d:href>%s</d:href><d:propstat><d:prop><d:getetag>"e9"</d:getetag>'
            '<cal:calendar-data>%s</cal:calendar-data></d:prop><d:status>HTTP/1.1 200 OK</d:status>'
            '</d:propstat></d:response></d:multistatus>' % (href, ics(*data).replace("&", "&amp;"))).encode()


class OneBadCalendar(unittest.TestCase):
    """Radicale 3.9 fails a whole calendar's expanding REPORT for one event it
    can't expand (400 or 500). That calendar is read unexpanded and expanded
    here; one that still can't be read keeps its old events, and the account's
    other calendars sync either way."""

    def test_only_a_bad_request_or_a_server_error_retries_unexpanded(self):
        # A server that is down or overloaded (502 to 504) isn't asked for more.
        self.assertEqual([caldav.expand_failed(caldav.auth.HttpError("h", c)) for c in (400, 500, 501, 502, 503, 504, 404)],
                         [True, True, True, False, False, False, False])

    FLOATING = ("BEGIN:VEVENT\nUID:float\nDTSTART:20261005T090000\nDTEND:20261005T100000\n"
                "RRULE:FREQ=WEEKLY;COUNT=3\nSUMMARY:Floating weekly\nEND:VEVENT")
    ONE = "BEGIN:VEVENT\nUID:one\nDTSTART:20261003T120000Z\nDTEND:20261003T130000Z\nSUMMARY:One\nEND:VEVENT"

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.patches = [mock.patch.object(sync, "CACHE", self.dir),
                        mock.patch.object(sync, "window_now", return_value=("2026-09-28", WINDOW)),
                        mock.patch.object(auth, "hidden_calendars", return_value={}),
                        mock.patch.object(caldav, "login", return_value=caldav.Session(HOME, ME, "pw")),
                        mock.patch.object(caldav, "schedules", return_value=True),
                        mock.patch.object(ical, "warn")]
        for p in self.patches:
            p.start()
        self.account = {"name": "F", "provider": "caldav", "email": ME, "url": HOME}
        self.cals = [{"id": "work", "href": HOME + "work/", "name": "Work", "editable": True, "ctag": "p1"},
                     {"id": "family", "href": HOME + "family/", "name": "Family", "editable": True, "ctag": "f1"}]
        self.failing = {}        # calendar id -> (code when expanded, code when not, or None)
        self.bodies = []

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.dir)

    def report(self, session, method, url, body, depth):
        cid = url.rstrip("/").rsplit("/", 1)[1]
        expanded = "<c:expand" in body
        self.bodies.append((cid, expanded))
        codes = self.failing.get(cid, (None, None))
        code = codes[0] if expanded else codes[1]
        if code:
            raise auth.HttpError("caldav.example.com", code, "Internal Server Error")
        return _multistatus([self.FLOATING] if cid == "work" else [self.ONE], "/dav/%s/x.ics" % cid)

    def run_sync(self, full=False):
        with mock.patch.object(caldav, "calendars", return_value=[dict(c) for c in self.cals]), \
                mock.patch.object(caldav, "_request", side_effect=self.report):
            return sync.sync_account(self.account, full, lambda *_: None)

    def test_a_refused_expand_is_read_unexpanded_and_expanded_here(self):
        for code in (400, 500):
            self.bodies, self.failing = [], {"work": (code, None)}
            st = self.run_sync(full=True)
            self.assertEqual((st["status"], st["error"]), ("ok", ""))
            self.assertEqual(self.bodies, [("work", True), ("work", False), ("family", True)])
            weekly = sorted(e["start"] for e in st["events"].values() if e["calendar"] == "work")
            self.assertEqual(len(weekly), 3)   # the series, expanded here
            self.assertIn("F/family/one", st["events"])
            self.assertNotIn("error", st["calendars"]["work"])

    def test_a_calendar_that_still_fails_keeps_its_events_and_the_rest_sync(self):
        st = self.run_sync()
        before = {u for u, e in st["events"].items() if e["calendar"] == "work"}
        self.assertEqual(len(before), 3)
        # Something new lands in both, and Work can't be read at all now.
        self.cals = [dict(c, ctag=c["ctag"] + "x") for c in self.cals]
        self.failing = {"work": (500, 500)}
        self.ONE = self.ONE.replace("UID:one", "UID:two")
        st = self.run_sync()
        self.assertEqual(st["status"], "error")
        self.assertEqual(st["error"], "Work: the server answered HTTP 500")
        self.assertEqual({u for u, e in st["events"].items() if e["calendar"] == "work"}, before)
        self.assertEqual([u for u, e in st["events"].items() if e["calendar"] == "family"], ["F/family/two"])
        self.assertIsNone(st["calendars"]["work"]["cursor"])   # fetched whole next time
        self.assertEqual((st["windowDay"], st["calendars"]["family"]["cursor"]), ("2026-09-28", "3:f1x"))
        out = sync.publish([self.account], {"F": st})
        self.assertEqual([(c["id"], c["error"]) for c in out["calendars"]],
                         [("work", "the server answered HTTP 500"), ("family", "")])
        # Fixed on the server: the next pass reads it again, though its ctag hasn't moved.
        self.failing, self.bodies = {}, []
        st = self.run_sync()
        self.assertEqual((st["status"], st["error"], self.bodies), ("ok", "", [("work", True)]))

    def test_only_expand_failures_are_asked_again(self):
        self.failing = {"work": (404, None)}
        st = self.run_sync()
        self.assertEqual(self.bodies, [("work", True), ("family", True)])
        self.assertEqual(st["error"], "Work: the server answered HTTP 404")

    def test_a_sign_in_problem_is_still_the_whole_account(self):
        def refuse(*a):
            raise auth.AuthError("refused")
        with mock.patch.object(caldav, "calendars", return_value=self.cals), \
                mock.patch.object(caldav, "_request", side_effect=refuse):
            st = sync.sync_account(self.account, False, lambda *_: None)
        self.assertEqual(st["status"], "signin")


def _google_shape():
    from omcal import google
    return google.normalise("G", {"id": "p", "editable": True, "defaultRemind": []},
                            {"id": "1", "start": {"date": "2026-10-01"}, "end": {"date": "2026-10-02"}})


class Upgrade(unittest.TestCase):
    def test_a_phase_1_cursor_fetches_once_more(self):
        # State saved before events had an href holds the bare ctag; it no
        # longer matches, so each calendar is read again and gains them.
        self.assertNotEqual(caldav.cursor({"ctag": "c1"}), "c1")
        self.assertIsNone(caldav.cursor({}))


if __name__ == "__main__":
    unittest.main()


class PasswordStaysHome(unittest.TestCase):
    """The app password goes only to the account's own server."""

    def two_servers(self):
        """A, which redirects every request to B; B, which notes any password it gets."""
        import http.server
        import threading
        got = []

        class B(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                got.append(self.headers.get("Authorization"))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *a):
                pass

        b = http.server.HTTPServer(("127.0.0.1", 0), B)

        class A(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(302)
                self.send_header("Location", "http://127.0.0.1:%d/elsewhere" % b.server_port)
                self.end_headers()

            def log_message(self, *a):
                pass

        a = http.server.HTTPServer(("127.0.0.1", 0), A)
        for srv in (a, b):
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            self.addCleanup(srv.server_close)
            self.addCleanup(srv.shutdown)
        return a, got

    def test_a_redirect_is_not_followed_and_carries_no_password(self):
        a, got = self.two_servers()
        s = caldav.Session("http://127.0.0.1:%d/" % a.server_port, ME, "s3cret")
        with self.assertRaises(auth.HttpError) as c:
            s.send("GET", "http://127.0.0.1:%d/event.ics" % a.server_port)
        self.assertEqual(c.exception.code, 302)
        self.assertEqual(got, [])   # B was never asked, so never given the password

    def test_another_host_is_refused_before_anything_is_sent(self):
        s = caldav.Session(HOME, ME, "s3cret")
        with mock.patch.object(caldav._OPENER, "open", side_effect=AssertionError("nothing may be sent")):
            with self.assertRaises(caldav.ForeignHost) as c:
                s.send("GET", "https://attacker.example.net/steal")
        self.assertIn("attacker.example.net", str(c.exception))
        self.assertIsInstance(c.exception, auth.HttpError)   # sync reports it like any server error

    def test_which_hosts_are_the_accounts(self):
        self.assertTrue(caldav.same_service(HOME, "https://caldav.example.com/other/"))
        self.assertTrue(caldav.same_service("https://caldav.icloud.com/", "https://p42-caldav.icloud.com:443/1/calendars/"))
        self.assertTrue(caldav.same_service("https://p42-caldav.icloud.com/1/", "https://p17-caldav.icloud.com/1/"))
        self.assertFalse(caldav.same_service(HOME, "https://other.example.com/"))
        self.assertFalse(caldav.same_service("https://caldav.icloud.com/", "https://icloud.com.attacker.net/"))
        self.assertFalse(caldav.same_service("https://dav.example.co.uk/", "https://other.co.uk/"))
        self.assertFalse(caldav.same_service("https://caldav.fastmail.com/", "https://p42-caldav.icloud.com/"))


class Discovery(unittest.TestCase):
    """Finding the calendar home: iCloud's two hops, and a home that is its own answer."""

    class Fake:
        def __init__(self, url, replies):
            self.url, self.replies, self.asked = url, replies, []

        def send(self, method, url, body=None, headers=None):
            self.asked.append((method, url, headers.get("Depth")))
            return 207, {}, self.replies.get(url, b'<multistatus xmlns="DAV:"/>')

    @staticmethod
    def ms(href, prop):
        return ('<D:multistatus xmlns:D="DAV:" xmlns:C="urn:ietf:params:xml:ns:caldav"><D:response>'
                '<D:href>%s</D:href><D:propstat><D:prop>%s</D:prop><D:status>HTTP/1.1 200 OK</D:status>'
                '</D:propstat></D:response></D:multistatus>' % (href, prop)).encode()

    def test_icloud_principal_then_home(self):
        root = "https://caldav.icloud.com/"
        s = self.Fake(root, {
            root: self.ms("/", "<D:current-user-principal><D:href>/1234567/principal/</D:href>"
                               "</D:current-user-principal>"),
            root + "1234567/principal/": self.ms(
                "/1234567/principal/", "<C:calendar-home-set><D:href>https://p42-caldav.icloud.com:443/1234567/"
                                       "calendars/</D:href></C:calendar-home-set>"),
        })
        self.assertEqual(caldav.home(s), "https://p42-caldav.icloud.com:443/1234567/calendars/")
        self.assertEqual([a[2] for a in s.asked], ["0", "0"])

    def test_a_home_that_says_nothing_is_the_home(self):
        home = "https://caldav.fastmail.com/dav/calendars/user/me@example.com/"
        s = self.Fake(home, {})
        self.assertEqual(caldav.home(s), home)

    def test_a_home_on_another_host_is_refused(self):
        # HANCORE #17746 (c798ac8): signing in again must not hand the new
        # password to a host that a discovery reply names.
        url = "https://dav.example.com/p/"
        s = self.Fake(url, {url: self.ms("/p/", "<C:calendar-home-set><D:href>https://evil.example.net/cal/"
                                                "</D:href></C:calendar-home-set>")})
        with self.assertRaises(caldav.ForeignHost):
            caldav.home(s)

    def test_an_icloud_home_may_not_leave_icloud(self):
        root = "https://caldav.icloud.com/"
        s = self.Fake(root, {root: self.ms("/", "<C:calendar-home-set><D:href>https://icloud.com.evil.net/c/"
                                                 "</D:href></C:calendar-home-set>")})
        with self.assertRaises(caldav.ForeignHost):
            caldav.home(s)

    def test_a_principal_pointing_at_itself_stops(self):
        url = "https://dav.example.com/p/"
        s = self.Fake(url, {url: self.ms("/p/", "<D:current-user-principal><D:href>/p/</D:href>"
                                                "</D:current-user-principal>")})
        self.assertEqual(caldav.home(s), url)
        self.assertEqual(len(s.asked), 1)
