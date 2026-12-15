from __future__ import annotations

import queue
import threading
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any

from ..characters import detect_characters
from ..config import AppConfig
from ..installations import discover_valheim_installations
from ..launcher import apply_profile, enter_now, steam_launch_options
from ..launch_intent import read_launch_intent
from ..platform import (
    VALHEIM_APPID,
    cache_dir,
    is_linux,
    is_windows,
    profile_root,
    servers_path,
    state_path,
    steam_executable,
    valheim_install_dir,
)
from ..servers import ServerCatalog, load_servers, save_servers
from ..sync import sync_server

PALETTE = {
    "bg": "#101a1e",
    "panel": "#14242a",
    "panel2": "#182a31",
    "ink": "#d8e6e8",
    "muted": "#8fa7ad",
    "teal": "#72d2b8",
    "amber": "#e6b860",
    "red": "#e2776b",
    "line": "#2a4149",
}


@dataclass
class UiEvent:
    kind: str
    payload: Any


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("vm-mod-server-updater — Pre-Launcher")
        self.geometry("1180x720")
        self.minsize(980, 620)
        self.configure(bg=PALETTE["bg"])
        self.queue: queue.Queue[UiEvent] = queue.Queue()
        self.catalog: ServerCatalog | None = None
        self._busy = False
        self._selected_id: str | None = None
        self._build_style()
        self._build_layout()
        self._load_catalog()
        self.after(120, self._pump)

    def _build_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background=PALETTE["bg"])
        style.configure("Panel.TFrame", background=PALETTE["panel"])
        style.configure("Panel2.TFrame", background=PALETTE["panel2"])
        style.configure("TLabel", background=PALETTE["bg"], foreground=PALETTE["ink"], font=("Segoe UI", 10))
        style.configure("Panel.TLabel", background=PALETTE["panel"], foreground=PALETTE["ink"], font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background=PALETTE["panel"], foreground=PALETTE["muted"], font=("Segoe UI", 9))
        style.configure("Title.TLabel", background=PALETTE["bg"], foreground=PALETTE["ink"], font=("Segoe UI Semibold", 16))
        style.configure("Status.TLabel", background=PALETTE["panel"], foreground=PALETTE["muted"], font=("Segoe UI", 9))
        style.configure("TButton", background=PALETTE["panel2"], foreground=PALETTE["ink"], padding=8)
        style.map("TButton", background=[("active", PALETTE["line"])])
        style.configure("Primary.TButton", background=PALETTE["teal"], foreground=PALETTE["bg"], font=("Segoe UI Semibold", 10))
        style.map("Primary.TButton", background=[("active", "#8fe0c8")])
        style.configure("Danger.TButton", background=PALETTE["red"], foreground=PALETTE["bg"])
        style.configure("TCheckbutton", background=PALETTE["panel"], foreground=PALETTE["ink"])
        style.configure("Treeview", background=PALETTE["panel2"], fieldbackground=PALETTE["panel2"], foreground=PALETTE["ink"], rowheight=30, borderwidth=0)
        style.configure("Treeview.Heading", background=PALETTE["panel"], foreground=PALETTE["muted"], font=("Segoe UI", 9, "bold"))
        style.map("Treeview", background=[("selected", PALETTE["line"])])
        style.configure("Vertical.TScrollbar", background=PALETTE["panel"], troughcolor=PALETTE["bg"])

    def _build_layout(self) -> None:
        # Top status strip
        top = ttk.Frame(self, style="Panel.TFrame", padding=(16, 10))
        top.pack(fill="x")
        ttk.Label(top, text="vm-mod-server-updater", style="Title.TLabel").pack(side="left")
        self.status_label = ttk.Label(top, text="", style="Status.TLabel")
        self.status_label.pack(side="left", padx=18)
        ttk.Button(top, text="Configurar Steam", command=self._configure_steam).pack(side="right", padx=4)
        ttk.Button(top, text="Instalação Valheim", command=self._choose_valheim).pack(side="right", padx=4)

        main = ttk.Frame(self, padding=(12, 12))
        main.pack(fill="both", expand=True)
        main.columnconfigure(0, weight=3)
        main.columnconfigure(1, weight=2)
        main.rowconfigure(0, weight=1)

        left = ttk.Frame(main, style="Panel.TFrame", padding=10)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left.rowconfigure(1, weight=1)
        left.columnconfigure(0, weight=1)

        hdr = ttk.Frame(left, style="Panel.TFrame")
        hdr.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(hdr, text="Servidores", style="Panel.TLabel", font=("Segoe UI Semibold", 12)).pack(side="left")
        ttk.Button(hdr, text="Adicionar", command=self._add_server).pack(side="right")

        columns = ("name", "enabled", "target", "character", "status")
        self.tree = ttk.Treeview(left, columns=columns, show="headings", selectmode="browse")
        for col, text, width in [
            ("name", "Servidor", 220),
            ("enabled", "Sync", 70),
            ("target", "Alvo", 70),
            ("character", "Personagem", 140),
            ("status", "Estado", 160),
        ]:
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor="w")
        self.tree.grid(row=1, column=0, sticky="nsew")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Double-1>", self._on_double_click)
        scroll = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        scroll.grid(row=1, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scroll.set)

        right = ttk.Frame(main, style="Panel.TFrame", padding=12)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)

        ttk.Label(right, text="Detalhes do servidor", style="Panel.TLabel", font=("Segoe UI Semibold", 12)).grid(row=0, column=0, sticky="w", pady=(0, 10))
        self.detail_name = ttk.Label(right, text="—", style="Panel.TLabel", font=("Segoe UI Semibold", 14))
        self.detail_name.grid(row=1, column=0, sticky="w")
        self.detail_meta = ttk.Label(right, text="", style="Muted.TLabel", justify="left")
        self.detail_meta.grid(row=2, column=0, sticky="w", pady=(4, 10))

        ttk.Label(right, text="Personagem", style="Panel.TLabel").grid(row=3, column=0, sticky="w")
        self.char_var = tk.StringVar()
        self.char_combo = ttk.Combobox(right, textvariable=self.char_var, state="normal")
        self.char_combo.grid(row=4, column=0, sticky="ew", pady=(2, 10))

        ttk.Label(right, text="Manifesto / estado", style="Panel.TLabel").grid(row=5, column=0, sticky="w")
        self.manifest_text = tk.Text(right, height=8, bg=PALETTE["panel2"], fg=PALETTE["ink"], insertbackground=PALETTE["ink"], relief="flat", font=("Consolas", 9))
        self.manifest_text.grid(row=6, column=0, sticky="nsew", pady=(2, 10))
        right.rowconfigure(6, weight=1)

        ttk.Label(right, text="Log", style="Panel.TLabel").grid(row=7, column=0, sticky="w")
        self.log_text = tk.Text(right, height=6, bg=PALETTE["panel2"], fg=PALETTE["muted"], insertbackground=PALETTE["ink"], relief="flat", font=("Consolas", 9))
        self.log_text.grid(row=8, column=0, sticky="nsew")
        right.rowconfigure(8, weight=1)

        bottom = ttk.Frame(self, style="Panel.TFrame", padding=(12, 10))
        bottom.pack(fill="x")
        self.sync_button = ttk.Button(bottom, text="Sincronizar selecionados", command=self._sync_selected)
        self.sync_button.pack(side="left", padx=(0, 8))
        self.enter_button = ttk.Button(bottom, text="Entrar agora", style="Primary.TButton", command=self._enter_now)
        self.enter_button.pack(side="left", padx=(0, 8))
        ttk.Button(bottom, text="Definir alvo", command=self._set_target).pack(side="left", padx=(0, 8))
        ttk.Button(bottom, text="Steam launch options", command=self._show_steam_options).pack(side="left")
        self.progress = ttk.Progressbar(bottom, mode="indeterminate", length=160)
        self.progress.pack(side="right")

    def _load_catalog(self) -> None:
        p = servers_path()
        if p.exists():
            self.catalog = load_servers(p)
        else:
            self.catalog = ServerCatalog()
            save_servers(self.catalog, p)
            self._log(f"servers.json criado em {p}")
        self._refresh()
        self._update_status()
        self._ensure_valheim_selected()

    def _ensure_valheim_selected(self) -> None:
        cfg = AppConfig.load()
        if cfg.valheim_dir and Path(cfg.valheim_dir).exists():
            return
        found = discover_valheim_installations()
        if len(found) == 1:
            cfg.valheim_dir = str(found[0].path)
            cfg.steam_store = found[0].store
            cfg.save()
            self._log(f"Valheim detectado: {found[0].path}")
            self._update_status()
            return
        if len(found) > 1:
            messagebox.showwarning(
                "Selecione o Valheim",
                "Mais de uma instalação do Valheim foi encontrada. Selecione qual usar (obrigatório para evitar aplicar mods na instalação errada).",
            )
            self._choose_valheim()

    def _refresh(self) -> None:
        assert self.catalog is not None
        for item in self.tree.get_children():
            self.tree.delete(item)
        for s in self.catalog.servers:
            stp = state_path(s.id)
            status = "sem state"
            if stp.exists():
                status = "sincronizado"
            self.tree.insert(
                "",
                "end",
                iid=s.id,
                values=(
                    s.name,
                    "✓" if s.enabled else "—",
                    "●" if s.is_target else "—",
                    s.last_character or "—",
                    status,
                ),
            )
        self._update_status()

    def _on_select(self, _event: Any) -> None:
        sel = self._selected()
        if not sel or self.catalog is None:
            return
        self._selected_id = sel
        server = next((s for s in self.catalog.servers if s.id == sel), None)
        if not server:
            return
        self.detail_name.configure(text=server.name)
        self.detail_meta.configure(text=f"{server.host}:{server.port}\n{server.manifest_url}")
        chars = [c.name for c in detect_characters()]
        if server.last_character and server.last_character not in chars:
            chars.insert(0, server.last_character)
        self.char_combo.configure(values=chars)
        self.char_var.set(server.last_character or (chars[0] if chars else ""))

        lines: list[str] = []
        stp = state_path(server.id)
        if stp.exists():
            import json
            data = json.loads(stp.read_text(encoding="utf-8"))
            lines.append(f"manifest_version: {data.get('manifest_version')}")
            lines.append(f"managed_files: {len(data.get('managed_files', {}))}")
            lines.append(f"last_sync: {data.get('last_sync')}")
        else:
            lines.append("Sem estado local. Rode o sync.")
        self.manifest_text.delete("1.0", "end")
        self.manifest_text.insert("1.0", "\n".join(lines))

    def _on_double_click(self, event: Any) -> None:
        row = self.tree.identify_row(event.y)
        col = self.tree.identify_column(event.x)
        if not row or self.catalog is None:
            return
        server = next((s for s in self.catalog.servers if s.id == row), None)
        if not server:
            return
        if col == "#2":
            server.enabled = not server.enabled
            save_servers(self.catalog, servers_path())
            self._refresh()
            self.tree.selection_set(row)
            self._on_select(None)
        elif col == "#3":
            self.catalog.set_target(row)
            save_servers(self.catalog, servers_path())
            self._refresh()
            self.tree.selection_set(row)
            self._on_select(None)

    def _selected(self) -> str | None:
        sel = self.tree.selection()
        return sel[0] if sel else None

    def _log(self, msg: str) -> None:
        self.log_text.insert("end", f"- {msg}\n")
        self.log_text.see("end")

    def _update_status(self) -> None:
        platform = "Windows" if is_windows() else ("Linux/Proton" if is_linux() else "Outro")
        steam = "Steam: sim" if steam_executable() else "Steam: não encontrado"
        valheim = "Valheim: sim" if valheim_install_dir() else "Valheim: defina VALHEIM_DIR"
        intent = "intent: ativo" if read_launch_intent() else "intent: limpo"
        self.status_label.configure(text=f"{platform} · {steam} · {valheim} · {intent}")

    def _pump(self) -> None:
        try:
            while True:
                ev = self.queue.get_nowait()
                if ev.kind == "sync-result":
                    r = ev.payload
                    self._log(f"sync {r.server_id}: {r.summary}")
                    if r.removed:
                        self._log(f"remoções gerenciadas: {', '.join(r.removed)}")
                    self._refresh()
                elif ev.kind == "sync-done":
                    self._busy = False
                    self.progress.stop()
                    self.sync_button.configure(state="normal")
                    self.enter_button.configure(state="normal")
                    self._log(f"sync concluído: {', '.join(ev.payload)}")
                    self._refresh()
                    self._update_status()
                elif ev.kind == "error":
                    self._busy = False
                    self.progress.stop()
                    self.sync_button.configure(state="normal")
                    self.enter_button.configure(state="normal")
                    messagebox.showerror("Erro", str(ev.payload))
                    self._log(f"ERRO: {ev.payload}")
                elif ev.kind == "info":
                    self._log(str(ev.payload))
        except queue.Empty:
            pass
        self.after(120, self._pump)

    def _sync_selected(self) -> None:
        if self._busy or self.catalog is None:
            return
        selected = [s for s in self.catalog.servers if s.enabled and (not self._selected() or s.id == self._selected())]
        if not selected:
            messagebox.showwarning("Sync", "Nenhum servidor habilitado/selecionado.")
            return
        self._busy = True
        self.progress.start(12)
        self.sync_button.configure(state="disabled")
        self.enter_button.configure(state="disabled")

        def worker() -> None:
            try:
                for s in selected:
                    self.queue.put(UiEvent("info", f"sincronizando {s.name} ({s.id})"))
                    sync_server(
                        server_id=s.id,
                        manifest_url=s.manifest_url,
                        profile_root=profile_root(s.id),
                        state_file=state_path(s.id),
                        cache_root=cache_dir() / "downloads",
                        progress=lambda m: self.queue.put(UiEvent("info", m)),
                    )
                self.queue.put(UiEvent("sync-done", [s.id for s in selected]))
            except Exception as e:
                self.queue.put(UiEvent("error", e))

        threading.Thread(target=worker, daemon=True).start()

    def _set_target(self) -> None:
        sel = self._selected()
        if not sel or self.catalog is None:
            return
        self.catalog.set_target(sel)
        save_servers(self.catalog, servers_path())
        self._refresh()
        self.tree.selection_set(sel)
        self._on_select(None)
        self._log(f"alvo definido: {sel}")

    def _enter_now(self) -> None:
        if self._busy or self.catalog is None:
            return
        target = self.catalog.target
        if not target:
            messagebox.showwarning("Entrar agora", "Defina um servidor alvo.")
            return
        character = self.char_var.get().strip() or target.last_character
        if not character:
            messagebox.showwarning("Entrar agora", "Selecione um personagem.")
            return
        if not messagebox.askyesno(
            "Entrar agora",
            f"Sincronizar/aplicar o perfil de {target.name} e abrir o Valheim via Steam como {character}?",
        ):
            return
        self._busy = True
        self.progress.start(12)
        self.sync_button.configure(state="disabled")
        self.enter_button.configure(state="disabled")

        def worker() -> None:
            try:
                if target.enabled:
                    sync_server(
                        server_id=target.id,
                        manifest_url=target.manifest_url,
                        profile_root=profile_root(target.id),
                        state_file=state_path(target.id),
                        cache_root=cache_dir() / "downloads",
                    )
                result = enter_now(open_game=True, character=character, sync_first=False)
                self.queue.put(UiEvent("info", f"intent gravada; deploy: {result['deploy']}"))
                self.queue.put(UiEvent("sync-done", [target.id]))
            except Exception as e:
                self.queue.put(UiEvent("error", e))

        threading.Thread(target=worker, daemon=True).start()

    def _add_server(self) -> None:
        messagebox.showinfo(
            "Adicionar servidor",
            "Edite servers.json ( aba Servidores ) ou use `vmms add-server` na CLI. JSON validado automaticamente.",
        )

    def _show_steam_options(self) -> None:
        opts = steam_launch_options()
        self.clipboard_clear()
        self.clipboard_append(opts)
        messagebox.showinfo(
            "Steam Launch Options",
            f"Cole isto em Steam → Valheim → Propriedades → Opções de inicialização:\n\n{opts}\n\nCopiado para a área de transferência.",
        )

    def _configure_steam(self) -> None:
        from ..steam_config import set_valheim_launch_options
        opts = steam_launch_options()
        results = set_valheim_launch_options(opts)
        lines = []
        for r in results:
            lines.append(f"[{'ok' if r.changed else 'info'}] {r.path}: {r.message}")
            if r.backup:
                lines.append(f"  backup: {r.backup}")
        messagebox.showinfo("Configurar Steam", "\n".join(lines) + "\n\nIMPORTANTE: feche a Steam antes para ela não sobrescrever.")
        self._update_status()

    def _choose_valheim(self) -> None:
        found = discover_valheim_installations()
        cfg = AppConfig.load()
        if not found:
            messagebox.showwarning("Valheim", "Nenhuma instalação do Valheim encontrada. Defina VALHEIM_DIR ou use a CLI: vmms set-valheim <caminho>.")
            return
        # simple picker dialog
        win = tk.Toplevel(self)
        win.title("Selecionar instalação do Valheim")
        win.configure(bg=PALETTE["bg"])
        win.geometry("900x320")
        ttk.Label(win, text="Selecione qual Valheim este gerenciador deve usar:", style="Panel.TLabel").pack(anchor="w", padx=12, pady=(12, 6))
        lb = tk.Listbox(win, bg=PALETTE["panel2"], fg=PALETTE["ink"], selectbackground=PALETTE["line"], height=min(10, len(found)))
        for inst in found:
            mark = " (selecionado)" if cfg.valheim_dir and str(inst.path) == cfg.valheim_dir else ""
            lb.insert("end", f"{inst.label}{mark}")
        lb.pack(fill="both", expand=True, padx=12, pady=6)
        if len(found) == 1:
            lb.selection_set(0)

        def confirm():
            sel = lb.curselection()
            if not sel:
                messagebox.showwarning("Valheim", "Selecione uma instalação.", parent=win)
                return
            inst = found[sel[0]]
            cfg.valheim_dir = str(inst.path)
            cfg.steam_store = inst.store
            cfg.save()
            self._log(f"Valheim selecionado: {inst.path}")
            self._update_status()
            win.destroy()

        ttk.Button(win, text="Usar esta instalação", style="Primary.TButton", command=confirm).pack(anchor="e", padx=12, pady=12)


def main() -> None:
    App().mainloop()


if __name__ == "__main__":
    main()
