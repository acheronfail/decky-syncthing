"""Read Syncthing's loopback API without exposing credentials to Steam."""

import http.client
import json
import ssl
import time
from contextlib import closing
from pathlib import Path
from urllib.parse import urlencode
from xml.parsers import expat


class ApiError(Exception):
    """A message safe to display in the panel."""


def gui_settings(path: Path):
    # Decky's bundled Python includes Expat but does not ship ElementTree.
    parser = expat.ParserCreate()
    settings = {}
    stack = []

    def start(tag, attrs):
        stack.append(tag)
        if stack == ["configuration", "gui"]:
            settings.update(attrs)

    def data(text):
        if len(stack) == 3 and stack[1] == "gui" and stack[2] in ("address", "apikey"):
            settings[stack[2]] = settings.get(stack[2], "") + text

    parser.StartElementHandler = start
    parser.EndElementHandler = lambda tag: stack.pop()
    parser.CharacterDataHandler = data
    with path.open("rb") as config:
        parser.ParseFile(config)
    return settings


class Syncthing:
    def __init__(self, profile: Path):
        self.profile = profile
        gui = gui_settings(profile / "config.xml")
        if gui.get("enabled") == "false" or not gui.get("apikey"):
            raise ApiError("Enable the local GUI in Syncthing Tray to see sync status.")
        self.key = gui["apikey"].strip()
        host, _, port = gui.get("address", "").strip().rpartition(":")
        # Never forward the API key to a remote host, HTTP proxy or redirect.
        if host in ("127.0.0.1", "localhost", "0.0.0.0", ""):
            self.host = "127.0.0.1"
        elif host in ("[::1]", "[::]"):
            self.host = "::1"
        else:
            raise ApiError("Sync status requires a local Syncthing GUI address.")
        self.port = int(port)
        self.tls = gui.get("tls") == "true"

    def _connect(self, timeout):
        if self.tls:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.check_hostname = False
            context.load_verify_locations(cafile=str(self.profile / "https-cert.pem"))
            return http.client.HTTPSConnection(self.host, self.port, timeout=timeout, context=context)
        return http.client.HTTPConnection(self.host, self.port, timeout=timeout)

    def _request(self, method, endpoint, **params):
        path = "/rest/" + endpoint
        if params:
            path += "?" + urlencode(params)
        self.conn.request(method, path, headers={"X-API-Key": self.key})
        with self.conn.getresponse() as response:
            body = response.read()
            if response.status != 200:
                raise ApiError(f"Syncthing returned HTTP {response.status}.")
            return json.loads(body) if body else None

    def scan(self):
        with closing(self._connect(timeout=60)) as self.conn:
            self._request("POST", "db/scan")

    def snapshot(self):
        with closing(self._connect(timeout=2)) as self.conn:
            connections = self._request("GET", "system/connections")
            totals = connections["total"]
            sample_time = time.monotonic()
            stats = self._request("GET", "stats/folder")
            folders = self._request("GET", "config/folders")
            names = {d["deviceID"]: d["name"] for d in self._request("GET", "config/devices")}
            return {
                "sampleTime": sample_time,
                "received": totals["inBytesTotal"],
                "sent": totals["outBytesTotal"],
                "folders": [
                    self._folder(f, stats.get(f["id"], {}), connections["connections"])
                    for f in folders
                ],
                "devices": [
                    self._device(key, names.get(key) or key[:7], connection, folders)
                    for key, connection in connections["connections"].items()
                ],
            }

    def _folder(self, folder, stats, peers):
        key = folder["id"]
        row = {"name": folder.get("label") or key}
        if folder["paused"]:
            return {**row, "state": "paused"}
        status = self._request("GET", "db/status", folder=key)
        state = status["state"]
        errors = status.get("pullErrors", 0)
        if state == "error" or errors:
            state = "error"
        elif state == "idle" and self._request("GET", "folder/errors", folder=key, perpage=1).get("errors"):
            state = "error"
        elif state == "idle":
            if status.get("receiveOnlyTotalItems"):
                state = "changed"
            elif status.get("needTotalItems") or status.get("needBytes") or status.get("needDeletes"):
                state = "pending"
            elif not any(d["deviceID"] in peers for d in folder["devices"]):
                state = "unshared"
            else:
                state = "current"
        last = stats.get("lastFile") or {}
        if last.get("filename") and last.get("at"):
            row["last"] = {
                "file": Path(last["filename"]).name,
                "at": last["at"],
                "deleted": bool(last.get("deleted")),
            }
        return {
            **row, "state": state, "errors": errors,
            "items": status["needTotalItems"], "bytes": status["needBytes"],
            "total": status["globalBytes"],
        }

    def _device(self, key, name, connection, folders):
        row = {"name": name, "connected": connection["connected"]}
        if connection.get("paused") or not row["connected"]:
            return {**row, "state": "paused" if connection.get("paused") else "offline"}

        # Aggregate completion hides paused and unaccepted shares. Check each share.
        shared = [f for f in folders if any(d["deviceID"] == key for d in f["devices"])]
        if not shared:
            return {**row, "state": "unshared"}
        remaining = total = items = 0
        state = "current"
        for folder in shared:
            if folder["paused"]:
                state = "paused"
                continue
            result = self._request("GET", "db/completion", device=key, folder=folder["id"])
            if result.get("remoteState") != "valid":
                state = result.get("remoteState") or "unknown"
                continue
            total += result["globalBytes"]
            remaining += result["needBytes"]
            items += result["needItems"] + result["needDeletes"]
            if state == "current" and (remaining or items or result["completion"] < 100):
                state = "pending"
        return {**row, "state": state, "items": items, "bytes": remaining, "total": total}
