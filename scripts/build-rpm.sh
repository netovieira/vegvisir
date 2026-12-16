#!/usr/bin/env bash
set -euo pipefail

# Build .rpm para RHEL/Fedora/openSUSE
# Usage: ./scripts/build-rpm.sh [version]

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${1:-0.1.0}"
VERSION="${VERSION#v}"
PKG_NAME="vm-mod-server-updater"
OUT="$ROOT/dist"

mkdir -p "$OUT"

# Criar source tarball
TARBALL="$OUT/${PKG_NAME}-${VERSION}.tar.gz"
tar --exclude-vcs \
    --exclude='__pycache__' --exclude='*.pyc' --exclude='.pytest_cache' \
    --exclude='dist' --exclude='build' \
    -czf "$TARBALL" \
    --transform "s,^\.,${PKG_NAME}-${VERSION}," \
    -C . \
    src docs examples scripts companion-mod packaging PRODUCT.md DESIGN.md README.md pyproject.toml publi.sh TODO.md .github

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
