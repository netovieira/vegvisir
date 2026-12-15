from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from .characters import detect_characters
from .launch_intent import make_intent, write_launch_intent
from .manifest import Manifest, load_manifest
from .paths import resolve_under_root, safe_relpath
from .platform import (
    VALHEIM_APPID,
    cache_dir,
    is_windows,
    launcher_command,
    open_valheim_via_steam,
    profile_root,
    runtime_dir,
    servers_path,
    state_path,
    steam_executable,
    steam_launch_options_example,
    valheim_install_dir,
)
from .servers import Server, ServerCatalog, load_servers, save_servers
from .state import ManagedFileRecord, ServerState, load_state, save_state
from .sync import sync_server


def deploy_state_path(server_id: str) -> Path:
    return runtime_dir() / f"deploy_state_{server_id}.json"


@dataclass
class DeployState:
    server_id: str
    deployed_files: dict[str, str] = field(default_factory=dict)  # rel -> sha256

    @staticmethod
    def load(server_id: str) -> "DeployState":
        p = deploy_state_path(server_id)
        if not p.exists():
            return DeployState(server_id=server_id)
        data = json.loads(p.read_text(encoding="utf-8"))
        return DeployState(server_id=server_id, deployed_files=dict(data.get("deployed_files", {})))

    def save(self) -> None:
        p = deploy_state_path(server_id=self.server_id)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(
            json.dumps({"server_id": self.server_id, "deployed_files": self.deployed_files}, indent=2) + "\n",
            encoding="utf-8",
        )
        tmp.replace(p)


@dataclass
class DeployResult:
    server_id: str
    copied: list[str]
    removed: list[str]
    skipped_conflicts: list[str]


def _require_valheim_dir():
    game = valheim_install_dir()
    if game:
        return game
    from .installations import discover_valheim_installations
    found = discover_valheim_installations()
    if len(found) > 1:
        lines = "\n".join(f" - {i.label}" for i in found)
        raise FileNotFoundError(
            "Mais de uma instalação do Valheim foi encontrada. Selecione qual usar (GUI: Configurações > Instalação do Valheim, ou CLI: vmms set-valheim <caminho>).\n" + lines
        )
    raise FileNotFoundError(
        "Diretório de instalação do Valheim não encontrado. Defina VALHEIM_DIR ou use 'vmms set-valheim <caminho>'."
    )


def apply_profile(server: Server, manifest: Manifest | None = None) -> DeployResult:
    """Apply a server profile to the real Valheim/BepInEx directory.

    Safety:
    - only files tracked in state_<server_id>.json are copied/removed
    - never overwrite a file in Valheim dir unless it was previously deployed by this server
    - never delete unmanaged files
    """
    game = _require_valheim_dir()

    st_path = state_path(server.id)
    if not st_path.exists():
        raise FileNotFoundError(f"state não encontrado para {server.id!r}. Rode o sync primeiro.")
    state = load_state(st_path)
    deploy = DeployState.load(server.id)

    copied: list[str] = []
    removed: list[str] = []
    conflicts: list[str] = []

    for rel, rec in state.managed_files.items():
        src = resolve_under_root(profile_root(server.id), rel)
        if not src.exists():
            raise FileNotFoundError(f"arquivo gerenciado ausente no perfil: {rel}")
        dst = resolve_under_root(game, rel)
        if dst.exists() and rel not in deploy.deployed_files:
            conflicts.append(rel)
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_suffix(dst.suffix + ".vmms-tmp")
        shutil.copyfile(src, tmp)
        tmp.replace(dst)
        deploy.deployed_files[rel] = rec.sha256
        copied.append(rel)

    # Remove previously deployed files that are no longer managed for this server.
    managed = set(state.managed_files.keys())
    for rel in sorted(set(deploy.deployed_files) - managed):
        dst = resolve_under_root(game, rel)
        if dst.exists():
            # Only delete if content still matches what we deployed
            import hashlib
            actual = hashlib.sha256(dst.read_bytes()).hexdigest()
            if actual == deploy.deployed_files[rel]:
                dst.unlink()
                removed.append(rel)
            else:
                conflicts.append(rel)  # user modified it -> never delete
        deploy.deployed_files.pop(rel, None)

    deploy.save()
    return DeployResult(server_id=server.id, copied=copied, removed=removed, skipped_conflicts=conflicts)


def enter_now(
    catalog_path: Path | None = None,
    *,
    sync_first: bool = True,
    open_game: bool = True,
    character: str | None = None,
) -> dict[str, Any]:
    path = catalog_path or servers_path()
    catalog = load_servers(path)
    server = catalog.target
    if server is None:
        raise ValueError("Nenhum servidor alvo definido (is_target).")

    if not character:
        character = server.last_character
    if not character:
        detected = detect_characters()
        character = detected[0].name if detected else None
    if not character:
        raise ValueError(
            "Nenhum personagem encontrado. Selecione um personagem em Configurações/Salvos ou defina last_character no servidor."
        )

    if character != server.last_character:
        server.last_character = character
        save_servers(catalog, path)

    if sync_first and server.enabled:
        sync_server(
            server_id=server.id,
            manifest_url=server.manifest_url,
            profile_root=profile_root(server.id),
            state_file=state_path(server.id),
            cache_root=cache_dir() / "downloads",
        )

    cache_manifest = runtime_dir().parent / "cache" / "manifests" / f"{server.id}.json"
    manifest = load_manifest(cache_manifest) if cache_manifest.exists() else None

    result: dict[str, Any] = {"server": server.id, "character": character}
    deploy = apply_profile(server, manifest)
    result["deploy"] = {
        "copied": deploy.copied,
        "removed": deploy.removed,
        "skipped_conflicts": deploy.skipped_conflicts,
    }

    intent = make_intent(server, character, profile_applied=True)
    result["intent_paths"] = [str(p) for p in write_launch_intent(intent)]

    if open_game:
        open_valheim_via_steam()
        result["launched"] = True
    else:
        result["launched"] = False
    return result


def steam_intercept(original_argv: list[str]) -> bool:
    """Called by Steam launch options. Returns True if it launched the game directly."""
    from .launch_intent import consume_launch_intent

    intent = consume_launch_intent(archive=True)
    if intent and original_argv:
        # Steam passes the original %command% as argv here; execute it directly.
        subprocess.Popen(original_argv)
        return True
    if intent and not original_argv:
        # No original command available: fall back to Proton/Steam URI would loop,
        # so launch the Valheim executable if found and pass connect args.
        game = valheim_install_dir()
        if not game:
            return False
        exe = game / ("valheim.exe" if is_windows() else "valheim.x86_64")
        if exe.exists():
            args = [str(exe), f"+connect {intent.server['host']}:{intent.server['port']}"]
            subprocess.Popen(args)
            return True
    return False


def steam_launch_options() -> str:
    return steam_launch_options_example()
