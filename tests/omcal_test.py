"""The sync side: join links, Graph's timestamps, and de-duplication.

    python3 -B -m unittest discover -s tests -p '*_test.py'
"""
import os
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from omcal.model import find_join, parse_instant, plain_notes, utc_iso  # noqa: E402
from omcal.sync import dedupe, with_notes  # noqa: E402
from omcal import google, graph  # noqa: E402
from omcal import auth, files, sync  # noqa: E402
import io  # noqa: E402
import tempfile  # noqa: E402


class JoinLinks(unittest.TestCase):
    def test_teams_behind_an_href(self):
        html = '<a href="https://teams.microsoft.com/l/meetup-join/19%3ameeting_x/0?context=1">Click here to join</a>'
        self.assertEqual(find_join(html)["kind"], "teams")

    def test_zoom_and_meet_in_text(self):
        self.assertEqual(find_join("Join: https://acme.zoom.us/j/123456789?pwd=x.")["url"],
                         "https://acme.zoom.us/j/123456789?pwd=x")
        self.assertEqual(find_join("meet https://meet.google.com/abc-defg-hij")["kind"], "meet")

    def test_only_https_and_known_hosts(self):
        self.assertIsNone(find_join("http://teams.microsoft.com/l/meetup-join/x"))
        self.assertIsNone(find_join("https://evil.example/zoom.us/j/1"))

    def test_proton_meet_keeps_the_password(self):
        self.assertEqual(find_join("https://meet.proton.me/join/id-ABC123#pwd-s3cret"),
                         {"url": "https://meet.proton.me/join/id-ABC123#pwd-s3cret", "kind": "proton"})


CAL = {"id": "c", "editable": True, "defaultRemind": []}


class Notes(unittest.TestCase):
    def test_plain_text_keeps_lines_and_angles(self):
        self.assertEqual(plain_notes("use a < b\n\n\nok", html=False), "use a < b\n\nok")

    def test_html_invitation_keeps_the_zoom_link_and_drops_style(self):
        html = """<html><body><p>Join Zoom Meeting<br>
<a href="https://us02web.zoom.us/j/555?pwd=secret">click</a></p>
<p>Meeting ID: 555<br>Passcode: secret</p>
<style>p{color:red}</style></body></html>"""
        notes = plain_notes(html, html=True)
        self.assertIn("https://us02web.zoom.us/j/555?pwd=secret", notes)
        self.assertIn("Passcode: secret", notes)
        self.assertNotIn("color:red", notes)
        self.assertNotIn("<", notes)

    def test_outlook_angle_links_unwrap(self):
        raw = "Join &lt;https://rbcteams.webex.com/meet/abc&gt; or &lt;mailto:a@b.co&gt;"
        notes = plain_notes("<p>%s</p>" % raw, html=True)
        self.assertIn("https://rbcteams.webex.com/meet/abc", notes)
        self.assertIn("a@b.co", notes)
        self.assertNotIn("<", notes)

    def test_cap(self):
        notes = plain_notes("x" * 9000, html=False)
        self.assertTrue(notes.endswith("…"))
        self.assertLessEqual(len(notes), 8000)

    def test_google_keeps_the_description(self):
        e = {"id": "z", "summary": "Standup", "etag": "1", "status": "confirmed",
             "start": {"dateTime": "2026-10-16T15:00:00Z"}, "end": {"dateTime": "2026-10-16T15:30:00Z"},
             "description": "Join: https://acme.zoom.us/j/123?pwd=abc\nMeeting ID: 123\nPasscode: 999"}
        n = google.normalise("P", CAL, e)
        self.assertIn("Passcode: 999", n["notes"])
        self.assertEqual(n["join"]["kind"], "zoom")

    def test_graph_html_body_becomes_notes(self):
        html = '<p>Join <a href="https://us02web.zoom.us/j/555?pwd=secret">the meeting</a></p><p>Passcode: secret</p>'
        e = {"id": "z", "subject": "Call", "isOrganizer": False,
             "start": {"dateTime": "2026-10-16T15:00:00.0000000"},
             "end": {"dateTime": "2026-10-16T16:00:00.0000000"},
             "responseStatus": {"response": "accepted"},
             "body": {"contentType": "html", "content": html}}
        n = graph.normalise("W", CAL, e, "me@x.example")
        self.assertIn("https://us02web.zoom.us/j/555?pwd=secret", n["notes"])
        self.assertIn("Passcode: secret", n["notes"])
        self.assertEqual(n["join"]["kind"], "zoom")

    def test_graph_without_a_body_does_not_invent_empty_notes(self):
        e = {"id": "z", "subject": "Call", "isOrganizer": True,
             "start": {"dateTime": "2026-10-16T15:00:00.0000000"},
             "end": {"dateTime": "2026-10-16T16:00:00.0000000"},
             "responseStatus": {"response": "organizer"}}
        n = graph.normalise("W", CAL, e, "me@x.example")
        self.assertNotIn("notes", n)

    def test_a_later_delta_keeps_saved_notes(self):
        self.assertEqual(with_notes({"uid": "a", "title": "T"}, {"notes": "Passcode: 1"})["notes"], "Passcode: 1")
        self.assertEqual(with_notes({"uid": "a", "notes": "new"}, {"notes": "old"})["notes"], "new")
        self.assertEqual(with_notes({"uid": "a"}, None)["notes"], "")


