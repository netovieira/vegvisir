#!/usr/bin/env bash
set -euo pipefail

# Dev updater (Ubuntu/Steam): atualiza o mod na sua máquina e reconfigura a Steam.
# - não precisa do .deb
# - atualiza código em ~/.local/share/vm-mod-server-updater/dev/app
# - reinstala o wrapper em ~/.local/bin/vm-mod-server-updater
# - reconfigura o localconfig.vdf (Steam deve estar fechada)

APP_ID="vm-mod-server-updater"
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/$APP_ID/dev/app"
BIN_DIR="$HOME/.local/bin"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

log() { printf '\n[vmms-dev] %s\n' "$*"; }
warn() { printf '\n[vmms-dev][warn] %s\n' "$*" >&2; }

command -v python3 >/dev/null 2>&1 || { echo "python3 não encontrado"; exit 1; }

mkdir -p "$APP_DIR" "$BIN_DIR"
log "Sincronizando código fonte -> $APP_DIR"
rm -rf "$APP_DIR/src" "$APP_DIR/packaging" "$APP_DIR/scripts" "$APP_DIR/companion-mod" "$APP_DIR/examples" "$APP_DIR/docs"
cp -a "$SRC_ROOT/src" "$APP_DIR/src"
cp -a "$SRC_ROOT/pyproject.toml" "$SRC_ROOT/README.md" "$SRC_ROOT/DESIGN.md" "$SRC_ROOT/PRODUCT.md" "$SRC_ROOT/TODO.md" "$APP_DIR/" 2>/dev/null || true
for d in scripts companion-mod examples docs packaging; do
  [ -d "$SRC_ROOT/$d" ] && cp -a "$SRC_ROOT/$d" "$APP_DIR/$d"
done

if [ ! -d "$APP_DIR/venv" ]; then
  log "Criando venv"
  python3 -m venv "$APP_DIR/venv"
fi
"$APP_DIR/venv/bin/python" -m pip install --upgrade pip >/dev/null
"$APP_DIR/venv/bin/python" -m pip install -e "$APP_DIR" >/dev/null

cat > "$BIN_DIR/vm-mod-server-updater" <<WRAP
#!/usr/bin/env bash
exec "$APP_DIR/venv/bin/vmms" "\$@"
WRAP
chmod +x "$BIN_DIR/vm-mod-server-updater"

# desktop entry (user)
DESK_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$DESK_DIR"
cat > "$DESK_DIR/vm-mod-server-updater.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=VM Mod Server Updater (dev)
Comment=Pre-launcher e sincronizador de mods para Valheim (dev)
Exec=$BIN_DIR/vm-mod-server-updater gui
Terminal=false
Categories=Game;Utility;
StartupNotify=true
DESK

if pgrep -x steam >/dev/null 2>&1 || pgrep -x steamwebhelper >/dev/null 2>&1; then
  warn "Steam está aberta. Feche a Steam e rode: vm-mod-server-updater configure-steam"
else
  log "Reconfigurando Steam (Valheim)..."
  "$BIN_DIR/vm-mod-server-updater" configure-steam || warn "Falha ao configurar Steam automaticamente."
fi

log "Pronto. GUI: vm-mod-server-updater gui"
log "Steam: clique em Jogar no Valheim (deve abrir o launcher)."
