#!/usr/bin/env bash
set -euo pipefail

# Build .dmg for macOS
# Usage: ./scripts/build-dmg.sh [version]

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${1:-0.1.0}"
VERSION="${VERSION#v}"
APP_NAME="vm-mod-server-updater"
OUT="$ROOT/dist"
APP_ROOT="$OUT/${APP_NAME}.app"

rm -rf "$APP_ROOT"
mkdir -p "$APP_ROOT/Contents/MacOS"
mkdir -p "$APP_ROOT/Contents/Resources"
mkdir -p "$APP_ROOT/Contents/opt/$APP_NAME"

# Copiar código Python
cp -a "$ROOT/src" "$APP_ROOT/Contents/opt/$APP_NAME/"
cp -a "$ROOT/pyproject.toml" "$ROOT/README.md" "$ROOT/DESIGN.md" "$ROOT/PRODUCT.md" "$ROOT/TODO.md" "$APP_ROOT/Contents/opt/$APP_NAME/"
for d in scripts companion-mod examples docs packaging; do
  [ -d "$ROOT/$d" ] && cp -a "$ROOT/$d" "$APP_ROOT/Contents/opt/$APP_NAME/$d"
done

# Wrapper shell para macOS
cat > "$APP_ROOT/Contents/MacOS/$APP_NAME" <<'EOF'
#!/bin/bash
cd "$(dirname "$0")/../../../opt/vm-mod-server-updater"
exec python3 -m vmms gui
EOF
chmod +x "$APP_ROOT/Contents/MacOS/$APP_NAME"

# Info.plist
cat > "$APP_ROOT/Contents/Info.plist" <<PLISTEOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key><string>VM Mod Server Updater</string>
    <key>CFBundleDisplayName</key><string>VM Mod Server Updater</string>
    <key>CFBundleIdentifier</key><string>dev.vm-mod-server-updater</string>
    <key>CFBundleVersion</key><string>VERSION_PLACEHOLDER</string>
    <key>CFBundleShortVersionString</key><string>VERSION_PLACEHOLDER</string>
    <key>CFBundleExecutable</key><string>vm-mod-server-updater</string>
    <key>CFBundleIconFile</key><string>logo.icns</string>
</dict>
</plist>
PLISTEOF
sed -i '' "s/VERSION_PLACEHOLDER/$VERSION/g" "$APP_ROOT/Contents/Info.plist"

# Criar .dmg
hdiutil create -volname "$APP_NAME" -srcfolder "$APP_ROOT" -ov -format UDZO "$OUT/${APP_NAME}-${VERSION}.dmg"
echo
echo "DMG: $OUT/${APP_NAME}-${VERSION}.dmg"
