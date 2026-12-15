from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

from .platform import launch_intent_path, runtime_dir
from .servers import Server

STALE_MINUTES = 15


def _expect(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(msg)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


@dataclass
class LaunchIntent:
    schema_version: int
    nonce: str
    created_at: str
    server: dict[str, Any]
    last_character: str | None
    action: str
    profile_applied: bool = False

    @staticmethod
    def from_dict(data: Mapping[str, Any]) -> "LaunchIntent":
        _expect(isinstance(data, Mapping), "launch_intent must be an object")
        schema = data.get("schema_version", 1)
        _expect(schema == 1, f"unsupported launch_intent schema_version: {schema!r}")
        nonce = data.get("nonce")
        _expect(isinstance(nonce, str) and nonce, "invalid nonce")
        created_at = data.get("created_at")
        _expect(isinstance(created_at, str) and created_at, "invalid created_at")
        server = data.get("server")
        _expect(isinstance(server, Mapping), "invalid server object")
        sid = server.get("id")
        host = server.get("host")
        port = server.get("port")
        _expect(isinstance(sid, str) and sid, "invalid server.id")
        _expect(isinstance(host, str) and host, "invalid server.host")
        _expect(isinstance(port, int) and 1 <= port <= 65535, "invalid server.port")
        action = data.get("action", "connect")
        _expect(action == "connect", f"unsupported action: {action!r}")
        character = data.get("last_character")
        if character is not None:
            _expect(isinstance(character, str) and character, "invalid last_character")
        profile_applied = bool(data.get("profile_applied", False))
        return LaunchIntent(
            schema_version=schema,
            nonce=nonce,
            created_at=created_at,
            server=dict(server),
            last_character=character,
            action=action,
            profile_applied=profile_applied,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "nonce": self.nonce,
            "created_at": self.created_at,
            "server": self.server,
            "last_character": self.last_character,
            "action": self.action,
            "profile_applied": self.profile_applied,
        }

    def is_stale(self, now: datetime | None = None, minutes: int = STALE_MINUTES) -> bool:
        now = now or datetime.now(timezone.utc)
        return now - parse_ts(self.created_at) > timedelta(minutes=minutes)


def make_intent(server: Server, character: str | None, profile_applied: bool = True) -> LaunchIntent:
    return LaunchIntent(
        schema_version=1,
        nonce=str(uuid.uuid4()),
        created_at=utc_now_iso(),
        server={
            "id": server.id,
            "name": server.name,
            "host": server.host,
            "port": server.port,
            "password_hint": server.password_env or None,
        },
        last_character=character,
        action="connect",
        profile_applied=profile_applied,
    )


def intent_paths() -> list[Path]:
    """All locations where the intent should be written for launcher + BepInEx/Proton."""
    paths: list[Path] = [launch_intent_path()]

    # Inside Proton the Windows APPDATA path belongs to the pfx; mirror the intent there.
    if os.name != "nt":
        roots: list[Path] = []
        steam_root = os.environ.get("STEAM_ROOT")
        if steam_root:
            roots.append(Path(steam_root))
        roots.extend([Path.home() / ".steam" / "debian-installation", Path.home() / ".steam" / "steam"])
        for root in roots:
            pfx = (
                root
                / "steamapps"
                / "compatdata"
                / "892970"
                / "pfx"
                / "drive_c"
                / "users"
            )
            if not pfx.exists():
                continue
            for user in pfx.iterdir():
                if not user.is_dir():
                    continue
                candidate = (
                    user
                    / "AppData"
                    / "Roaming"
                    / "vm-mod-server-updater"
                    / "runtime"
                    / "launch_intent.json"
                )
                if candidate.parent.exists() or user.name.lower() in {"steamuser", "anthero"}:
                    paths.append(candidate)
            break
    # de-dupe
    out: list[Path] = []
    for p in paths:
        rp = p.resolve()
        if rp not in [x.resolve() for x in out]:
            out.append(p)
    return out


def write_launch_intent(intent: LaunchIntent) -> list[Path]:
    written: list[Path] = []
    for path in intent_paths():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(intent.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(path)
        written.append(path)
    # Also keep a marker in host runtime logs
    logs = runtime_dir() / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    return written


def read_launch_intent(path: Path | None = None) -> LaunchIntent | None:
    candidates = [path] if path else intent_paths()
    for p in candidates:
        if not p.exists():
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            intent = LaunchIntent.from_dict(data)
            if intent.is_stale():
                continue
            return intent
        except Exception:
            continue
    return None


def consume_launch_intent(archive: bool = True) -> LaunchIntent | None:
    intent = read_launch_intent()
    if intent is None:
        return None
    for p in intent_paths():
        if not p.exists():
            continue
        if archive:
            archived = p.with_name("launch_intent.consumed.json")
            try:
                archived.write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
            except OSError:
                pass
        try:
            p.unlink()
        except OSError:
            pass
    return intent
