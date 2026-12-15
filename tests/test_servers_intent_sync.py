import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from vmms.launch_intent import LaunchIntent, consume_launch_intent, make_intent, read_launch_intent, write_launch_intent
from vmms.servers import Server, ServerCatalog, load_servers, save_servers
from vmms.sync import sync_server


def test_server_catalog_one_target(tmp_path: Path):
    cat = ServerCatalog(servers=[
        Server(id="a", name="A", host="a", port=2456, manifest_url="https://x/a.json", is_target=True),
        Server(id="b", name="B", host="b", port=2456, manifest_url="https://x/b.json"),
    ])
    p = tmp_path / "servers.json"
    save_servers(cat, p)
    got = load_servers(p)
    assert got.target and got.target.id == "a"
    got.set_target("b")
    save_servers(got, p)
    assert load_servers(p).target.id == "b"


def test_catalog_rejects_two_targets():
    with pytest.raises(ValueError):
        ServerCatalog.from_dict({"schema_version": 1, "servers": [
            {"id":"a","name":"A","host":"a","port":2456,"manifest_url":"https://x/a","is_target":True},
            {"id":"b","name":"B","host":"b","port":2456,"manifest_url":"https://x/b","is_target":True},
        ]})


def test_intent_basic(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("vmms.launch_intent.intent_paths", lambda: [tmp_path / "runtime" / "launch_intent.json"])
    server = Server(id="a", name="A", host="host", port=2456, manifest_url="https://x/a")
    intent = make_intent(server, "Hero")
    paths = write_launch_intent(intent)
    assert paths and read_launch_intent() is not None
    got = consume_launch_intent(archive=True)
    assert got and got.last_character == "Hero"
    assert not paths[0].exists()
    assert (paths[0].parent / "launch_intent.consumed.json").exists()


def test_sync_download_verify_and_safe_remove(tmp_path: Path):
    payload = b"mod-bytes"
    sha = hashlib.sha256(payload).hexdigest()
    manifest = {
        "schema_version": 1, "server_id": "srv1", "version": "v2",
        "files": [{"path":"BepInEx/plugins/A.dll", "sha256":sha, "size":len(payload)}],
    }

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.endswith("manifest.json"):
                body = json.dumps(manifest).encode()
            elif self.path.endswith("A.dll"):
                body = payload
            else:
                self.send_response(404); self.end_headers(); return
            self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        def log_message(self, *_args):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"

    manifest["files"][0]["url"] = base + "/A.dll"
    profile = tmp_path / "profile"
    state = tmp_path / "state.json"
    cache = tmp_path / "cache"
    result = sync_server("srv1", base + "/manifest.json", profile, state, cache)
    assert result.installed == ["BepInEx/plugins/A.dll"]
    assert (profile / "BepInEx/plugins/A.dll").read_bytes() == payload

    # hash mismatch must fail and not corrupt installed file
    manifest["files"][0]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="SHA-256"):
        sync_server("srv1", base + "/manifest.json", profile, state, cache)
    assert (profile / "BepInEx/plugins/A.dll").read_bytes() == payload
    srv.shutdown()
