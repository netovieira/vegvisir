# Design

Surface: pre-launcher desktop window (Windows + Ubuntu/Steam Proton). Mode: Operate.

## Direction
THESIS: A calm rune-lit operations board, not a game launcher clone or a generic mod list; server ownership and safety must be legible at a glance.

OWN-WORLD: Dark slate ground (`#101a1e`), pale rune ink (`#d8e6e8`), teal selection lamp (`#72d2b8`) used only for selection/live state, amber (`#e6b860`) for warnings. Compact tabular rows, clear separators, one carved vertical selection mark. The world contributes typography, palette, density and one signature move; controls stay native ttk.

STORY: The player scans the server board, sees enabled/sync state and last character, syncs, reviews managed removals, then presses Entrar agora.

FIRST VIEWPORT: Top status strip (platform, Steam, Valheim and intent state); left server list with checkbox/target/character/status columns; right detail pane with character selector, manifest/state summary and log; bottom action bar with Sincronizar selecionados, Definir alvo and the primary Entrar agora.

FORM: Nordic rune board (surface concept round, dealt hand index 6; seed `195029c9dba17878`).

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance.

## Implementation notes
- Implemented in `src/vmms/ui/app.py` with Python `tkinter/ttk` (stdlib, cross-platform).
- The visual-generation service returned `Invalid credential`; no shipping rasters were produced. The UI is code-led from the approved wireframe direction.

## Status
Code-led build; visual finish review pending because no browser/raster capture tool is available in this environment for a tkinter window.
