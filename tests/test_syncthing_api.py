import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py_modules"))
from syncthing_api import ApiError, Syncthing


class SyncthingTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.profile = Path(temp.name)
        self.config = self.profile / "config.xml"
        self.config.write_text(
            '<configuration><gui enabled="true" tls="false"><address>127.0.0.1:8390</address>'
            '<apikey>test-secret</apikey></gui></configuration>'
        )
        self.api = Syncthing(self.profile)
        self.folder = {"id": "saves", "label": "Game saves", "paused": False,
                       "devices": [{"deviceID": "peer-id"}]}
        self.connection = {"connected": True}
        self.local = {"state": "idle", "globalBytes": 100, "needBytes": 0, "needTotalItems": 0}
        self.remote = {"remoteState": "valid", "globalBytes": 100, "needBytes": 0,
                       "needItems": 0, "needDeletes": 0, "completion": 100}
        self.results = {
            "config/folders": [self.folder],
            "config/devices": [{"deviceID": "peer-id", "name": "Desktop"}],
            "system/connections": {
                "connections": {"peer-id": self.connection},
                "total": {"inBytesTotal": 150, "outBytesTotal": 80},
            },
            "stats/folder": {"saves": {"lastFile": {"filename": "private/path/slot1.sav",
                                                    "at": "2026-01-01T10:11:12Z"}}},
            "db/status": self.local,
            "db/completion": self.remote,
            "folder/errors": {"errors": None},
        }

    def snapshot(self):
        def get(method, endpoint, **kwargs):
            self.assertEqual(method, "GET")
            return self.results[endpoint]

        with patch.object(self.api, "_request", side_effect=get):
            return self.api.snapshot()

    def test_current_local_with_remote_still_pending(self):
        self.remote.update(needBytes=6, needItems=1, completion=94)
        data = self.snapshot()
        self.assertEqual(data["folders"][0]["state"], "current")
        self.assertEqual(data["folders"][0]["last"]["file"], "slot1.sav")
        self.assertEqual(data["devices"][0], {
            "name": "Desktop", "state": "pending", "connected": True,
            "items": 1, "bytes": 6, "total": 100,
        })
        self.assertEqual((data["received"], data["sent"]), (150, 80))
        for private in ("private/path", "peer-id", "test-secret"):
            self.assertNotIn(private, json.dumps(data))

    def test_pending_deletes_prevent_all_clear(self):
        self.remote["needDeletes"] = 1
        self.local["needDeletes"] = 1
        data = self.snapshot()
        self.assertEqual(data["devices"][0]["state"], "pending")
        self.assertEqual(data["folders"][0]["state"], "pending")

    def test_unshared_folder_is_not_current(self):
        self.folder["devices"] = []
        self.assertEqual(self.snapshot()["folders"][0]["state"], "unshared")

    def test_disconnected_or_paused_never_uses_cached_completion(self):
        del self.results["db/completion"]
        self.connection["connected"] = False
        self.assertEqual(self.snapshot()["devices"][0]["state"], "offline")
        self.connection["connected"] = True
        self.folder["paused"] = True
        del self.results["db/status"]
        data = self.snapshot()
        self.assertEqual(data["folders"][0]["state"], "paused")
        self.assertEqual(data["devices"][0]["state"], "paused")

    def test_unconfirmed_shares_and_local_errors(self):
        for state in ("unknown", "paused", "notSharing"):
            self.remote["remoteState"] = state
            self.assertEqual(self.snapshot()["devices"][0]["state"], state)
        self.results["folder/errors"]["errors"] = [{"path": "private/path"}]
        self.assertEqual(self.snapshot()["folders"][0]["state"], "error")
        self.local.update(state="syncing", pullErrors=2)
        self.assertEqual(self.snapshot()["folders"][0]["errors"], 2)

    def test_scan_uses_only_the_configured_loopback_api(self):
        with patch("http.client.HTTPConnection") as connect:
            response = connect.return_value.getresponse.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = b""
            self.api.scan()
            connect.assert_called_once_with("127.0.0.1", 8390, timeout=60)
            connect.return_value.request.assert_called_once_with(
                "POST", "/rest/db/scan", headers={"X-API-Key": "test-secret"}
            )
            response.status = 302
            with self.assertRaises(ApiError):
                self.api.scan()
            self.assertEqual(connect.return_value.request.call_count, 2)

    def test_rejects_nonlocal_and_disabled_api(self):
        original = self.config.read_text()
        for config in (original.replace("127.0.0.1", "example.com"),
                       original.replace('enabled="true"', 'enabled="false"')):
            self.config.write_text(config)
            with self.assertRaises(ApiError):
                Syncthing(self.profile)
