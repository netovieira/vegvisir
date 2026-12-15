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


def launcher_command() -> list[str]:
    """Command used by Steam Launch Options to open this pre-launcher instead of the game."""
    if is_windows():
        python = sys.executable
        return [python, "-m", "vmms", "steam-intercept"]
    return [sys.executable, "-m", "vmms", "steam-intercept"]


def steam_launch_options_example() -> str:
    cmd = " ".join(launcher_command())
    return f'"{cmd}" %command%'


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
    """Find Valheim installation directory (Windows or Linux/Steam)."""
    env = os.environ.get("VALHEIM_DIR")
    if env and Path(env).exists():
        return Path(env)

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
        # common Flatpak Steam layout
        roots.append(Path.home() / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam" / "steamapps" / "common" / "Valheim")

    for p in roots:
        if p.exists():
            return p
    return None
