from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from .paths import validate_server_id


def _expect(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(msg)


@dataclass
class Server:
    id: str
    name: str
    host: str
    port: int
    manifest_url: str
    enabled: bool = True
    is_target: bool = False
    last_character: str | None = None
    password_env: str | None = None
    notes: str | None = None

    @staticmethod
    def from_dict(data: Mapping[str, Any]) -> "Server":
        _expect(isinstance(data, Mapping), "server must be an object")
        sid = validate_server_id(data.get("id"))
        name = data.get("name")
        _expect(isinstance(name, str) and name.strip(), f"invalid name for {sid!r}")
        host = data.get("host")
        _expect(isinstance(host, str) and host.strip(), f"invalid host for {sid!r}")
        port = data.get("port", 2456)
        _expect(isinstance(port, int) and 1 <= port <= 65535, f"invalid port for {sid!r}")
        url = data.get("manifest_url")
        _expect(isinstance(url, str) and url.startswith(("http://", "https://")), f"invalid manifest_url for {sid!r}")
        enabled = bool(data.get("enabled", True))
        is_target = bool(data.get("is_target", False))
        last_character = data.get("last_character")
        if last_character is not None:
            _expect(isinstance(last_character, str) and last_character.strip(), f"invalid last_character for {sid!r}")
        password_env = data.get("password_env")
        if password_env is not None:
            _expect(isinstance(password_env, str) and password_env.strip(), f"invalid password_env for {sid!r}")
        notes = data.get("notes")
        return Server(
            id=sid,
            name=name,
            host=host,
            port=port,
            manifest_url=url,
            enabled=enabled,
            is_target=is_target,
            last_character=last_character,
            password_env=password_env,
            notes=notes,
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "host": self.host,
            "port": self.port,
            "manifest_url": self.manifest_url,
            "enabled": self.enabled,
            "is_target": self.is_target,
            "last_character": self.last_character,
        }
        if self.password_env:
            out["password_env"] = self.password_env
        if self.notes:
            out["notes"] = self.notes
        return out


@dataclass
class ServerCatalog:
    servers: list[Server] = field(default_factory=list)
    schema_version: int = 1

    @staticmethod
    def from_dict(data: Mapping[str, Any]) -> "ServerCatalog":
        _expect(isinstance(data, Mapping), "servers.json must be an object")
        schema_version = data.get("schema_version", 1)
        _expect(schema_version == 1, f"unsupported servers schema_version: {schema_version!r}")
        raw = data.get("servers")
        _expect(isinstance(raw, list), "servers must be a list")
        servers = [Server.from_dict(item) for item in raw]
        ids = [s.id for s in servers]
        _expect(len(ids) == len(set(ids)), "duplicate server id in servers.json")
        targets = [s for s in servers if s.is_target]
        _expect(len(targets) <= 1, "at most one server can have is_target=true")
        return ServerCatalog(servers=servers, schema_version=schema_version)

    def to_dict(self) -> dict[str, Any]:
        return {"schema_version": self.schema_version, "servers": [s.to_dict() for s in self.servers]}

    @property
    def target(self) -> Server | None:
        return next((s for s in self.servers if s.is_target), None)

    def set_target(self, server_id: str) -> None:
        found = False
        for s in self.servers:
            if s.id == server_id:
                s.is_target = True
                found = True
            else:
                s.is_target = False
        if not found:
            raise ValueError(f"server not found: {server_id!r}")


def load_servers(path: str | Path) -> ServerCatalog:
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    return ServerCatalog.from_dict(data)


def save_servers(catalog: ServerCatalog, path: str | Path) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(catalog.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(p)
