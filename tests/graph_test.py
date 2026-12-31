"""Graph delta items that carry only what changed.

    python3 -B -m unittest discover -s tests -p '*_test.py'
"""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from omcal import auth, files, graph, sync  # noqa: E402

CAL = {"id": "cal", "editable": True}
WINDOW = ("2026-09-01T00:00:00Z", "2026-12-01T00:00:00Z")


def full(eid, subject="ThreeOaks Fire Inspection", organizer=True):
    return {"id": eid, "subject": subject, "isOrganizer": organizer, "type": "occurrence",
            "seriesMasterId": "master", "start": {"dateTime": "2026-10-13T12:30:00.0000000"},
            "end": {"dateTime": "2026-10-13T13:30:00.0000000"},
            "responseStatus": {"response": "organizer"}, "showAs": "free", "@odata.etag": 'W/"2"'}


class PartialDeltaItems(unittest.TestCase):
    def run_fetch(self, items, events_by_id):
        calls = []

        def fake_get(url, tok, prefer="odata.maxpagesize=100"):
            if "/calendarView/delta" in url:
                return {"value": items, "@odata.deltaLink": "next"}
            calls.append((url, prefer))
            eid = url.rsplit("/", 1)[1]
            if eid not in events_by_id:
                raise graph.DeltaExpired()   # any failure to read it
            return events_by_id[eid]

        with mock.patch.object(graph, "_get", fake_get):
            events, removed, link = graph.fetch("Plan2", "tok", CAL, WINDOW, None, "me@plan2.example")
        return events, calls

    def test_a_partial_item_is_read_in_full(self):
        partial = {"id": "occ1", "start": {"dateTime": "2026-10-13T12:30:00.0000000"},
                   "end": {"dateTime": "2026-10-13T13:30:00.0000000"}, "@odata.etag": 'W/"2"'}
        events, calls = self.run_fetch([partial], {"occ1": full("occ1")})
        self.assertEqual([(e["title"], e["organizer"], e["editable"], e["response"]) for e in events],
                         [("ThreeOaks Fire Inspection", True, True, "organizer")])
        self.assertEqual(calls, [(graph.API + "/me/events/occ1", 'outlook.timezone="UTC"')])

    def test_a_complete_item_is_not_read_again(self):
        events, calls = self.run_fetch([full("occ2")], {})
        self.assertEqual(calls, [])
        self.assertEqual(events[0]["title"], "ThreeOaks Fire Inspection")

    def test_an_untitled_event_is_not_mistaken_for_a_partial_one(self):
        events, calls = self.run_fetch([full("occ3", subject="")], {})
        self.assertEqual(calls, [])
        self.assertEqual(events[0]["title"], "(no title)")

    def test_a_partial_item_that_cant_be_read_is_skipped(self):
        partial = {"id": "gone", "start": {"dateTime": "2026-10-13T12:30:00.0000000"},
                   "end": {"dateTime": "2026-10-13T13:30:00.0000000"}}
        events, calls = self.run_fetch([partial], {})
        self.assertEqual(events, [])
        self.assertEqual(len(calls), 1)



