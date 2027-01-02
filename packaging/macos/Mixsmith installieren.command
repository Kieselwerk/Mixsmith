#!/bin/bash
# Mixsmith – Installation für macOS (Doppelklick bzw. Rechtsklick → Öffnen)
# Legt ~/Applications/Mixsmith.app an; Programmdaten in ~/Library/Application Support/Mixsmith-App.
set -e
cd "$(dirname "$0")"
SRC="$(pwd)"
VER="$(sed -n 's/^APP_VERSION = "\(.*\)"/\1/p' app/audio_core.py | tr -d '\r')"
SUP="$HOME/Library/Application Support/Mixsmith-App"
APP="$HOME/Applications/Mixsmith.app"

say()  { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31m!! \033[0m %s\n' "$*"; osascript -e "display alert \"Mixsmith\" message \"$*\"" >/dev/null 2>&1 || true; exit 1; }

# Some packages exist for Macs with an Intel processor only up to Python 3.13; on Apple Silicon the newest Python is fine
if [ "$(uname -m)" = "x86_64" ]; then
  TRY="python3.13 python3.12 python3.11 python3.10"; CHECK="(3, 10) <= sys.version_info < (3, 14)"
  NEED="Auf Macs mit Intel-Prozessor braucht dieses Skript Python 3.10 bis 3.13 (von python.org). Einfacher geht es mit der DMG-Datei für Intel, sie braucht kein Python."
else
  TRY=""; CHECK="sys.version_info >= (3, 10)"
  NEED="Python 3.10 oder neuer fehlt. Bitte von python.org installieren (oder: brew install python) und das Skript erneut öffnen."
fi
PY=""
for n in $TRY python3; do
  for c in "/opt/homebrew/bin/$n" "/usr/local/bin/$n" "/Library/Frameworks/Python.framework/Versions/Current/bin/$n" "/Library/Frameworks/Python.framework/Versions/${n#python}/bin/$n" "$n"; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c "import sys; sys.exit(0 if $CHECK else 1)" 2>/dev/null; then PY="$c"; break 2; fi
  done
done
[ -n "$PY" ] || fail "$NEED"

KI=$(osascript -e 'button returned of (display dialog "KI-Stem-Trennung gleich mitinstallieren?\n\nSie ermöglicht Mixing nach Referenzsongs, das Zerlegen fertiger Songs, Stems extrahieren und die Stem-Balance (rund 0,3 GB Download). Später geht das auch im Programm unter Einstellungen." buttons {"Nein", "Ja"} default button "Ja" with title "Mixsmith '"$VER"'")' 2>/dev/null || echo "Nein")

say "Mixsmith $VER installieren (Python: $("$PY" -V))"
mkdir -p "$SUP"
cp -R "$SRC/app/"* "$SUP/"
# an environment from an earlier attempt with an unsuitable Python would fail again
if [ -x "$SUP/venv/bin/python" ] && ! "$SUP/venv/bin/python" -c "import sys; sys.exit(0 if $CHECK else 1)" 2>/dev/null; then rm -rf "$SUP/venv"; fi
[ -x "$SUP/venv/bin/python" ] || "$PY" -m venv "$SUP/venv"
"$SUP/venv/bin/python" -m pip install --upgrade pip >/dev/null
say "Pakete installieren (numpy, scipy, PySide6, …)"
"$SUP/venv/bin/python" -m pip install --prefer-binary --only-binary=numba,llvmlite -r "$SUP/requirements.txt" || fail "Die Pakete konnten nicht installiert werden. Besteht eine Internetverbindung? Danach das Skript erneut öffnen."
say "App anlegen: $APP"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$SRC/app/logo.icns" "$APP/Contents/Resources/AppIcon.icns"
cat > "$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Mixsmith</string>
  <key>CFBundleDisplayName</key><string>Mixsmith</string>
  <key>CFBundleIdentifier</key><string>de.mastern.mixsmith</string>
  <key>CFBundleVersion</key><string>$VER</string>
  <key>CFBundleShortVersionString</key><string>$VER</string>
  <key>CFBundleExecutable</key><string>Mixsmith</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
EOF
cat > "$APP/Contents/MacOS/Mixsmith" <<EOF
#!/bin/bash
export PATH="/opt/homebrew/bin:/usr/local/bin:\$PATH"
exec "$SUP/venv/bin/python" "$SUP/mixsmith.py" "\$@"
EOF
chmod +x "$APP/Contents/MacOS/Mixsmith"
xattr -dr com.apple.quarantine "$APP" >/dev/null 2>&1 || true
cat > "$SUP/uninstall.command" <<EOF
#!/bin/bash
# Entfernt das Programm. Eigene Profile und Einstellungen (~/Library/Application Support/Mixsmith) bleiben erhalten.
rm -rf "$APP" "$SUP" "$HOME/Library/Application Support/Mixsmith/ki"
echo "Mixsmith entfernt."
EOF
chmod +x "$SUP/uninstall.command"

# The AI part comes last: the program is complete without it, and its download is the part that can fail.
if [ "$KI" = "Ja" ]; then
  say "KI-Trennung laden"
  "$SUP/venv/bin/python" "$SUP/mixsmith.py" --install-ai || \
    osascript -e 'display alert "KI-Trennung nicht installiert" message "Die Installation der KI-Trennung ist fehlgeschlagen, die Meldung steht im Terminal. Mixsmith ist installiert und läuft auch ohne sie. Später geht es im Programm unter Einstellungen."' >/dev/null 2>&1 || true
fi

say "Fertig."
osascript -e 'display notification "Mixsmith liegt jetzt im Programme-Ordner." with title "Installation fertig"' >/dev/null 2>&1 || true
open -R "$APP"
