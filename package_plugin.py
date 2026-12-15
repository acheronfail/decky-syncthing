import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

archive = Path("out/decky-syncthing.zip")
# Keep the download URL stable while using a distinct Decky installation folder.
folder = json.loads(Path("package.json").read_text())["name"]
archive.parent.mkdir(exist_ok=True)
with ZipFile(archive, "w", compression=ZIP_DEFLATED) as bundle:
    for file in ("plugin.json", "package.json", "main.py", "py_modules/syncthing_api.py", "dist/index.js"):
        bundle.write(file, f"{folder}/{file}")
print(archive)
