from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

VALHEIM_APPID = "892970"


@dataclass(frozen=True)
class ValheimInstallation:
    path: Path
    store: str  # steam-native | steam-flatpak | steam-snap | manual
    owner_user: str | None
    steam_root: Path | None = None

    @property
    def label(self) -> str:
        owner = self.owner_user or "?"
        return f"[{self.store}] {self.path} (usuário: {owner})"


def _candidate_steam_roots_for_home(home: Path) -> list[tuple[str, Path]]:
    return [
        ("steam-native", home / ".steam" / "debian-installation"),
        ("steam-native", home / ".steam" / "steam"),
        ("steam-native", home / ".local" / "share" / "Steam"),
        ("steam-flatpak", home / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam"),
        ("steam-snap", home / "snap" / "steam" / "common" / ".local" / "share" / "Steam"),
    ]


def _homes_to_scan() -> list[Path]:
    homes: list[Path] = []
    # explicit env
    for env in ("HOME",):
        v = os.environ.get(env)
        if v:
            homes.append(Path(v))
    # scan /home/*
    home_base = Path("/home")
    if home_base.exists():
        for p in sorted(home_base.iterdir()):
            if p.is_dir():
                homes.append(p)
    # root's home
    homes.append(Path("/root"))
    # mac/windows fallbacks (harmless)
    if os.name == "nt":
        users = Path(os.environ.get("SystemDrive", "C:") + "\\Users")
        if users.exists():
            for p in users.iterdir():
                if p.is_dir():
                    homes.append(p)
    out: list[Path] = []
    seen: set[str] = set()
    for h in homes:
        s = str(h)
        if s in seen:
            continue
        seen.add(s)
        out.append(h)
    return out


def _parse_libraryfolders(vdf_path: Path) -> list[Path]:
    libs: list[Path] = []
    try:
        text = vdf_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return libs
    # matches "path"		"/some/dir"
    for m in re.finditer(r'"path"\s*"([^"]+)"', text, re.IGNORECASE):
        raw = m.group(1).replace("\\\\", "\\")
        if raw:
            libs.append(Path(raw))
    return libs


def _owner_for_path(path: Path) -> str | None:
    try:
        parts = path.resolve().parts
    except OSError:
        parts = path.parts
    if len(parts) >= 3 and parts[1] == "home":
        return parts[2]
    # Windows C:\Users\Name
    if len(parts) >= 3 and parts[1].lower() == "users":
        return parts[2]
    return None


def discover_valheim_installations(extra_roots: Iterable[Path] = (), *, for_user: str | None = None) -> list[ValheimInstallation]:
    found: dict[str, ValheimInstallation] = {}

    def add(path: Path, store: str, steam_root: Path | None) -> None:
        if not path.exists():
            return
        # basic sanity: valheim executable/data present
        exe_linux = path / "valheim.x86_64"
        exe_win = path / "valheim.exe"
        if not exe_linux.exists() and not exe_win.exists() and not (path / "valheim_Data").exists():
            return
        rp = str(path.resolve())
        if rp in found:
            return
        found[rp] = ValheimInstallation(
            path=path.resolve(),
            store=store,
            owner_user=_owner_for_path(path),
            steam_root=steam_root.resolve() if steam_root else None,
        )

    for home in _homes_to_scan():
        owner = _owner_for_path(home / "x") or home.name
        if for_user and owner != for_user:
            continue
        for store, steam_root in _candidate_steam_roots_for_home(home):
            if not steam_root.exists():
                continue
            # direct common path
            add(steam_root / "steamapps" / "common" / "Valheim", store, steam_root)
            # library folders
            vdf = steam_root / "steamapps" / "libraryfolders.vdf"
            for lib in _parse_libraryfolders(vdf):
                add(lib / "steamapps" / "common" / "Valheim", store, steam_root)
                # also consider the library itself being a steam root-like path
                add(lib / "common" / "Valheim", store, steam_root)

    for root in extra_roots:
        add(Path(root), "manual", None)

    # stable order
    return sorted(found.values(), key=lambda x: (x.owner_user or "", x.store, str(x.path)))
