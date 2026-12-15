from __future__ import annotations

import os
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

VALHEIM_APPID = "892970"


@dataclass
class SteamConfigResult:
    path: Path
    changed: bool
    backup: Path | None
    message: str


def _homes() -> list[Path]:
    homes = [Path.home()]
    base = Path("/home")
    if base.exists():
        try:
            homes.extend([p for p in sorted(base.iterdir()) if p.is_dir()])
        except OSError:
            pass
    # dedupe
    out = []
    seen = set()
    for h in homes:
        s = str(h)
        if s not in seen:
            seen.add(s)
            out.append(h)
    return out


def _steam_roots() -> list[Path]:
    roots: list[Path] = []
    if os.name == "nt":
        pf86 = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        pf = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        roots += [pf86 / "Steam", pf / "Steam", Path(os.environ.get("STEAM_DIR", ""))]
        for home in _homes():
            roots += [home / "AppData" / "Local" / "Steam", home / "AppData" / "Roaming" / "Steam"]
    else:
        for home in _homes():
            roots += [
                home / ".steam" / "debian-installation",
                home / ".steam" / "steam",
                home / ".local" / "share" / "Steam",
                home / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam",
                home / "snap" / "steam" / "common" / ".local" / "share" / "Steam",
            ]
        roots.append(Path(os.environ.get("STEAM_ROOT", "")))
        if sys.platform == "darwin":
            for home in _homes():
                roots += [home / "Library" / "Application Support" / "Steam"]
    out: list[Path] = []
    seen: set[str] = set()
    for r in roots:
        s = str(r)
        if not s or s in seen:
            continue
        seen.add(s)
        out.append(r)
    return out


def _find_localconfig_files() -> list[Path]:
    candidates: list[Path] = []
    seen: set[Path] = set()
    for root in _steam_roots():
        ud = root / "userdata"
        if not ud.exists():
            continue
        for user_dir in ud.iterdir():
            if not user_dir.is_dir() or not user_dir.name.isdigit():
                continue
            cfg = user_dir / "config" / "localconfig.vdf"
            if cfg.exists():
                rp = cfg.resolve()
                if rp not in seen:
                    seen.add(rp)
                    candidates.append(cfg)
    return candidates


def _escape_vdf(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _find_app_block(text: str, appid: str) -> tuple[int, int, int, int] | None:
    """Return (block_start, block_end, inner_start, inner_end) for the app block."""
    pat = re.compile(r'"' + re.escape(appid) + r'"\s*\{')
    m = pat.search(text)
    if not m:
        return None
    depth = 0
    i = m.end() - 1
    inner_start = m.end()
    while i < len(text):
        ch = text[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return (m.start(), i + 1, inner_start, i)
        i += 1
    return None


def _set_launch_options_in_text(text: str, appid: str, options: str) -> tuple[str, bool]:
    """Best-effort VDF edit. Handles existing LaunchOptions or inserts into app block."""
    block = _find_app_block(text, appid)
    escaped = _escape_vdf(options)
    if block is None:
        apps_pat = re.compile(r'("apps"\s*\{)')
        ma = apps_pat.search(text)
        if not ma:
            return text, False
        ins = (
            f'\n\t\t\t\t\t"{appid}"\n\t\t\t\t\t{{\n\t\t\t\t\t\t"LaunchOptions"\t\t"{escaped}"\n\t\t\t\t\t}}'
        )
        new = text[: ma.end()] + ins + text[ma.end() :]
        return new, new != text

    _, _, inner_start, inner_end = block
    inner = text[inner_start:inner_end]
    lo_pat = re.compile(r'("LaunchOptions"\s*")((?:\\.|[^"\\])*)(")')
    if lo_pat.search(inner):
        new_inner = lo_pat.sub(lambda m: m.group(1) + escaped + m.group(3), inner, count=1)
    else:
        # preserve indentation style loosely
        nl = "\n\t\t\t\t\t\t"
        new_inner = f'{nl}"LaunchOptions"\t\t"{escaped}"' + inner
    if new_inner == inner:
        return text, False
    new = text[:inner_start] + new_inner + text[inner_end:]
    return new, new != text


def set_valheim_launch_options(options: str) -> list[SteamConfigResult]:
    results: list[SteamConfigResult] = []
    for cfg in _find_localconfig_files():
        text = cfg.read_text(encoding="utf-8", errors="ignore")
        new, changed = _set_launch_options_in_text(text, VALHEIM_APPID, options)
        if not changed:
            results.append(
                SteamConfigResult(
                    cfg,
                    False,
                    None,
                    "LaunchOptions já configurado ou bloco do app não encontrado (nenhuma mudança).",
                )
            )
            continue
        backup = cfg.with_suffix(".vdf.vmms.bak")
        if not backup.exists():
            shutil.copy2(cfg, backup)
            try:
                st = cfg.stat()
                os.chown(backup, st.st_uid, st.st_gid)
            except Exception:
                pass
        cfg.write_text(new, encoding="utf-8")
        try:
            st = backup.stat() if backup.exists() else cfg.stat()
            os.chown(cfg, st.st_uid, st.st_gid)
        except Exception:
            pass
        results.append(SteamConfigResult(cfg, True, backup, "LaunchOptions atualizado."))
    if not results:
        results.append(
            SteamConfigResult(
                Path("<nenhum localconfig.vdf encontrado>"),
                False,
                None,
                "Steam localconfig.vdf não encontrado. Configure manualmente nas Propriedades do Valheim.",
            )
        )
    return results
