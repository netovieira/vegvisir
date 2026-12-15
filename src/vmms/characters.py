from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .platform import is_windows


@dataclass(frozen=True)
class Character:
    name: str
    source: Path
    modified_at: float

    @staticmethod
    def from_save_file(path: Path) -> "Character | None":
        # Valheim character saves are <name>.db (and sometimes <name>.fb).
        if path.suffix.lower() not in {".db", ".fb"}:
            return None
        name = path.stem
        if not name or name.lower().startswith("world"):
            return None
        return Character(name=name, source=path, modified_at=path.stat().st_mtime)


def valheim_save_dirs() -> list[Path]:
    dirs: list[Path] = []
    env = os.environ.get("VALHEIM_SAVE_DIR")
    if env:
        dirs.append(Path(env))
    if is_windows():
        base = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "AppData" / "LocalLow" / "IronGate" / "Valheim"
        dirs.append(base)
    else:
        home = Path.home()
        for steam in [
            home / ".steam" / "debian-installation",
            home / ".steam" / "steam",
            Path(os.environ.get("STEAM_ROOT", str(home / ".steam" / "debian-installation"))),
        ]:
            dirs.append(
                steam
                / "steamapps"
                / "compatdata"
                / "892970"
                / "pfx"
                / "drive_c"
                / "users"
                / "steamuser"
                / "AppData"
                / "LocalLow"
                / "IronGate"
                / "Valheim"
            )
    out: list[Path] = []
    for d in dirs:
        rp = d.resolve()
        if rp not in [x.resolve() for x in out]:
            out.append(d)
    return out


def detect_characters() -> list[Character]:
    found: dict[str, Character] = {}
    for base in valheim_save_dirs():
        char_dir = base / "characters"
        if not char_dir.exists():
            continue
        for p in char_dir.iterdir():
            if not p.is_file():
                continue
            ch = Character.from_save_file(p)
            if ch is None:
                continue
            prev = found.get(ch.name)
            if prev is None or ch.modified_at > prev.modified_at:
                found[ch.name] = ch
    return sorted(found.values(), key=lambda c: c.modified_at, reverse=True)
