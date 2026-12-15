import asyncio
import logging
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.modules["decky"] = types.SimpleNamespace(logger=logging, DECKY_PLUGIN_SETTINGS_DIR="")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py_modules"))
import main


class PluginTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        self.profile = home / "syncthing"
        self.profile.mkdir()
        for file in ("config.xml", "cert.pem", "key.pem"):
            (self.profile / file).touch()
        self.enterContext(patch.object(main, "PROFILE", self.profile))
        self.enterContext(patch.object(main.decky, "DECKY_PLUGIN_SETTINGS_DIR", str(home)))
        self.enterContext(patch.object(main, "run", side_effect=self.run_command))
        self.enterContext(patch.object(asyncio, "sleep"))
        self.plugin = main.Plugin()
        self.game_mode = True
        self.tray_open = False
        self.running = False
        self.early_exit = False
        self.starts = []
        self.stops = []

    def run_command(self, *args):
        if args[:3] == ("systemctl", "--user", "show"):
            active = {main.SESSION: self.game_mode, main.UNIT: self.running}
            return "active" if active[args[-1]] else "inactive"
        if args == ("flatpak", "info", main.APP):
            return "Syncthing Tray"
        if args == ("flatpak", "ps", "--columns=application"):
            return main.APP if self.tray_open else ""
        if args[0] == "systemd-run":
            self.starts.append(args)
            self.running = not self.early_exit
            return ""
        if args[:3] == ("systemctl", "--user", "stop"):
            self.stops.append(args[-1])
            self.running = False
            return ""
        self.fail(f"Unexpected command: {args}")

    async def test_toggle_and_session_restore(self):
        await self.plugin.restore()
        self.assertEqual(self.starts, [])
        result = await self.plugin.set_enabled(True)
        self.assertEqual(result, {"enabled": True, "running": True, "error": None})
        command, = self.starts
        self.assertIn("--user", command)
        self.assertIn(f"--property=PartOf={main.SESSION}", command)
        self.assertIn(f"--property=Requisite={main.SESSION}", command)
        self.assertEqual(command[-5:], (
            "--command=syncthing", main.APP, "serve", "--no-browser", f"--home={self.profile}"
        ))
        await self.plugin.restore()
        self.assertEqual(len(self.starts), 1)
        await self.plugin._unload()
        self.assertFalse(self.running)
        plugin = main.Plugin()
        self.game_mode = False
        await plugin.restore()
        self.assertFalse(self.running)
        self.game_mode = True
        await plugin.restore()
        self.assertTrue(self.running)
        await plugin.set_enabled(False)
        await plugin.restore()
        self.assertFalse(self.running)
        self.assertEqual(self.stops, [main.UNIT, main.UNIT])

    async def test_leaves_desktop_session_and_tray_alone(self):
        self.game_mode = False
        self.assertIn("Game Mode", (await self.plugin.set_enabled(True))["error"])
        self.game_mode = True
        self.tray_open = True
        self.assertIn("already open", (await self.plugin.set_enabled(True))["error"])
        await self.plugin.set_enabled(False)
        self.assertEqual(self.starts, [])
        self.assertEqual(self.stops, [])

    async def test_missing_key_never_generates_a_new_identity(self):
        (self.profile / "key.pem").unlink()
        result = await self.plugin.set_enabled(True)
        self.assertIn("Set up", result["error"])
        self.assertFalse(result["enabled"])
        self.assertEqual(self.starts, [])

    async def test_failed_launch_is_not_saved(self):
        self.early_exit = True
        result = await self.plugin.set_enabled(True)
        self.assertIn("exited", result["error"])
        self.assertFalse(result["enabled"])
        self.assertFalse(result["running"])

    async def test_overlapping_calls_and_uninstall(self):
        await asyncio.gather(self.plugin.set_enabled(True), self.plugin.set_enabled(False))
        self.assertFalse(self.running)
        await self.plugin.set_enabled(True)
        await self.plugin._unload()
        await self.plugin._uninstall()
        await self.plugin.restore()
        self.assertFalse(self.running)

    async def test_off_skips_api_and_rejects_scan(self):
        with patch.object(main, "Syncthing") as api:
            self.assertNotIn("sync", await self.plugin.get_status())
            self.assertIn("Start Syncthing", await self.plugin.rescan())
            api.assert_not_called()

    async def test_service_stays_controllable_when_api_unavailable(self):
        self.running = True
        with patch.object(main, "Syncthing", side_effect=ConnectionRefusedError):
            status = await self.plugin.get_status()
            self.assertIn("syncError", status)
            self.assertTrue(status["running"])
            self.assertIn("failed", await self.plugin.rescan())
        self.assertFalse((await self.plugin.set_enabled(False))["running"])
