---
version: 1
slug: "src-vmms-ui-app-py"
primary_target: "src/vmms/ui/app.py"
related_targets: []
---

# Surface: pre-launcher desktop window

Scope: primary pre-launcher window (Windows + Ubuntu/Proton). Mode: Operate. Audience: Valheim player/admin syncing mods for multiple servers before clicking Play in Steam.

Job: see every configured server, choose which servers sync, mark the target for "Entrar agora", understand what changed/what will be removed, and launch safely without touching manual mods.

Proof: servers.json rows with enabled/is_target/last_character; manifest/state per server; a visible "managed removals" list and a persistent "manual mods untouched" rule; Steam interception hook instructions.

Selected direction (locked card: Nordic rune board): dark slate shell, one carved rune-like teal accent used only for selection/live state, amber for warning/stale, lamp-clear status. Top status strip, server list with checkboxes on the left, detail/manifest delta on the right, bottom actions Sync selected / Entrar agora. Standard native ttk controls; the world contributes only type, palette, density and the selection lamp.

Scope/boundary: deliver working GUI + backend for sync/launch; never delete unmanaged files; no password plaintext; launch via Steam interception (Steam "Jogar" opens this window instead of game).

States: empty catalog, first-run missing servers.json, disabled server, target missing, syncing progress, success with removals, manifest error/hash mismatch, character unknown, stale launch_intent.

Constraints: Python stdlib/tkinter; Windows + Linux; deterministic paths per platform; companion BepInEx C# consumes launch_intent one-shot.

Direction contract:
- THESIS: A calm rune-lit operations board, not a game launcher clone or a generic mod list; the board makes server ownership and safety legible.
- OWN-WORLD: Dark slate ground (#101a1e), pale rune ink (#d8e6e8), teal selection lamp (#72d2b8), amber warning (#e6b860); compact rows, tabular figures, one carved vertical selection mark.
- STORY: The player scans server rows, sees which are enabled and which is target, syncs, reviews removals, then presses Entrar agora.
- FIRST VIEWPORT: Status strip at top (platform/Valheim/intent state), server list occupying ~2/3 width with enabled checkbox/target radio/last character, right detail pane with manifest version and managed-file counts, bottom action bar with Sync selected and Entrar agora.
- FORM: Chosen from the dealt surface hand (index 6); seed:195029c9dba17878.
- FINISH: "unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance"

Open decisions: auto-connect/personagem via C# hooks (best effort; launcher supplies intent/last_character).