class Instants(unittest.TestCase):
    def test_graph_seven_digit_fraction(self):
        self.assertEqual(utc_iso(parse_instant("2026-09-28T14:00:00.0000000", assume_utc=True)), "2026-09-28T14:00:00Z")

    def test_offset(self):
        self.assertEqual(utc_iso(parse_instant("2026-09-28T10:00:00-04:00")), "2026-09-28T14:00:00Z")

    def test_no_zone_refused(self):
        with self.assertRaises(ValueError):
            parse_instant("2026-09-28T10:00:00")


class Dedupe(unittest.TestCase):
    def test_keeps_the_editable_copy(self):
        cals = [{"account": "G", "id": "mirror", "name": "Mirror", "primary": False},
                {"account": "G", "id": "main", "name": "Main", "primary": True}]
        ev = {"title": "Standup", "start": "2026-09-28T13:30:00Z", "end": "2026-09-28T13:45:00Z", "allDay": False}
        out = dedupe([dict(ev, account="G", calendar="mirror", editable=False),
                      dict(ev, account="G", calendar="main", editable=True)], cals)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["calendar"], "main")
        self.assertEqual(out[0]["alsoIn"], ["G: Mirror"])

    def test_look_alikes_in_one_calendar_are_two_events(self):
        # Two "Focus" blocks at the same time in Work, and Family's copy of one.
        cals = [{"account": "R", "id": "work", "name": "Work", "primary": True},
                {"account": "R", "id": "family", "name": "Family", "primary": False}]
        ev = {"title": "Focus", "start": "2026-12-08T16:00:00Z", "end": "2026-12-08T17:00:00Z", "allDay": False,
              "account": "R", "editable": True}
        out = dedupe([dict(ev, calendar="work", uid="R/work/a"), dict(ev, calendar="work", uid="R/work/b"),
                      dict(ev, calendar="family", uid="R/family/c")], cals)
        self.assertEqual(sorted(e["uid"] for e in out), ["R/work/a", "R/work/b"])
        self.assertEqual(sorted(len(e["alsoIn"]) for e in out), [0, 1])   # Family's copy is one of theirs


