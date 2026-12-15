from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

archive = Path("out/decky-syncthing.zip")
archive.parent.mkdir(exist_ok=True)
with ZipFile(archive, "w", compression=ZIP_DEFLATED) as bundle:
    for file in ("plugin.json", "package.json", "main.py", "dist/index.js"):
        bundle.write(file, f"{archive.stem}/{file}")
print(archive)
