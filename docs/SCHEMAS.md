# Esquemas JSON

## 1) `servers.json` (catálogo local)
Lista de servidores conhecidos. **Senhas**: evitar texto puro; preferir referência (ex.: entrada no keyring) ou deixar vazio e pedir no momento.

```json
{
  "schema_version": 1,
  "servers": [
    {
      "id": "br-main-01",
      "name": "BR Main",
      "host": "play.example.com",
      "port": 2456,
      "password_env": null,
      "manifest_url": "https://example.com/valheim/br-main-01/manifest.json",
      "enabled": true,
      "is_target": true,
      "last_character": "Anthero",
      "notes": "servidor principal"
    }
  ]
}
```

Campos:
- `id` (string, slug `[a-z0-9._-]`, único): chave do state/perfil.
- `enabled` (bool): participa do sync.
- `is_target` (bool): alvo do "Entrar agora" (no máx. 1 true).
- `last_character` (string|null): último personagem usado nesse servidor.

## 2) `manifest.json` (remoto, por servidor)
Descreve **apenas** os arquivos gerenciados pelo servidor.

```json
{
  "schema_version": 1,
  "server_id": "br-main-01",
  "name": "BR Main Modpack",
  "version": "2026.12.15-1",
  "files": [
    {
      "path": "BepInEx/plugins/ExampleMod/ExampleMod.dll",
      "url": "https://example.com/valheim/br-main-01/files/ExampleMod.dll",
      "sha256": "<64-hex>",
      "size": 123456,
      "mode": "managed"
    }
  ]
}
```

Regras:
- `path` é **relativo ao perfil do servidor**; proibido absoluto, `..`, `\`, drive letters.
- `sha256` obrigatório (hex minúsculo, 64 chars) e validado antes de aplicar.
- `mode: "managed"` (default) = arquivo sob controle do state (elegível a remoção quando sair do manifest).

## 3) `state_<server_id>.json` (local, por servidor)
Rastreia o que o gerenciador instalou. **Fonte da verdade para remoção**.

```json
{
  "schema_version": 1,
  "server_id": "br-main-01",
  "manifest_version": "2026.12.15-1",
  "last_sync": "2026-12-15T13:45:00Z",
  "managed_files": {
    "BepInEx/plugins/ExampleMod/ExampleMod.dll": {
      "sha256": "<64-hex>",
      "size": 123456,
      "installed_at": "2026-12-15T13:45:00Z",
      "source_url": "https://example.com/valheim/br-main-01/files/ExampleMod.dll"
    }
  }
}
```

Regras:
- Só contém arquivos que o gerenciador instalou.
- Remoção segura = `set(state.managed_files) - set(manifest.files)` (interseção por path) e **nunca** fora disso.

## 4) `launch_intent.json` (local, one-shot)
Gravado pelo launcher antes de abrir o jogo; consumido e apagado pelo companion mod.

```json
{
  "schema_version": 1,
  "nonce": "7f6c2e2c-9d7d-4e2a-a2b1-2f0d1e6b0c11",
  "created_at": "2026-12-15T13:50:00Z",
  "server": {
    "id": "br-main-01",
    "name": "BR Main",
    "host": "play.example.com",
    "port": 2456,
    "password_hint": "keyring:vmms/br-main-01"
  },
  "last_character": "Anthero",
  "action": "connect"
}
```

Regras:
- One-shot: companion mod deve apagar/invalida-lo após consumir.
- Launcher ignora/limpa intents `stale` (ex.: > 10 min) para não reaplicar em boot normal.
- Não armazenar senha em texto puro; usar hint/referência.