class Files(unittest.TestCase):
    """What a reviewer asked for: nothing predictable is followed, truncated or waited on."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.victim = os.path.join(self.dir, "victim")
        with open(self.victim, "w") as f:
            f.write("keep me")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.dir)

    def test_write_ignores_a_planted_tmp_link(self):
        # The old code wrote <name>.tmp: a link planted there was followed and truncated.
        target = os.path.join(self.dir, "state.json")
        os.symlink(self.victim, target + ".tmp")
        files.write_private(target, {"a": 1})
        self.assertEqual(open(self.victim).read(), "keep me")
        self.assertEqual(files.read_json(target, None), {"a": 1})
        self.assertEqual(os.stat(target).st_mode & 0o777, 0o600)
        self.assertFalse([n for n in os.listdir(self.dir) if n.startswith(".state.json.")])

    def test_read_refuses_links_and_fifos(self):
        link = os.path.join(self.dir, "link.json")
        os.symlink(self.victim, link)
        with self.assertRaises(files.UnsafePath):
            files.read_json(link, None)
        fifo = os.path.join(self.dir, "fifo.json")
        os.mkfifo(fifo)
        with self.assertRaises(files.UnsafePath):   # refused at once, not waited on
            files.read_json(fifo, None)
        self.assertEqual(files.read_json(os.path.join(self.dir, "missing"), "d"), "d")

    def test_read_caps_size(self):
        big = os.path.join(self.dir, "big.json")
        with open(big, "w") as f:
            f.write("[" + "1," * 2000 + "1]")
        with self.assertRaises(files.UnsafePath):
            files.read_json(big, None, limit=1000)

    def test_lock_is_not_truncated_or_followed(self):
        lock = os.path.join(self.dir, "x.lock")
        with open(lock, "w") as f:
            f.write("data")
        files.open_lock(lock).close()
        self.assertEqual(open(lock).read(), "data")
        os.unlink(lock)
        os.symlink(self.victim, lock)
        with self.assertRaises(OSError):
            files.open_lock(lock)
        self.assertEqual(open(self.victim).read(), "keep me")
        os.unlink(lock)
        os.mkfifo(lock)
        with self.assertRaises(files.UnsafePath):
            files.open_lock(lock)

    def test_private_dir_refuses_a_link(self):
        real = os.path.join(self.dir, "real")
        os.mkdir(real)
        os.symlink(real, os.path.join(self.dir, "cache"))
        with self.assertRaises(files.UnsafePath):
            files.private_dir(os.path.join(self.dir, "cache"))
        open_dir = os.path.join(self.dir, "open")
        os.mkdir(open_dir, 0o755)
        files.private_dir(open_dir)
        self.assertEqual(os.stat(open_dir).st_mode & 0o777, 0o700)

    def test_reply_is_capped(self):
        self.assertEqual(files.reply_json(io.BytesIO(b'{"ok": true}')), {"ok": True})
        self.assertIsNone(files.reply_json(io.BytesIO(b"  ")))
        with self.assertRaises(files.ReplyTooLarge):
            files.reply_json(io.BytesIO(b"x" * 5000), limit=1000)

    def test_reply_has_a_deadline(self):
        class Trickle:
            def read(self, n):
                import time
                time.sleep(0.05)
                return b" "
        with self.assertRaises(files.ReplyTooLarge):
            files.read_reply(Trickle(), limit=10 ** 9, deadline=0.2)


class Keyring(unittest.TestCase):
    """What a sync says when the keyring won't hand over a sign-in. "signin" puts
    up the Sign in card, so it is only for a sign-in that really isn't there."""

    def sync(self, lookup, search=(0, "", "")):
        """The account's (status, error) with secret-tool answering (exit code,
        stdout, stderr) per command, or raising what it's given."""
        def secret_tool(args, **kw):
            self.assertLessEqual(kw["timeout"], 120)
            reply = {"lookup": lookup, "search": search}[args[1]]
            if isinstance(reply, Exception):
                raise reply
            return subprocess.CompletedProcess(args, *reply)

        account = {"name": "work", "provider": "caldav", "url": "https://example.test/u/", "user": "me"}
        with tempfile.TemporaryDirectory() as cache, mock.patch.object(sync, "CACHE", cache), \
                mock.patch.object(auth.subprocess, "run", side_effect=secret_tool):
            st = sync.sync_account(account, False, lambda *_: None)
        return st["status"], st["error"]

    def test_no_saved_sign_in_asks_for_one(self):
        self.assertEqual(self.sync((1, "", "")), ("signin", "no saved sign-in for 'work'"))

    def test_a_locked_keyring_is_not_a_lapsed_sign_in(self):
        # As gnome-keyring answers once its password window was closed.
        found = "[/1]\nlabel = Omarchy Calendar: work\nschema = org.freedesktop.Secret.Generic\n"
        self.assertEqual(self.sync((1, "", ""), (0, found, "secret-tool: Cannot get secret of a locked object\n")),
                         ("error", "the keyring is locked: unlock it and try again"))

    def test_a_keyring_that_fails_says_why(self):
        self.assertEqual(self.sync((1, "", "secret-tool: Cannot autolaunch D-Bus\n")),
                         ("error", "the keyring can't be read (secret-tool: Cannot autolaunch D-Bus)"))
        status, error = self.sync(subprocess.TimeoutExpired("secret-tool", 60))
        self.assertEqual(status, "error")
        self.assertIn("didn't answer", error)

    def test_a_missing_secret_tool_is_not_being_offline(self):
        self.assertEqual(self.sync(FileNotFoundError(2, "No such file or directory", "secret-tool")),
                         ("error", "the keyring can't be reached (secret-tool: No such file or directory)"))

    def test_an_unreadable_entry_asks_to_sign_in_again(self):
        for entry in ("not json", '"a string"'):
            status, error = self.sync((0, entry, ""))
            self.assertEqual(status, "signin")
            self.assertIn("can't be read", error)
            self.assertNotIn(entry, error)

    def test_signing_in_to_google_again_does_not_claim_the_client_secret_is_gone(self):
        account = {"name": "home", "provider": "google", "clientId": "c", "email": "me@example.com"}
        failed = subprocess.CompletedProcess([], 1, "", "secret-tool: Cannot autolaunch D-Bus\n")
        with mock.patch.object(auth, "load_accounts", return_value=[account]), \
                mock.patch.object(auth.subprocess, "run", return_value=failed):
            with self.assertRaisesRegex(auth.KeyringError, "Cannot autolaunch D-Bus"):
                auth.signin("home")


if __name__ == "__main__":
    unittest.main()
