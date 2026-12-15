from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .platform import user_data_dir


def config_path() -> Path:
    return user_data_dir() / "config.json"


def system_config_path() -> Path:
    # system-wide fallback (used by .deb postinst / multi-user)
    return Path(os.environ.get("VMMS_SYSTEM_CONFIG", "/etc/vm-mod-server-updater/config.json"))


@dataclass
class AppConfig:
    valheim_dir: str | None = None
    steam_store: str | None = None

    @staticmethod
    def load(path: Path | None = None) -> "AppConfig":
        p = path or config_path()
        if not p.exists():
            return AppConfig()
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return AppConfig()
        if not isinstance(data, dict):
            return AppConfig()
        vd = data.get("valheim_dir")
        ss = data.get("steam_store")
        return AppConfig(
            valheim_dir=vd if isinstance(vd, str) and vd else None,
            steam_store=ss if isinstance(ss, str) and ss else None,
        )

    def save(self, path: Path | None = None) -> None:
        p = path or config_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({"valheim_dir": self.valheim_dir, "steam_store": self.steam_store}, indent=2) + "\n", encoding="utf-8")
        tmp.replace(p)
