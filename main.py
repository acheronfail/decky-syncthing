import asyncio
import http.client
import os
import subprocess
from pathlib import Path
from xml.parsers import expat

import decky
from syncthing_api import ApiError, Syncthing

APP = "io.github.martchus.syncthingtray"
SESSION = "gamescope-session.target"
UNIT = "decky-syncthing-tray.service"
PROFILE = Path.home() / ".var/app" / APP / ".local/state/syncthing"


def run(*args: str) -> str:
    # Decky runs outside the graphical session and bundles its own shared libraries.
    runtime = f"/run/user/{os.getuid()}"
    env = {
        "HOME": str(Path.home()),
        "PATH": "/usr/bin:/bin",
        "XDG_RUNTIME_DIR": runtime,
        "DBUS_SESSION_BUS_ADDRESS": f"unix:path={runtime}/bus",
    }
    result = subprocess.run(
        args, env=env, capture_output=True, text=True, timeout=15, check=True
    )
    return result.stdout.strip()


def active(unit: str) -> bool:
    return run("systemctl", "--user", "show", "-p", "ActiveState", "--value", unit) in (
        "active", "activating", "reloading"
    )


def start() -> None:
    if not active(SESSION):
        raise RuntimeError("Switch to Game Mode to start Syncthing.")
    if active(UNIT):
        return
    if not all((PROFILE / name).is_file() for name in ("config.xml", "cert.pem", "key.pem")):
        raise RuntimeError("Set up Syncthing Tray from Discover in Desktop Mode first.")
    try:
        run("flatpak", "info", APP)
    except subprocess.CalledProcessError:
        raise RuntimeError("Install Syncthing Tray from Discover first.") from None
    if APP in run("flatpak", "ps", "--columns=application").splitlines():
        raise RuntimeError("Syncthing Tray is already open. Quit it first.")

    # Only this transient unit belongs to Decky. Plasma starts Tray separately.
    run(
        "systemd-run", "--user", "--collect", "--service-type=exec", f"--unit={UNIT}",
        f"--property=PartOf={SESSION}", f"--property=After={SESSION}",
        f"--property=Requisite={SESSION}",
        "/usr/bin/flatpak", "run", "--die-with-parent", "--command=syncthing", APP,
        "serve", "--no-browser", f"--home={PROFILE}",
    )


def stop() -> None:
    if active(UNIT):
        run("systemctl", "--user", "stop", UNIT)


class Plugin:
    def __init__(self):
        self.enabled = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "game-mode-enabled"
        self.lock = asyncio.Lock()
        self.error = None
        self.scanning = False

    async def _status(self):
        running = await asyncio.to_thread(active, UNIT)
        return {"enabled": self.enabled.exists(), "running": running, "error": self.error}

    async def get_status(self):
        async with self.lock:
            status = await self._status()
        if status["running"]:
            try:
                status["sync"] = await asyncio.to_thread(lambda: Syncthing(PROFILE).snapshot())
            except ApiError as error:
                status["syncError"] = str(error)
            except (OSError, http.client.HTTPException, expat.ExpatError, ValueError, KeyError, TypeError):
                status["syncError"] = "Waiting for Syncthing’s local API…"
        return status

    async def rescan(self):
        if self.scanning:
            return "A scan is already in progress."
        self.scanning = True
        try:
            if not await asyncio.to_thread(active, UNIT):
                return "Start Syncthing before scanning."
            await asyncio.to_thread(lambda: Syncthing(PROFILE).scan())
            return None
        except TimeoutError:
            return "The scan may still be running."
        except (ApiError, OSError, http.client.HTTPException, expat.ExpatError, ValueError):
            return "Rescan failed. Check Syncthing Tray for folder errors."
        finally:
            self.scanning = False

    async def _apply(self, enabled: bool):
        self.error = None
        try:
            if enabled:
                self.enabled.parent.mkdir(parents=True, exist_ok=True)
                await asyncio.to_thread(start)
                # systemd reports exec success before Flatpak launches Syncthing.
                await asyncio.sleep(1)
                if not await asyncio.to_thread(active, UNIT):
                    raise RuntimeError("Syncthing exited during startup. Check the service log.")
                self.enabled.touch()
            else:
                await asyncio.to_thread(stop)
                self.enabled.unlink(missing_ok=True)
        except RuntimeError as error:
            self.error = str(error)
        except (OSError, subprocess.SubprocessError) as error:
            decky.logger.error("Syncthing control failed: %s %s", error, getattr(error, "stderr", ""))
            self.error = "Could not control Syncthing. Check the Decky plugin log."
        return await self._status()

    async def set_enabled(self, enabled: bool):
        if not isinstance(enabled, bool):
            raise TypeError("Expected a boolean")
        async with self.lock:
            return await self._apply(enabled)

    async def restore(self):
        # Called when Steam loads the plugin, including on return from Desktop Mode.
        async with self.lock:
            if self.enabled.exists() and await asyncio.to_thread(active, SESSION):
                await self._apply(True)

    async def _unload(self):
        async with self.lock:
            await asyncio.to_thread(stop)

    async def _uninstall(self):
        self.enabled.unlink(missing_ok=True)
