#!/bin/bash
# Installerar det appen behöver och skapar /Applications/Bilduppladdare.app.
# Kör igen om sajtmappen flyttas.
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON="$DIR/.venv/bin/python"
APP="/Applications/Bilduppladdare.app"

[ -x "$PYTHON" ] || python3.13 -m venv "$DIR/.venv"
"$PYTHON" -m pip install --quiet -r "$DIR/requirements.txt"

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$DIR/ikon.icns" "$APP/Contents/Resources/ikon.icns"

cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key><string>Bilduppladdare</string>
    <key>CFBundleIdentifier</key><string>local.bilduppladdare.start</string>
    <key>CFBundleVersion</key><string>0.1</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleExecutable</key><string>Bilduppladdare</string>
    <key>CFBundleIconFile</key><string>ikon</string>
    <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
PLIST

cat > "$APP/Contents/MacOS/Bilduppladdare" <<SCRIPT
#!/bin/bash
exec "$PYTHON" -B "$DIR/gui.py"
SCRIPT
chmod +x "$APP/Contents/MacOS/Bilduppladdare"
touch "$APP"

echo "Klart: $APP"
echo "Starta den från Spotlight eller Program-mappen. Dra den gärna till Dock."
