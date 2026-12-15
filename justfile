default:
    @just --list

# Install the locked frontend dependencies
deps:
    npm ci --ignore-scripts --no-audit --no-fund

# Check frontend types and run backend tests
check: _ready
    npm run check
    python3 -m unittest discover -s tests -v

# Build an installable Decky ZIP
build: check
    npm run build
    python3 package_plugin.py

# Rebuild the frontend as you edit
watch: _ready
    npm run watch

# Copy the ZIP to the Deck's Downloads folder for installation
send deck="deck@steamdeck.lan": build
    scp out/decky-syncthing.zip {{quote(deck)}}:Downloads/

# Show Syncthing's recent Game Mode logs
logs deck="deck@steamdeck.lan":
    ssh {{quote(deck)}} journalctl --user -u decky-syncthing-tray.service -n 60 --no-pager

_ready:
    @if [ ! -f node_modules/.package-lock.json ] || [ package-lock.json -nt node_modules/.package-lock.json ]; then just deps; fi
