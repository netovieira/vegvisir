# ValheimLaunchIntent (BepInEx companion mod)

Companion BepInEx plugin for `vm-mod-server-updater`. It runs **inside Valheim**, reads the one-shot `launch_intent.json` written by the Python pre-launcher, attempts to auto-connect to the target server (and best-effort pre-select the last character), then **consumes the intent file** so normal game launches are unaffected.

This mod is intentionally **best-effort**: the launcher must work even when this mod is not installed, and this mod must never break the game if Valheim APIs change.

## What it does

1. On plugin `Awake`, looks for `launch_intent.json` in:
   - `%APPDATA%/vm-mod-server-updater/runtime/launch_intent.json` (Windows / Proton via `SpecialFolder.ApplicationData`) — **primary**
   - `$APPDATA/...` and `$XDG_DATA_HOME/...` env fallbacks
   - `~/.local/share/vm-mod-server-updater/runtime/launch_intent.json` (native Linux fallback)
   - `LocalApplicationData` fallback
2. Parses and validates the intent:
   - `schema_version == 1`
   - `action == "connect"`
   - `nonce` present
   - `created_at` valid ISO-8601 and not stale (> 15 minutes => discarded)
   - valid `server.host` and `server.port`
3. **Consumes the intent immediately after validation** (delete, or move to `launch_intent.consumed-<timestamp>.json`, or truncate as last resort). This happens before applying, so crashes/mismatches can't cause loops.
4. Best-effort applies the intent:
   - pre-selects `last_character` by scanning Valheim profile lists via reflection (`FejdStartup` / profile APIs) — **extension point** in `CharacterSelector.cs`
   - attempts to join `server.host:server.port` via reflection (`ZSteamMatchmaking`, `FejdStartup`, `ServerJoinData` shapes)
5. Retries for a short window (menus/singletons may not be ready at plugin load), then gives up safely.

## What it does NOT do

- It **never logs passwords** and never applies `password_hint`. The hint is a launcher/UI reference (e.g. `keyring:...`), not a secret.
- It does not modify saves, profiles on disk, or server configs.
- It does not hard-depend on a specific Valheim version; reflection misses are logged and ignored.
- It does not guarantee character auto-select or auto-join on every Valheim version (APIs change). When it can't hook an API, it logs clearly and leaves the game usable.

## Install (end user)

1. Install [BepInEx 5.x](https://docs.bepinex.dev/articles/user_guide/installation/index.html) for Valheim (Windows or Proton/Linux).
2. Build this mod (see below) or drop the compiled `ValheimLaunchIntent.dll` into:
   - Windows: `Valheim/BepInEx/plugins/`
   - Linux/Proton: `<steam>/steamapps/compatdata/892970/pfx/drive_c/users/steamuser/AppData/LocalLow/IronGate/Valheim/` is NOT the plugins dir; use the game folder: `Valheim/BepInEx/plugins/`
3. Launch Valheim through `vm-mod-server-updater` ("Entrar agora"). The launcher writes the intent; the mod consumes it.

## Build

Prereqs: .NET SDK 6+ (builds `net472` target via reference assemblies) or a compatible Mono/Framework targeting pack.

```bash
cd companion-mod/ValheimLaunchIntent
dotnet restore
dotnet build -c Release
```

Output: `bin/Release/net472/ValheimLaunchIntent.dll`

Notes:
- The `.csproj` uses `BepInEx.BaseLib`/`BepInEx.Core` from the BepInEx NuGet feed (`NuGet.config`) and `UnityEngine.Modules` for compile-time Unity types.
- The code uses reflection for Valheim game types, so **no game DLLs are required** to compile.
- Optional: to compile against real game assemblies, pass `-p:ValheimManagedDir=/path/to/Valheim/valheim_Data/Managed` (adds a reference to `assembly_valheim.dll`; not required).

## Project layout

- `src/Plugin.cs` — BepInEx entrypoint; lifecycle, retries, safe logging.
- `src/LaunchIntent.cs` — intent model + minimal JSON parser (no external JSON dep).
- `src/IntentLocator.cs` — path resolution (Windows/Proton/Linux), validation, consume/delete/move.
- `src/CharacterSelector.cs` — **explicit extension point** for character pre-selection (reflection, multiple heuristics).
- `src/ServerJoiner.cs` — reflection-based join strategies (`ZSteamMatchmaking`, `FejdStartup`, `ServerJoinData` struct shapes).
- `src/ValheimReflection.cs` — small reflection helpers.

## Compatibility / limitations (honest)

- Tested against the **schema** in `docs/LAUNCH_INTENT.example.json` (this repo). Real Valheim API coverage depends on game version; reflection strategies target common 0.2xx shapes (`FejdStartup`, `ZSteamMatchmaking.QueueServerJoin`, `ServerJoinData`).
- **Character pre-selection** is best-effort: it works only when the main-menu profile list is exposed with recognizable field names. If it fails, the user picks the character manually; the join may still be attempted.
- **Auto-join** is best-effort: Valheim's join flow has changed across versions (direct host:port, ServerJoinData, matchmaking). The mod tries several signatures. If none match, it logs the failure and does not retry forever.
- **Password**: the mod does not type or submit server passwords (the intent carries only a `password_hint`). Auto-join may land on the password prompt; this is expected/safe.
- **Proton/Linux**: because the plugin runs inside the Windows Unity process under Proton, `SpecialFolder.ApplicationData` resolves to the Wine/Proton prefix (`C:\Users\steamuser\AppData\Roaming`), which is the right place when the launcher also wrote there. The native Linux `~/.local/share/...` path is checked as a fallback.

## Safety / security

- Never logs secrets (password, password_hint value is only reported as present/absent).
- Stale intents (> 15 min) are discarded.
- Invalid/unsupported intents are discarded.
- Intent is consumed on parse error too (prevents a broken file from looping).
- All reflection calls are caught; failures are non-fatal.

## Manual test checklist

- Place a valid `launch_intent.json` at the primary path, start Valheim with the plugin installed, confirm log shows "Intent accepted and consumed" and the file is removed/moved.
- Place a stale intent (created_at older than 15 min) and confirm it is rejected + consumed.
- Place an intent with `action != connect` and confirm it is rejected + consumed.
- Start Valheim normally with no intent file and confirm the plugin logs "No launch intent" and does nothing.
- Confirm no password value appears in the BepInEx log.
