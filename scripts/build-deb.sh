#!/usr/bin/env bash
set -euo pipefail

# Builds a real .deb package (Ubuntu/Debian).
# Usage: ./scripts/build-deb.sh [version]

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${1:-0.1.0}"
# Remover prefixo 'v' se presente (tags v0.1.0 -> 0.1.0)
VERSION="${VERSION#v}"
PKG_NAME="vm-mod-server-updater"
ARCH="amd64"
OUT="$ROOT/dist"
STAGE="$OUT/${PKG_NAME}_${VERSION}_${ARCH}"
PKGROOT="$STAGE/root"

rm -rf "$STAGE"
mkdir -p "$PKGROOT/DEBIAN" "$PKGROOT/opt/$PKG_NAME" "$PKGROOT/usr/bin" "$PKGROOT/usr/share/applications" "$PKGROOT/usr/share/doc/$PKG_NAME" "$OUT"

# control
sed "s/^Version: .*/Version: ${VERSION}/" "$ROOT/packaging/debian/DEBIAN/control" > "$PKGROOT/DEBIAN/control"
cp "$ROOT/packaging/debian/DEBIAN/postinst" "$PKGROOT/DEBIAN/postinst"
chmod 755 "$PKGROOT/DEBIAN/postinst"

# app payload
cp -a "$ROOT/src" "$PKGROOT/opt/$PKG_NAME/src"
cp -a "$ROOT/pyproject.toml" "$ROOT/README.md" "$ROOT/DESIGN.md" "$ROOT/PRODUCT.md" "$ROOT/TODO.md" "$PKGROOT/opt/$PKG_NAME/"
for d in scripts companion-mod examples docs packaging; do
  [ -d "$ROOT/$d" ] && cp -a "$ROOT/$d" "$PKGROOT/opt/$PKG_NAME/$d"
done

# launcher + desktop
install -m 755 "$ROOT/packaging/debian/usr/bin/vm-mod-server-updater" "$PKGROOT/usr/bin/vm-mod-server-updater"
install -m 644 "$ROOT/packaging/debian/usr/share/applications/vm-mod-server-updater.desktop" "$PKGROOT/usr/share/applications/vm-mod-server-updater.desktop"
install -m 644 "$ROOT/README.md" "$PKGROOT/usr/share/doc/$PKG_NAME/README.md"

# clean pycache
find "$PKGROOT/opt/$PKG_NAME" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
find "$PKGROOT/opt/$PKG_NAME" -type f -name '*.pyc' -delete 2>/dev/null || true

dpkg-deb --build --root-owner-group "$PKGROOT" "$OUT/${PKG_NAME}_${VERSION}_${ARCH}.deb"
echo
echo "DEB: $OUT/${PKG_NAME}_${VERSION}_${ARCH}.deb"
