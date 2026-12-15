from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

APP_NAME = "vm-mod-server-updater"
VALHEIM_APPID = "892970"


def is_windows() -> bool:
    return os.name == "nt"


def is_linux() -> bool:
    return sys.platform.startswith("linux")


def user_data_dir() -> Path:
    """Base data dir for JSON state/profiles/cache (cross-platform)."""
    if is_windows():
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / APP_NAME
    # Linux: XDG_DATA_HOME
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / APP_NAME


def runtime_dir() -> Path:
    return user_data_dir() / "runtime"


def profiles_dir() -> Path:
    return user_data_dir() / "profiles"


def cache_dir() -> Path:
    return user_data_dir() / "cache"


def servers_path() -> Path:
    return user_data_dir() / "servers.json"


def launch_intent_path() -> Path:
    return runtime_dir() / "launch_intent.json"


def logs_dir() -> Path:
    return runtime_dir() / "logs"


def state_path(server_id: str) -> Path:
    return profiles_dir() / server_id / f"state_{server_id}.json"


def profile_root(server_id: str) -> Path:
    return profiles_dir() / server_id


def steam_executable() -> str | None:
    """Locate Steam executable cross-platform."""
    candidates: Iterable[str]
    if is_windows():
        candidates = [
            os.environ.get("STEAM_EXE", ""),
            r"C:\Program Files (x86)\Steam\steam.exe",
            r"C:\Program Files\Steam\steam.exe",
        ]
    else:
        candidates = [
            os.environ.get("STEAM_EXE", ""),
            str(Path.home() / ".steam" / "debian-installation" / "steam.sh"),
            str(Path.home() / ".steam" / "steam.sh"),
            shutil.which("steam") or "",
        ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    return shutil.which("steam")


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def launcher_command() -> list[str]:
    """Command used by Steam Launch Options to open this pre-launcher instead of the game.

    Prefer the installed wrapper/binary when available (stable path). Falls back to python -m vmms.
    """
    # frozen (PyInstaller)
    if is_frozen():
        return [sys.executable, "steam-intercept"]

    candidates: list[str] = []
    # explicit env override
    env = os.environ.get("VMMS_LAUNCHER")
    if env:
        candidates.append(env)
    # PATH
    for name in ("vm-mod-server-updater", "vmms", "vm-mod-server-updater.exe"):
        w = shutil.which(name)
        if w:
            candidates.append(w)
    # common install locations
    home = Path.home()
    if is_windows():
        local = Path(os.environ.get("LOCALAPPDATA", str(home / "AppData" / "Local")))
        candidates += [
            str(local / "vm-mod-server-updater" / "bin" / "vm-mod-server-updater.cmd"),
            str(local / "vm-mod-server-updater" / "vm-mod-server-updater.exe"),
            str(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "vm-mod-server-updater" / "vm-mod-server-updater.exe"),
        ]
    else:
        candidates += [
            str(home / ".local" / "bin" / "vm-mod-server-updater"),
            "/usr/bin/vm-mod-server-updater",
            str(home / "Library" / "Application Support" / "vm-mod-server-updater" / "bin" / "vm-mod-server-updater"),
        ]
    for c in candidates:
        if c and Path(c).exists():
            return [c, "steam-intercept"]

    # source checkout fallback
    try:
        repo_root = Path(__file__).resolve().parents[2]
        src = repo_root / "src"
        if (repo_root / "pyproject.toml").exists() and src.exists():
            return [sys.executable, "-m", "vmms", "steam-intercept"]
    except Exception:
        pass
    return [sys.executable, "-m", "vmms", "steam-intercept"]


def steam_launch_options_example() -> str:
    cmd = launcher_command()
    if len(cmd) == 2 and cmd[1] == "steam-intercept":
        return f'"{cmd[0]}" steam-intercept %command%'
    joined = " ".join(cmd)
    return f'{joined} %command%'


def open_valheim_via_steam() -> None:
    """Open Valheim using Steam. On Windows/Linux this also triggers Proton as configured."""
    exe = steam_executable()
    if exe:
        subprocess.Popen([exe, f"-applaunch={VALHEIM_APPID}"])
        return
    # Fallback: steam URI (works with registered Steam client)
    if is_windows():
        os.startfile(f"steam://rungameid/{VALHEIM_APPID}")  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", f"steam://rungameid/{VALHEIM_APPID}"])


def valheim_install_dir() -> Path | None:
    """Find Valheim installation directory (Windows or Linux/Steam).

    Priority: explicit env > saved config > auto-discovery (single install). If multiple
    installs exist, the caller should ask the user to choose (see installations.py/config.py).
    """
    env = os.environ.get("VALHEIM_DIR")
    if env and Path(env).exists():
        return Path(env)

    try:
        from .config import AppConfig

        cfg = AppConfig.load()
        if cfg.valheim_dir and Path(cfg.valheim_dir).exists():
            return Path(cfg.valheim_dir)
    except Exception:
        pass

    try:
        from .installations import discover_valheim_installations

        found = discover_valheim_installations()
        if len(found) == 1:
            return found[0].path
        # multiple: do not guess
        if len(found) > 1:
            return None
    except Exception:
        pass

    # legacy fallback
    roots: list[Path] = []
    if is_windows():
        for base in [
            Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
            Path(os.environ.get("ProgramFiles", r"C:\Program Files")),
        ]:
            roots.append(base / "Steam" / "steamapps" / "common" / "Valheim")
    else:
        for steam in [
            Path(os.environ.get("STEAM_ROOT", "")),
            Path.home() / ".steam" / "debian-installation",
            Path.home() / ".steam" / "steam",
        ]:
            if str(steam):
                roots.append(steam / "steamapps" / "common" / "Valheim")
        roots.append(Path.home() / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam" / "steamapps" / "common" / "Valheim")
        roots.append(Path.home() / "snap" / "steam" / "common" / ".local" / "share" / "Steam" / "steamapps" / "common" / "Valheim")

    for p in roots:
        if p.exists():
            return p
    return None
