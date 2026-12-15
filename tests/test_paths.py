from pathlib import Path

import pytest

from vmms.paths import resolve_under_root, safe_relpath, validate_server_id


def test_validate_server_id_ok():
    assert validate_server_id("br-main_01.v2") == "br-main_01.v2"


@pytest.mark.parametrize("bad", ["", " ../x", "a/b", "a b", "..", ".hidden?no", "a"*200, "Ç"])
def test_validate_server_id_bad(bad):
    with pytest.raises(ValueError):
        validate_server_id(bad)


@pytest.mark.parametrize(
    "p,expected",
    [
        ("BepInEx/plugins/a.dll", "BepInEx/plugins/a.dll"),
        ("BepInEx/config/server.cfg", "BepInEx/config/server.cfg"),
    ],
)
def test_safe_relpath_ok(p, expected):
    assert safe_relpath(p).as_posix() == expected


@pytest.mark.parametrize(
    "bad",
    [
        "", " ", "../x", "BepInEx/../../x", "/etc/passwd", "C:/Windows/x", "C:\\x",
        "BepInEx\\plugins\\x.dll", "..", ".", "a/./b", "a//b/..", "\0x", "a/\0b",
    ],
)
def test_safe_relpath_rejects_traversal_and_abs(bad):
    with pytest.raises(ValueError):
        safe_relpath(bad)


def test_resolve_under_root_ok(tmp_path: Path):
    root = tmp_path / "profile"
    root.mkdir()
    got = resolve_under_root(root, "BepInEx/plugins/mod.dll")
    assert got == root.resolve() / "BepInEx/plugins/mod.dll"


def test_resolve_under_root_blocks_symlink_escape(tmp_path: Path):
    root = tmp_path / "profile"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    # symlink inside root pointing outside
    link = root / "BepInEx"
    link.mkdir(parents=True)
    escape = link / "escape"
    escape.symlink_to(outside)
    # resolving a path through the symlink must be rejected
    with pytest.raises(ValueError):
        resolve_under_root(root, "BepInEx/escape/pwn.txt")
