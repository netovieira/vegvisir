from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from .characters import detect_characters
from .launcher import enter_now, steam_launch_options, steam_intercept
from .platform import servers_path
from .servers import ServerCatalog, load_servers, save_servers
from .sync import sync_server
from .ui.app import main as ui_main
from .paths import validate_server_id


def cmd_gui(_args: argparse.Namespace) -> int:
    ui_main()
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    catalog = load_servers(args.servers)
    selected = [s for s in catalog.servers if s.enabled and (args.all or s.is_target)]
    if not selected:
        print("Nenhum servidor habilitado selecionado.")
        return 1
    from .platform import cache_dir, profile_root, state_path
    for s in selected:
        print(f"[sync] {s.name} ({s.id})")
        result = sync_server(
            server_id=s.id,
            manifest_url=s.manifest_url,
            profile_root=profile_root(s.id),
            state_file=state_path(s.id),
            cache_root=cache_dir() / "downloads",
        )
        print(json.dumps({
            "server_id": result.server_id,
            "installed": result.installed,
            "updated": result.updated,
            "removed": result.removed,
            "unchanged": result.unchanged,
        }, ensure_ascii=False, indent=2))
    return 0


def cmd_enter(args: argparse.Namespace) -> int:
    result = enter_now(
        catalog_path=args.servers,
        sync_first=True,
        open_game=not args.no_open,
        character=args.character,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0


def cmd_add_server(args: argparse.Namespace) -> int:
    catalog = load_servers(args.servers) if args.servers.exists() else ServerCatalog()
    sid = validate_server_id(args.id)
    if any(s.id == sid for s in catalog.servers):
        print(f"servidor já existe: {sid}", file=sys.stderr)
        return 1
    from .servers import Server
    server = Server(
        id=sid,
        name=args.name,
        host=args.host,
        port=args.port,
        manifest_url=args.manifest_url,
        enabled=True,
        is_target=not catalog.servers,
        last_character=args.character,
        password_env=args.password_env,
    )
    catalog.servers.append(server)
    save_servers(catalog, args.servers)
    print(f"servidor adicionado: {sid} ({args.servers})")
    return 0


def cmd_characters(_args: argparse.Namespace) -> int:
    chars = detect_characters()
    for c in chars:
        print(f"{c.name}\t{c.source}")
    return 0


def cmd_steam_options(_args: argparse.Namespace) -> int:
    print(steam_launch_options())
    return 0


def cmd_steam_intercept(args: argparse.Namespace) -> int:
    original = args.command or []
    launched = steam_intercept(original)
    if not launched:
        # no intent: open pre-launcher UI
        ui_main()
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="vmms", description="Valheim pre-launcher & mod sync manager")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("gui", help="abre a interface").set_defaults(func=cmd_gui)

    ps = sub.add_parser("sync", help="sincroniza servidores habilitados")
    ps.add_argument("--servers", type=Path, default=servers_path())
    ps.add_argument("--all", action="store_true", help="sincroniza todos os habilitados (default: só alvo)")
    ps.set_defaults(func=cmd_sync)

    pe = sub.add_parser("enter-now", help="aplica perfil, grava intent e abre o Valheim")
    pe.add_argument("--servers", type=Path, default=servers_path())
    pe.add_argument("--character")
    pe.add_argument("--no-open", action="store_true")
    pe.set_defaults(func=cmd_enter)

    pa = sub.add_parser("add-server", help="adiciona servidor ao catálogo")
    pa.add_argument("--servers", type=Path, default=servers_path())
    pa.add_argument("--id", required=True)
    pa.add_argument("--name", required=True)
    pa.add_argument("--host", required=True)
    pa.add_argument("--port", type=int, default=2456)
    pa.add_argument("--manifest-url", required=True)
    pa.add_argument("--character")
    pa.add_argument("--password-env")
    pa.set_defaults(func=cmd_add_server)

    sub.add_parser("characters", help="lista personagens detectados nos saves").set_defaults(func=cmd_characters)
    sub.add_parser("steam-options", help="mostra Opções de Inicialização para a Steam").set_defaults(func=cmd_steam_options)

    pi = sub.add_parser("steam-intercept", help="usado pelas Opções de Inicialização da Steam")
    pi.add_argument("command", nargs=argparse.REMAINDER)
    pi.set_defaults(func=cmd_steam_intercept)

    return p


def main() -> int:
    args = build_parser().parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
