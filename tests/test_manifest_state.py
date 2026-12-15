import json
from pathlib import Path

import pytest

from vmms.manifest import Manifest, ManifestFile, load_manifest, save_manifest
from vmms.state import ServerState, compute_removals, load_state, safe_remove_managed, save_state


def make_manifest(files):
    return Manifest.from_dict(
        {
            "schema_version": 1,
            "server_id": "srv1",
            "version": "v1",
            "files": files,
        }
    )


def test_manifest_rejects_bad_paths_and_hash():
    with pytest.raises(ValueError):
        make_manifest([{"path": "../evil.dll", "sha256": "a" * 64, "size": 1}])
    with pytest.raises(ValueError):
        make_manifest([{"path": "/abs.dll", "sha256": "a" * 64, "size": 1}])
    with pytest.raises(ValueError):
        make_manifest([{"path": "BepInEx\\x.dll", "sha256": "a" * 64, "size": 1}])
    with pytest.raises(ValueError):
        make_manifest([{"path": "ok.dll", "sha256": "ZZZ", "size": 1}])
    with pytest.raises(ValueError):
        make_manifest([{"path": "ok.dll", "sha256": "a" * 64, "size": -1}])


def test_manifest_roundtrip(tmp_path: Path):
    m = make_manifest(
        [{"path": "BepInEx/plugins/A.dll", "sha256": "a" * 64, "size": 10, "url": "https://x/A.dll"}]
    )
    p = tmp_path / "manifest.json"
    save_manifest(m, p)
    m2 = load_manifest(p)
    assert m2.server_id == "srv1"
    assert m2.files[0].path == "BepInEx/plugins/A.dll"
    assert m2.get("BepInEx/plugins/A.dll").size == 10


def test_state_roundtrip(tmp_path: Path):
    st = ServerState.from_dict(
        {
            "schema_version": 1,
            "server_id": "srv1",
            "manifest_version": "v1",
            "managed_files": {
                "BepInEx/plugins/A.dll": {"sha256": "b" * 64, "size": 5},
            },
        }
    )
    p = tmp_path / "state_srv1.json"
    save_state(st, p)
    st2 = load_state(p)
    assert st2.server_id == "srv1"
    assert "BepInEx/plugins/A.dll" in st2.managed_files
    assert st2.managed_files["BepInEx/plugins/A.dll"].size == 5


def test_state_rejects_bad_path():
    with pytest.raises(ValueError):
        ServerState.from_dict(
            {
                "schema_version": 1,
                "server_id": "srv1",
                "managed_files": {"../evil.dll": {"sha256": "b" * 64, "size": 1}},
            }
        )


def test_compute_removals_only_managed_missing_from_manifest():
    state = ServerState.from_dict(
        {
            "schema_version": 1,
            "server_id": "srv1",
            "managed_files": {
                "BepInEx/plugins/Old.dll": {"sha256": "1" * 64, "size": 1},
                "BepInEx/plugins/Keep.dll": {"sha256": "2" * 64, "size": 1},
            },
        }
    )
    manifest = make_manifest([{"path": "BepInEx/plugins/Keep.dll", "sha256": "2" * 64, "size": 1}])
    assert compute_removals(state, manifest) == ["BepInEx/plugins/Old.dll"]


def test_safe_remove_only_managed_never_user_mods(tmp_path: Path):
    profile = tmp_path / "profile"
    (profile / "BepInEx/plugins").mkdir(parents=True)
    # managed (tracked) file that will be removed because it's not in manifest
    managed_old = profile / "BepInEx/plugins/OldManaged.dll"
    managed_old.write_text("old")
    # managed (tracked) file that stays
    managed_keep = profile / "BepInEx/plugins/KeepManaged.dll"
    managed_keep.write_text("keep")
    # UNMANAGED user file (not in state) that must NEVER be deleted even if not in manifest
    user_mod = profile / "BepInEx/plugins/UserManualMod.dll"
    user_mod.write_text("user")
    # UNMANAGED user file in a dir that happens to share name; must remain
    user_cfg = profile / "BepInEx/config/user.cfg"
    user_cfg.parent.mkdir(parents=True, exist_ok=True)
    user_cfg.write_text("cfg")

    state = ServerState.from_dict(
        {
            "schema_version": 1,
            "server_id": "srv1",
            "managed_files": {
                "BepInEx/plugins/OldManaged.dll": {"sha256": "1" * 64, "size": 3},
                "BepInEx/plugins/KeepManaged.dll": {"sha256": "2" * 64, "size": 4},
            },
        }
    )
    manifest = make_manifest([{"path": "BepInEx/plugins/KeepManaged.dll", "sha256": "2" * 64, "size": 4}])

    removed = safe_remove_managed(profile, state, manifest)

    assert removed == ["BepInEx/plugins/OldManaged.dll"]
    assert not managed_old.exists()
    assert managed_keep.exists()
    # user files untouched
    assert user_mod.exists()
    assert user_cfg.exists()
    # state updated
    assert "BepInEx/plugins/OldManaged.dll" not in state.managed_files
    assert "BepInEx/plugins/KeepManaged.dll" in state.managed_files


def test_safe_remove_refuses_non_empty_managed_dir(tmp_path: Path):
    profile = tmp_path / "profile"
    managed_dir = profile / "BepInEx/plugins/OldDir"
    managed_dir.mkdir(parents=True)
    # unknown file inside a tracked dir -> refuse to delete recursively
    (managed_dir / "user_leftover.txt").write_text("x")
    state = ServerState.from_dict(
        {
            "schema_version": 1,
            "server_id": "srv1",
            "managed_files": {"BepInEx/plugins/OldDir": {"sha256": "3" * 64, "size": 0}},
        }
    )
    manifest = make_manifest([])
    with pytest.raises(OSError):
        safe_remove_managed(profile, state, manifest)
    assert (managed_dir / "user_leftover.txt").exists()


def test_safe_remove_blocks_symlink_escape(tmp_path: Path):
    profile = tmp_path / "profile"
    outside = tmp_path / "outside"
    (profile / "BepInEx/plugins").mkdir(parents=True)
    outside.mkdir()
    victim = outside / "victim.txt"
    victim.write_text("dont delete")
    # symlink inside profile pointing outside
    link = profile / "BepInEx/plugins/escape"
    link.symlink_to(outside)

    state = ServerState.from_dict(
        {
            "schema_version": 1,
            "server_id": "srv1",
            "managed_files": {"BepInEx/plugins/escape/victim.txt": {"sha256": "4" * 64, "size": 1}},
        }
    )
    manifest = make_manifest([])
    with pytest.raises(ValueError):
        safe_remove_managed(profile, state, manifest)
    assert victim.exists()


def test_server_id_mismatch_rejected(tmp_path: Path):
    profile = tmp_path / "profile"
    profile.mkdir()
    state = ServerState.from_dict({"schema_version": 1, "server_id": "a", "managed_files": {}})
    manifest = make_manifest([])
    manifest = Manifest.from_dict({"schema_version": 1, "server_id": "b", "files": []})
    with pytest.raises(ValueError):
        safe_remove_managed(profile, state, manifest)