class UnreadableItems(unittest.TestCase):
    """An event Graph won't hand over in full is never quietly dropped."""
    PART = {k: full("occ1")[k] for k in ("id", "start", "end")}

    def setUp(self):
        self.replies, self.lookups, self.slept = [], 0, []
        self.items = [self.PART, full("occ2")]
        for p in (mock.patch.object(graph, "_get", self.get),
                  mock.patch.object(graph.time, "sleep", self.slept.append)):
            p.start()
            self.addCleanup(p.stop)

    def get(self, url, tok, prefer="odata.maxpagesize=100"):
        if "/delta" in url or url == "next":
            return {"value": self.items, "@odata.deltaLink": "next"}
        self.lookups += 1
        r = self.replies.pop(0) if self.replies else full(url.rsplit("/", 1)[1])
        if isinstance(r, Exception):
            raise r
        return r

    def fetch(self):
        unread = []
        events, removed, _ = graph.fetch("Work", "tok", CAL, WINDOW, None, "", unread)
        return [e["uid"][-4:] for e in events], removed, unread

    def test_a_busy_server_is_asked_again(self):
        self.replies = [auth.HttpError("g", 429), ConnectionResetError()]
        self.assertEqual(self.fetch(), (["occ1", "occ2"], [], []))
        self.assertEqual(self.slept, [1, 3])

    def test_what_still_fails_is_reported_and_only_waited_for_once(self):
        self.items = [self.PART, dict(self.PART, id="occ3"), full("occ2")]
        self.replies = [auth.HttpError("g", 503)] * 4
        self.assertEqual(self.fetch(), (["occ2"], [], ["Work/cal/occ1", "Work/cal/occ3"]))
        self.assertEqual((self.lookups, self.slept), (4, [1, 3]))

    def test_a_refusal_is_not_asked_again(self):
        self.replies = [auth.HttpError("g", 403)]
        self.assertEqual(self.fetch()[2], ["Work/cal/occ1"])
        self.assertEqual(self.lookups, 1)

    def test_a_deleted_event_is_removed(self):
        self.replies = [auth.HttpError("g", 404)]
        self.assertEqual(self.fetch(), (["occ2"], ["Work/cal/occ1"], []))

    def test_out_of_time_or_offline_stops_the_fetch(self):
        self.replies = [files.ReplyTooLarge("late")]
        self.assertRaises(files.ReplyTooLarge, self.fetch)
        self.assertEqual(self.lookups, 1)
        self.replies = [ConnectionResetError()] * 3
        self.assertRaises(ConnectionResetError, self.fetch)

    def test_a_full_sync_keeps_the_saved_copy_and_says_so(self):
        account = {"name": "Work", "provider": "microsoft", "email": "me@work.example"}
        cal = dict(CAL, name="Calendar", primary=True)
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(sync, "CACHE", tmp), \
                mock.patch.object(auth, "ms_access", lambda a: "tok"), \
                mock.patch.object(auth, "hidden_calendars", lambda: {}), \
                mock.patch.object(graph, "calendars", lambda tok: [cal]):
            def run(full_sync):
                st = sync.sync_account(account, full_sync, lambda line: None)
                return st["status"], sorted(u[-4:] for u in st["events"]), st["calendars"]["cal"]["cursor"], st["error"]

            self.assertEqual(run(True), ("ok", ["occ1", "occ2"], "next", ""))
            self.replies = [auth.HttpError("g", 503)] * 3
            self.assertEqual(run(True), ("error", ["occ1", "occ2"], None, "Calendar: 1 event couldn't be read"))
            self.assertEqual(run(False), ("ok", ["occ1", "occ2"], "next", ""))


class SeriesMasters(unittest.TestCase):
    """The delta lists a series' master beside its occurrences; only those are events."""

    def fetch(self, items, whole=None):
        def fake_get(url, tok, prefer="odata.maxpagesize=100"):
            return {"value": items, "@odata.deltaLink": "next"} if "/delta" in url else whole

        with mock.patch.object(graph, "_get", fake_get):
            events, removed, _ = graph.fetch("Work", "tok", CAL, WINDOW, None, "me@work.example")
        return [e["uid"] for e in events], removed

    def test_a_master_is_dropped_and_its_occurrences_kept(self):
        master = dict(full("master"), type="seriesMaster", seriesMasterId=None)
        moved = dict(full("occ2"), type="exception")
        single = dict(full("one"), type="singleInstance", seriesMasterId=None)
        self.assertEqual(self.fetch([master, full("occ1"), moved, single]),
                         (["Work/cal/occ1", "Work/cal/occ2", "Work/cal/one"], ["Work/cal/master"]))

    def test_a_partial_master_is_dropped_once_read_in_full(self):
        part = {k: full("master")[k] for k in ("id", "start", "end")}
        whole = dict(full("master"), type="seriesMaster", seriesMasterId=None)
        self.assertEqual(self.fetch([part], whole), ([], ["Work/cal/master"]))


if __name__ == "__main__":
    unittest.main()
