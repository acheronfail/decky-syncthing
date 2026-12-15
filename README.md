# Syncthing Tray for Decky

Run Syncthing in Steam Deck Game Mode with one switch in Decky Loader.

The plugin uses the Syncthing executable bundled with the Syncthing Tray Flatpak. It shares Tray’s device ID, folders, settings and database. You can keep managing them in Desktop Mode.

- Check folder progress on the Deck and see whether paired devices have caught up.
- See transfer speeds, remaining items and bytes, and the last file received or deleted.
- Rescan folders after saving a game to pick up changes immediately.

## Install

Set up [Decky Loader](https://decky.xyz/) and [Syncthing Tray](https://flathub.org/apps/io.github.martchus.syncthingtray) on the Deck first. Open Tray in Desktop Mode and check that your folders sync.

**Upgrading from this project's v0.1.0?** Remove **Syncthing** by **acheronfail** in Decky first. The store update for that name belongs to another plugin. Leave the Syncthing Tray Flatpak installed.

1. Save [decky-syncthing.zip](https://github.com/acheronfail/decky-syncthing/releases/latest/download/decky-syncthing.zip) to the Deck’s Downloads folder. Leave it zipped.
2. In Game Mode, press **…** and open **Decky → Settings → General**. Enable **Developer mode**.
3. Open **Developer → Install Plugin from ZIP File → Browse**. Choose `Downloads/decky-syncthing.zip` and confirm.
4. Open **Decky → Syncthing Tray** and turn on **Run in Game Mode**.

The switch starts off. Decky remembers your choice and starts Syncthing when you return to Game Mode. Switching it off or leaving Game Mode stops the plugin’s process. Tray’s desktop autostart stays as you configured it.

## Before you put the Deck to sleep

Close the game so it finishes writing your save. Choose **Rescan folders** and wait for both the folder and the destination device to show **Up to date**. A completed scan only means Syncthing has checked the Deck for changes. An offline device can still be missing your save.

The panel refreshes every five seconds while open. Transfer speeds appear after two readings. Closing the panel stops polling and leaves Syncthing running.

## Build

Install `just`, Node.js with npm and Python 3.11+ on your computer. The first build installs the locked npm dependencies.

| Command | Action |
| --- | --- |
| `just build` | Check the code and create the installable ZIP |
| `just send deck@steamdeck.lan` | Build and copy the ZIP to your Deck’s Downloads folder over SSH |
| `just check` | Run TypeScript checks and Python tests |
| `just watch` | Rebuild the frontend on changes |
| `just logs deck@steamdeck.lan` | Read recent Game Mode service logs over SSH |

## Releases

Push a new tag such as `v1.2.3` to publish a release. GitHub Actions tests the plugin, sets the packaged version from the tag and attaches `decky-syncthing.zip` to the [release](https://github.com/acheronfail/decky-syncthing/releases). Tags such as `v1.2.3-rc.1` publish prereleases.

## Troubleshooting

If sync details are unavailable, check that Syncthing’s local GUI is enabled. The plugin reads its API key from the Flatpak profile and connects only over loopback. Open Syncthing Tray in Desktop Mode to investigate folder errors.

If startup fails, quit any running copy of Tray and check `just logs`. The plugin requires the default Syncthing Tray profile at `~/.var/app/io.github.martchus.syncthingtray/.local/state/syncthing/`. It checks for the existing config, certificate and key before starting.
