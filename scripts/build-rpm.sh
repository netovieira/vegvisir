#!/usr/bin/env bash
set -euo pipefail

# Build .rpm para RHEL/Fedora/openSUSE usando fpm (Effing Package Management)
# Nao usa rpmbuild, nem spec file, nem debuginfo.
# Usage: ./scripts/build-rpm.sh [version]

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${1:-0.1.0}"
VERSION="${VERSION#v}"
PKG_NAME="vm-mod-server-updater"
OUT="$ROOT/dist"
STAGING="$OUT/rpm-staging"

# Garantir que fpm esteja disponível
if ! command -v fpm >/dev/null 2>&1; then
  if command -v gem >/dev/null 2>&1; then
    gem install fpm --no-document --quiet 2>/dev/null || true
  fi
  if ! command -v fpm >/dev/null 2>&1; then
    echo "ERRO: fpm nao encontrado. Instale com: gem install fpm" >&2
    exit 1
  fi
fi

mkdir -p "$OUT"
rm -rf "$STAGING"
mkdir -p "$STAGING"

# Estrutura de instalacao: /opt/<pkg>, /usr/bin, /usr/share/applications, /usr/share/doc
mkdir -p "$STAGING/opt/$PKG_NAME"
mkdir -p "$STAGING/usr/bin"
mkdir -p "$STAGING/usr/share/applications"
mkdir -p "$STAGING/usr/share/doc/$PKG_NAME"

# Copiar arquivo do jogo/mods
cp -a "$ROOT/src" "$STAGING/opt/$PKG_NAME/"
cp -a "$ROOT/pyproject.toml" "$ROOT/README.md" "$ROOT/DESIGN.md" "$ROOT/PRODUCT.md" "$ROOT/TODO.md" "$STAGING/opt/$PKG_NAME/"
for d in scripts companion-mod examples docs packaging; do
  [ -d "$ROOT/$d" ] && cp -a "$ROOT/$d" "$STAGING/opt/$PKG_NAME/$d"
done

# Copiar binario do launcher e desktop entry
install -m 755 "$ROOT/packaging/debian/usr/bin/vm-mod-server-updater" "$STAGING/usr/bin/"
install -m 644 "$ROOT/packaging/debian/usr/share/applications/vm-mod-server-updater.desktop" "$STAGING/usr/share/applications/"
install -m 644 "$ROOT/README.md" "$STAGING/usr/share/doc/$PKG_NAME/"

# Limpar pycache
find "$STAGING" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
find "$STAGING" -type f -name '*.pyc' -delete 2>/dev/null || true

# Script de pos-instalacao para RPM (simplificado, sem interacao de UI)
cat > "$STAGING/usr/share/doc/$PKG_NAME/postinst-rpm.sh" <<'SCRIPT'
#!/usr/bin/env bash
set -euo pipefail
APP_NAME="vm-mod-server-updater"
APP_DIR="/opt/${APP_NAME}"
BIN_NAME="vm-mod-server-updater"
STEAM_APPID="892970"
log() { echo "[vmms-postinst] $*"; }
warn() { echo "[vmms-postinst][warn] $*" >&2; }

configure_steam() {
    local game_dir="$1"
    /usr/bin/${BIN_NAME} configure-steam --game-dir "$game_dir" || {
        warn "Falha ao configurar Steam automaticamente. Rode: vm-mod-server-updater configure-steam"
        return 1
    }
    return 0
}

log "Pós-instalação do ${APP_NAME} concluída."
log "Abrir GUI: ${BIN_NAME} gui"
log "Configurar Steam (se necessário): ${BIN_NAME} configure-steam"
exit 0
SCRIPT
chmod 755 "$STAGING/usr/share/doc/$PKG_NAME/postinst-rpm.sh"

# Build com fpm
RPM_OUT="$OUT/${PKG_NAME}-${VERSION}-1.noarch.rpm"
rm -f "$RPM_OUT"

fpm -s dir -t rpm \
  -n "$PKG_NAME" \
  -v "$VERSION" \
  --iteration 1 \
  -a noarch \
  --license MIT \
  --url "https://github.com/netovieira/vm-mod-server-updater" \
  --maintainer "Anthero Vieira Neto <antherovn@gmail.com>" \
  --description "Valheim pre-launcher & mod sync manager" \
  --depends python3 \
  --depends python3-tkinter \
  --depends wget \
  --depends ca-certificates \
  --after-install "$STAGING/usr/share/doc/$PKG_NAME/postinst-rpm.sh" \
  --rpm-os linux \
  -p "$RPM_OUT" \
  -C "$STAGING" \
  opt usr

if [ ! -f "$RPM_OUT" ]; then
  echo "ERRO: nenhum RPM gerado" >&2
  exit 1
fi

echo
echo "RPM: $RPM_OUT"
