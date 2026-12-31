"""CLI tests for scripts/calendar-ctl: conflict resync, --etag on delete, and offline errors.

    python3 -B -m unittest discover -s tests -p '*_test.py'
"""
import errno
import http.client
import importlib.machinery
import importlib.util
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CTL = os.path.join(ROOT, "scripts", "calendar-ctl")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from omcal import files  # noqa: E402


def load_ctl():
    loader = importlib.machinery.SourceFileLoader("calendar_ctl_mod", CTL)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class ConflictHandling(unittest.TestCase):
    def test_refused_write_triggers_sync_before_exiting(self):
        from omcal import auth, edit, sync
        mod = load_ctl()
        for err in (auth.Conflict(auth.CONFLICT_MSG),
                    auth.HttpError("caldav.example.com", 404, "Not Found")):
            with mock.patch.object(edit, "update", side_effect=err), \
                    mock.patch.object(sync, "main") as run_sync, \
                    mock.patch.object(mod, "die", side_effect=SystemExit(1)) as died:
                with self.assertRaises(SystemExit):
                    mod.run(["calendar-ctl", "update", "work/c/e1", "--title", "X", "--etag", '"1"'])
            run_sync.assert_called_once_with(["sync", "--quiet"])
            died.assert_called_once_with(str(err))

    def test_delete_accepts_etag_and_series(self):
        from omcal import edit, sync
        mod = load_ctl()
        with mock.patch.object(edit, "delete") as delete, mock.patch.object(sync, "main"), \
                mock.patch("builtins.print"):
            mod.main(["calendar-ctl", "delete", "work/c/e1", "--series", "--etag", '"v1"'])
        delete.assert_called_once_with("work/c/e1", series=True, etag='"v1"')


class OfflineErrors(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.env = dict(os.environ,
                        XDG_CONFIG_HOME=os.path.join(self.dir, "config"),
                        XDG_CACHE_HOME=os.path.join(self.dir, "cache"),
                        XDG_STATE_HOME=os.path.join(self.dir, "state"),
                        XDG_RUNTIME_DIR=os.path.join(self.dir, "run"))
        os.makedirs(self.env["XDG_RUNTIME_DIR"], mode=0o700)
        # Stub secret-tool so the test never touches the user's keyring.
        stub = os.path.join(self.dir, "bin")
        os.makedirs(stub)
        tool = os.path.join(stub, "secret-tool")
        with open(tool, "w") as f:
            f.write('#!/bin/sh\necho \'{"password":"pw"}\'\n')
        os.chmod(tool, 0o755)
        self.env["PATH"] = stub + ":" + self.env.get("PATH", "")

        # Find an unused local port so the connection is refused immediately.
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        self.port = s.getsockname()[1]
        s.close()
        self.url = "http://127.0.0.1:%d/u/" % self.port

        cfg = os.path.join(self.env["XDG_CONFIG_HOME"], "blacksheep.calendar")
        cache = os.path.join(self.env["XDG_CACHE_HOME"], "blacksheep.calendar")
        os.makedirs(cfg, mode=0o700)
        os.makedirs(cache, mode=0o700)
        with open(os.path.join(cfg, "accounts.json"), "w") as f:
            json.dump([{"name": "work", "provider": "caldav", "url": self.url, "user": "me", "email": ""}], f)
        with open(os.path.join(cache, "state-work.json"), "w") as f:
            json.dump({
                "scheduling": False,
                "calendars": {"c": {"id": "c", "href": self.url + "c/", "name": "C", "editable": True}},
                "events": {
                    "work/c/e1": {
                        "uid": "work/c/e1", "account": "work", "calendar": "c",
                        "title": "Standup", "allDay": False,
                        "start": "2026-12-10T16:00:00Z", "end": "2026-12-10T17:00:00Z",
                        "editable": True, "organizer": True, "etag": '"1"',
                        "href": self.url + "c/e1.ics", "recurrenceId": None,
                        "recurring": False, "seriesId": None, "status": "confirmed",
                    }
                },
            }, f)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def run_ctl(self, *args):
        return subprocess.run([CTL] + list(args), env=self.env, capture_output=True, text=True)

    def test_offline_writes_print_one_plain_line_never_a_traceback(self):
        for args in (
            ("create", "work/c", "--title", "Hi", "--start", "2026-12-10 10:00"),
            ("update", "work/c/e1", "--title", "Renamed"),
            ("delete", "work/c/e1"),
        ):
            p = self.run_ctl(*args)
            self.assertEqual(p.returncode, 1, args)
            self.assertNotIn("Traceback", p.stderr, args)
            lines = p.stderr.strip().splitlines()
            self.assertEqual(len(lines), 1, p.stderr)
            self.assertIn("can't reach work", lines[0].lower())
            self.assertIn("online", lines[0].lower())

    def test_a_reply_that_breaks_off_prints_one_plain_line(self):
        for reply in (b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n20\r\nBEGIN:VCALENDAR\r\n",
                      b"NOT HTTP\r\n\r\n", b""):
            with socket.create_server(("127.0.0.1", self.port)) as srv:
                def answer():
                    conn, _ = srv.accept()
                    conn.recv(65536)
                    conn.sendall(reply)
                    conn.close()
                server = threading.Thread(target=answer, daemon=True)
                server.start()
                p = self.run_ctl("update", "work/c/e1", "--title", "Renamed")
                server.join(5)
            self.assertEqual(p.stderr, "calendar-ctl: can't reach work; try again when you're online\n", reply)

    def test_what_each_failure_says(self):
        mod = load_ctl()
        update = ["calendar-ctl", "update", "work/c/e1"]
        offline = "can't reach work; try again when you're online"
        for err in (urllib.error.URLError("down"), TimeoutError("timed out"), ConnectionResetError("reset"),
                    http.client.IncompleteRead(b"")):
            self.assertEqual(mod.failure(update, err), offline)
        self.assertEqual(mod.failure(update, files.ReplyTooLarge("took longer than 90 s")),
                         "can't reach work (took longer than 90 s); try again")
        cert = ssl.SSLCertVerificationError(1, "certificate verify failed")
        cert.verify_message = "certificate has expired"
        self.assertEqual(mod.failure(update, urllib.error.URLError(cert)),
                         "can't trust the certificate of work (certificate has expired)")
        # Moving to another account: either one may be the one that's down.
        self.assertEqual(mod.failure(update + ["--calendar", "home/c2"], TimeoutError()),
                         "can't reach the server; try again when you're online")
        self.assertEqual(mod.failure(update + ["--calendar", "work/c2"], TimeoutError()), offline)
        # This computer's own trouble isn't blamed on the network.
        for err in (files.UnsafePath("/tmp/x is a symlink"), OSError(errno.ENOSPC, "No space left on device"),
                    OSError(errno.EIO, "Input/output error"), BrokenPipeError(errno.EPIPE, "Broken pipe")):
            self.assertEqual(mod.failure(update, err), str(err))


if __name__ == "__main__":
    unittest.main()
