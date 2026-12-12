"""CLI tests for scripts/calendar-ctl: conflict resync and --etag on delete.

    python3 -B -m unittest discover -s tests -p '*_test.py'
"""
import importlib.machinery
import importlib.util
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CTL = os.path.join(ROOT, "scripts", "calendar-ctl")
sys.path.insert(0, os.path.join(ROOT, "scripts"))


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


if __name__ == "__main__":
    unittest.main()
