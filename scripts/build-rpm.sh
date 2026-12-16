#!/usr/bin/env bash
set -euo pipefail

# Build .rpm para RHEL/Fedora/openSUSE
# Usage: ./scripts/build-rpm.sh [version]

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${1:-0.1.0}"
VERSION="${VERSION#v}"
PKG_NAME="vm-mod-server-updater"
OUT="$ROOT/dist"
STAGING="$OUT/staging"

mkdir -p "$OUT"
rm -rf "$STAGING"
mkdir -p "$STAGING/${PKG_NAME}-${VERSION}"

# Copiar arquivos para staging com estrutura correta
cp -a "$ROOT/src" "$STAGING/${PKG_NAME}-${VERSION}/"
cp -a "$ROOT/pyproject.toml" "$ROOT/README.md" "$ROOT/DESIGN.md" "$ROOT/PRODUCT.md" "$ROOT/TODO.md" "$STAGING/${PKG_NAME}-${VERSION}/"
for d in scripts companion-mod examples docs packaging; do
  [ -d "$ROOT/$d" ] && cp -a "$ROOT/$d" "$STAGING/${PKG_NAME}-${VERSION}/$d"
done

# Limpar pycache
find "$STAGING" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
find "$STAGING" -type f -name '*.pyc' -delete 2>/dev/null || true

# Criar source tarball
TARBALL="$OUT/${PKG_NAME}-${VERSION}.tar.gz"
tar -czf "$TARBALL" -C "$STAGING" "${PKG_NAME}-${VERSION}"

# Preparar rpmbuild
rm -rf ~/rpmbuild
mkdir -p ~/rpmbuild/{SOURCES,SPECS,BUILD,RPMS,SRPMS}
cp "$TARBALL" ~/rpmbuild/SOURCES/
cp "$ROOT/packaging/rpm/SPECS/vm-mod-server-updater.spec" ~/rpmbuild/SPECS/

# Atualizar versão no spec
sed -i "s/^Version:.*/Version:        $VERSION/" ~/rpmbuild/SPECS/vm-mod-server-updater.spec

# Build
rpmbuild -ba ~/rpmbuild/SPECS/vm-mod-server-updater.spec

# Encontrar o RPM gerado
RPM=$(find ~/rpmbuild/RPMS -name "*.rpm" | head -1)
if [ -z "$RPM" ]; then
  echo "ERRO: nenhum RPM gerado" >&2
  exit 1
fi

# Copiar para dist/
cp "$RPM" "$OUT/"
echo
echo "RPM: $OUT/$(basename "$RPM")"
