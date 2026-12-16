from __future__ import annotations

import json
import queue
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import customtkinter as ctk
from PIL import Image
from tkinter import messagebox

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

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

PALETTE = {
    "bg": "#0f172a",
    "surface": "#1e293b",
    "surface_hover": "#334155",
    "panel": "#1e293b",
    "ink": "#f8fafc",
    "muted": "#94a3b8",
    "accent": "#d97706",
    "accent_hover": "#b45309",
    "success": "#22c55e",
    "warning": "#eab308",
    "danger": "#ef4444",
    "border": "#334155",
}

ASSETS_DIR = Path(__file__).resolve().parents[3] / "assets"


def _load_asset(name: str, size: tuple[int, int]) -> ctk.CTkImage | None:
    p = ASSETS_DIR / name
    if not p.exists():
        return None
    return ctk.CTkImage(light_image=Image.open(p), size=size)


@dataclass
class UiEvent:
    kind: str
    payload: Any


class App(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title("vm-mod-server-updater — Valheim Pre-Launcher")
        self.geometry("1280x800")
        self.minsize(1000, 650)
        self.configure(fg_color=PALETTE["bg"])

        self.queue: queue.Queue[UiEvent] = queue.Queue()
        self.catalog: ServerCatalog | None = None
        self._busy = False
        self._selected_id: str | None = None

        # Carregar assets
        self._logo_img = _load_asset("logo.png", (64, 64))
        self._icon_enter = _load_asset("icon_enter.png", (20, 20))
        self._icon_sync = _load_asset("icon_sync.png", (20, 20))
        self._icon_ok = _load_asset("icon_ok.png", (16, 16))
        self._icon_warn = _load_asset("icon_warn.png", (16, 16))
        self._icon_error = _load_asset("icon_error.png", (16, 16))

        self._build_layout()
        self._load_catalog()
        self.after(120, self._pump)

    def _build_layout(self) -> None:
        # Sidebar
        self.sidebar = ctk.CTkFrame(self, fg_color=PALETTE["surface"], width=280, corner_radius=0)
        self.sidebar.pack(side="left", fill="y", padx=0, pady=0)
        self.sidebar.pack_propagate(False)

        if self._logo_img:
            self._logo = ctk.CTkLabel(
                self.sidebar,
                image=self._logo_img,
                text="",
            )
        else:
            self._logo = ctk.CTkLabel(
                self.sidebar,
                text="VMMS",
                font=ctk.CTkFont(family="Segoe UI", size=32, weight="bold"),
                text_color=PALETTE["accent"],
            )
        self._logo.pack(pady=(32, 8))

        ctk.CTkLabel(
            self.sidebar,
            text="Valheim Pre-Launcher",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=PALETTE["ink"],
        ).pack(pady=(0, 24))

        self.server_scroll = ctk.CTkScrollableFrame(
            self.sidebar, fg_color="transparent", scrollbar_button_color=PALETTE["surface_hover"]
        )
        self.server_scroll.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        ctk.CTkButton(
            self.sidebar,
            text="+ Adicionar Servidor",
            fg_color=PALETTE["accent"],
            hover_color=PALETTE["accent_hover"],
            text_color=PALETTE["ink"],
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._add_server,
            height=40,
        ).pack(fill="x", padx=12, pady=(0, 12))

        ctk.CTkButton(
            self.sidebar,
            text="Configurar Steam",
            fg_color="transparent",
            hover_color=PALETTE["surface_hover"],
            border_width=1,
            border_color=PALETTE["border"],
            text_color=PALETTE["muted"],
            font=ctk.CTkFont(size=12),
            command=self._configure_steam,
            height=36,
        ).pack(fill="x", padx=12, pady=4)

        ctk.CTkButton(
            self.sidebar,
            text="Instalação Valheim",
            fg_color="transparent",
            hover_color=PALETTE["surface_hover"],
            border_width=1,
            border_color=PALETTE["border"],
            text_color=PALETTE["muted"],
            font=ctk.CTkFont(size=12),
            command=self._choose_valheim,
            height=36,
        ).pack(fill="x", padx=12, pady=(4, 24))

        # Main content
        self.main = ctk.CTkFrame(self, fg_color=PALETTE["bg"])
        self.main.pack(side="right", fill="both", expand=True, padx=24, pady=24)

        # Top bar
        top = ctk.CTkFrame(self.main, fg_color="transparent")
        top.pack(fill="x", pady=(0, 20))

        self.title_label = ctk.CTkLabel(
            top,
            text="Gerenciar Servidores",
            font=ctk.CTkFont(size=24, weight="bold"),
            text_color=PALETTE["ink"],
        )
        self.title_label.pack(side="left")

        self.status_label = ctk.CTkLabel(
            top,
            text="",
            font=ctk.CTkFont(size=12),
            text_color=PALETTE["muted"],
        )
        self.status_label.pack(side="right")

        # Content grid
        content = ctk.CTkFrame(self.main, fg_color="transparent")
        content.pack(fill="both", expand=True)
        content.columnconfigure(0, weight=3)
        content.columnconfigure(1, weight=2)
        content.rowconfigure(0, weight=1)

        # Left: server list
        self.left_panel = ctk.CTkFrame(content, fg_color=PALETTE["surface"], corner_radius=12)
        self.left_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        self.left_panel.rowconfigure(1, weight=1)
        self.left_panel.columnconfigure(0, weight=1)

        list_hdr = ctk.CTkFrame(self.left_panel, fg_color="transparent")
        list_hdr.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 12))
        list_hdr.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            list_hdr,
            text="Servidores",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=PALETTE["ink"],
        ).grid(row=0, column=0, sticky="w")

        self.server_list = ctk.CTkScrollableFrame(
            self.left_panel, fg_color="transparent", scrollbar_button_color=PALETTE["surface_hover"]
        )
        self.server_list.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 16))
        self.server_list.columnconfigure(0, weight=1)

        # Right: details
        self.right_panel = ctk.CTkFrame(content, fg_color=PALETTE["surface"], corner_radius=12)
        self.right_panel.grid(row=0, column=1, sticky="nsew")
        self.right_panel.columnconfigure(0, weight=1)

        self.detail_name = ctk.CTkLabel(
            self.right_panel,
            text="Selecione um servidor",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=PALETTE["ink"],
        )
        self.detail_name.pack(anchor="w", padx=24, pady=(24, 4))

        self.detail_meta = ctk.CTkLabel(
            self.right_panel,
            text="",
            font=ctk.CTkFont(size=13),
            text_color=PALETTE["muted"],
            justify="left",
        )
        self.detail_meta.pack(anchor="w", padx=24, pady=(0, 20))

        # Character
        ctk.CTkLabel(
            self.right_panel,
            text="Personagem",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=PALETTE["ink"],
        ).pack(anchor="w", padx=24, pady=(0, 6))

        self.char_var = ctk.StringVar()
        self.char_combo = ctk.CTkComboBox(
            self.right_panel,
            variable=self.char_var,
            values=[],
            font=ctk.CTkFont(size=13),
            button_color=PALETTE["accent"],
            button_hover_color=PALETTE["accent_hover"],
            dropdown_fg_color=PALETTE["surface"],
            dropdown_text_color=PALETTE["ink"],
            border_color=PALETTE["border"],
            height=36,
        )
        self.char_combo.pack(fill="x", padx=24, pady=(0, 20))

        # Manifest / state
        ctk.CTkLabel(
            self.right_panel,
            text="Estado do Servidor",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=PALETTE["ink"],
        ).pack(anchor="w", padx=24, pady=(0, 6))

        self.manifest_text = ctk.CTkTextbox(
            self.right_panel,
            font=ctk.CTkFont(family="Consolas", size=11),
            fg_color=PALETTE["panel"],
            text_color=PALETTE["ink"],
            border_color=PALETTE["border"],
            height=140,
        )
        self.manifest_text.pack(fill="x", padx=24, pady=(0, 20))

        # Log
        ctk.CTkLabel(
            self.right_panel,
            text="Log",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=PALETTE["ink"],
        ).pack(anchor="w", padx=24, pady=(0, 6))

        self.log_text = ctk.CTkTextbox(
            self.right_panel,
            font=ctk.CTkFont(family="Consolas", size=10),
            fg_color=PALETTE["panel"],
            text_color=PALETTE["muted"],
            border_color=PALETTE["border"],
            height=120,
        )
        self.log_text.pack(fill="both", expand=True, padx=24, pady=(0, 24))

        # Bottom actions
        bottom = ctk.CTkFrame(self.main, fg_color="transparent")
        bottom.pack(fill="x", pady=(12, 0))

        self.sync_button = ctk.CTkButton(
            bottom,
            text="Sincronizar Selecionados",
            image=self._icon_sync,
            compound="left",
            fg_color=PALETTE["surface"],
            hover_color=PALETTE["surface_hover"],
            border_width=1,
            border_color=PALETTE["border"],
            text_color=PALETTE["ink"],
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._sync_selected,
            height=44,
        )
        self.sync_button.pack(side="left", padx=(0, 12))

        self.enter_button = ctk.CTkButton(
            bottom,
            text="Entrar Agora",
            image=self._icon_enter,
            compound="left",
            fg_color=PALETTE["accent"],
            hover_color=PALETTE["accent_hover"],
            text_color=PALETTE["ink"],
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self._enter_now,
            height=44,
            width=180,
        )
        self.enter_button.pack(side="left", padx=(0, 12))

        self.set_target_button = ctk.CTkButton(
            bottom,
            text="Definir Alvo",
            fg_color="transparent",
            hover_color=PALETTE["surface_hover"],
            border_width=1,
            border_color=PALETTE["border"],
            text_color=PALETTE["muted"],
            font=ctk.CTkFont(size=13),
            command=self._set_target,
            height=44,
        )
        self.set_target_button.pack(side="left", padx=(0, 12))

        self.steam_button = ctk.CTkButton(
            bottom,
            text="Steam Launch Options",
            fg_color="transparent",
            hover_color=PALETTE["surface_hover"],
            border_width=1,
            border_color=PALETTE["border"],
            text_color=PALETTE["muted"],
            font=ctk.CTkFont(size=13),
            command=self._show_steam_options,
            height=44,
        )
        self.steam_button.pack(side="left")

        self.progress = ctk.CTkProgressBar(bottom, width=200, height=8, fg_color=PALETTE["surface_hover"], progress_color=PALETTE["accent"])
        self.progress.pack(side="right", padx=(16, 0))
        self.progress.set(0)

    def _clear_server_list(self) -> None:
        for widget in self.server_list.winfo_children():
            widget.destroy()

    def _refresh(self) -> None:
        assert self.catalog is not None
        self._clear_server_list()
        for s in self.catalog.servers:
            stp = state_path(s.id)
            status = "Sem state"
            status_color = PALETTE["muted"]
            status_icon = self._icon_error
            if stp.exists():
                status = "Sincronizado"
                status_color = PALETTE["success"]
                status_icon = self._icon_ok

            row = ctk.CTkFrame(self.server_list, fg_color=PALETTE["panel"], corner_radius=8)
            row.pack(fill="x", pady=4, padx=2)
            row.columnconfigure(0, weight=1)

            enabled_var = ctk.BooleanVar(value=s.enabled)
            target_var = ctk.BooleanVar(value=s.is_target)

            def make_toggle(server=sid=s.id, var=enabled_var):
                def toggle():
                    srv = next((x for x in self.catalog.servers if x.id == server), None)
                    if srv:
                        srv.enabled = var.get()
                        save_servers(self.catalog, servers_path())
                        self._refresh()
                return toggle

            def make_target(server=sid=s.id, var=target_var):
                def set_tgt():
                    self.catalog.set_target(server)
                    save_servers(self.catalog, servers_path())
                    self._refresh()
                return set_tgt

            cb = ctk.CTkCheckBox(
                row,
                text="",
                variable=enabled_var,
                command=make_toggle(),
                fg_color=PALETTE["accent"],
                hover_color=PALETTE["accent_hover"],
                border_color=PALETTE["border"],
                width=20,
                height=20,
            )
            cb.grid(row=0, column=0, padx=(12, 8), pady=10, sticky="w")

            target_cb = ctk.CTkCheckBox(
                row,
                text="",
                variable=target_var,
                command=make_target(),
                fg_color=PALETTE["warning"],
                hover_color="#ca8a04",
                border_color=PALETTE["border"],
                width=20,
                height=20,
            )
            target_cb.grid(row=0, column=1, padx=(0, 8), pady=10, sticky="w")

            name_label = ctk.CTkLabel(
                row,
                text=s.name,
                font=ctk.CTkFont(size=14, weight="bold"),
                text_color=PALETTE["ink"],
                anchor="w",
            )
            name_label.grid(row=0, column=2, padx=8, pady=10, sticky="w")

            meta_label = ctk.CTkLabel(
                row,
                text=f"{s.host}:{s.port}",
                font=ctk.CTkFont(size=11),
                text_color=PALETTE["muted"],
                anchor="w",
            )
            meta_label.grid(row=1, column=2, padx=8, pady=(0, 10), sticky="w")

            status_label = ctk.CTkLabel(
                row,
                text=status,
                image=status_icon,
                compound="left",
                font=ctk.CTkFont(size=11, weight="bold"),
                text_color=status_color,
                anchor="e",
            )
            status_label.grid(row=0, column=3, rowspan=2, padx=12, pady=10, sticky="e")

            row.bind("<Button-1>", lambda e, sid=s.id: self._select_server(sid))
            for child in row.winfo_children():
                child.bind("<Button-1>", lambda e, sid=s.id: self._select_server(sid))

        self._update_status()

    def _select_server(self, server_id: str) -> None:
        self._selected_id = server_id
        if self.catalog is None:
            return
        server = next((s for s in self.catalog.servers if s.id == server_id), None)
        if not server:
            return

        self.title_label.configure(text=server.name)
        self.detail_name.configure(text=server.name)
        self.detail_meta.configure(text=f"{server.host}:{server.port}  ·  {server.manifest_url}")

        chars = [c.name for c in detect_characters()]
        if server.last_character and server.last_character not in chars:
            chars.insert(0, server.last_character)
        self.char_combo.configure(values=chars)
        self.char_var.set(server.last_character or (chars[0] if chars else ""))

        lines: list[str] = []
        stp = state_path(server.id)
        if stp.exists():
            try:
                data = json.loads(stp.read_text(encoding="utf-8"))
                lines.append(f"manifest_version: {data.get('manifest_version')}")
                lines.append(f"managed_files: {len(data.get('managed_files', {}))}")
                lines.append(f"last_sync: {data.get('last_sync')}")
            except Exception:
                lines.append("Erro ao ler state.")
        else:
            lines.append("Sem estado local. Rode o sync.")
        self.manifest_text.delete("0.0", "end")
        self.manifest_text.insert("0.0", "\n".join(lines))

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
                    self.progress.set(0)
                    self.sync_button.configure(state="normal")
                    self.enter_button.configure(state="normal")
                    self._log(f"sync concluído: {', '.join(ev.payload)}")
                    self._refresh()
                    self._update_status()
                elif ev.kind == "error":
                    self._busy = False
                    self.progress.set(0)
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
        selected = [s for s in self.catalog.servers if s.enabled and (not self._selected_id or s.id == self._selected_id)]
        if not selected:
            messagebox.showwarning("Sync", "Nenhum servidor habilitado/selecionado.")
            return
        self._busy = True
        self.progress.set(0.5)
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
        sel = self._selected_id
        if not sel or self.catalog is None:
            return
        self.catalog.set_target(sel)
        save_servers(self.catalog, servers_path())
        self._refresh()
        self._select_server(sel)
        self._log(f"alvo definido: {sel}")

    def _enter_now(self) -> None:
        if self._busy or self.catalog is None:
            return
        target = self.catalog.target
        if not target:
            messagebox.showwarning("Entrar agora", "Defina um servidor alvo (marque o ☀ no servidor desejado).")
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
        self.progress.set(0.5)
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
            "Edite servers.json ou use `vmms add-server` na CLI. O JSON é validado automaticamente.",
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
        win = ctk.CTkToplevel(self)
        win.title("Selecionar instalação do Valheim")
        win.geometry("700x400")
        win.configure(fg_color=PALETTE["bg"])
        win.transient(self)
        win.grab_set()

        ctk.CTkLabel(
            win,
            text="Selecione qual Valheim este gerenciador deve usar:",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=PALETTE["ink"],
        ).pack(anchor="w", padx=20, pady=(20, 10))

        list_frame = ctk.CTkScrollableFrame(win, fg_color=PALETTE["surface"], corner_radius=8)
        list_frame.pack(fill="both", expand=True, padx=20, pady=(0, 20))

        for inst in found:
            mark = " (selecionado)" if cfg.valheim_dir and str(inst.path) == cfg.valheim_dir else ""
            row = ctk.CTkFrame(list_frame, fg_color=PALETTE["panel"], corner_radius=6)
            row.pack(fill="x", pady=3, padx=4)
            row.columnconfigure(0, weight=1)

            def make_select(path=inst.path):
                def select():
                    cfg.valheim_dir = str(path)
                    cfg.steam_store = inst.store
                    cfg.save()
                    self._log(f"Valheim selecionado: {path}")
                    self._update_status()
                    win.destroy()
                return select

            ctk.CTkLabel(
                row,
                text=f"{inst.label}{mark}",
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color=PALETTE["ink"],
                anchor="w",
            ).grid(row=0, column=0, padx=12, pady=8, sticky="w")

            ctk.CTkButton(
                row,
                text="Usar",
                fg_color=PALETTE["accent"],
                hover_color=PALETTE["accent_hover"],
                text_color=PALETTE["ink"],
                font=ctk.CTkFont(size=11, weight="bold"),
                width=70,
                command=make_select(),
            ).grid(row=0, column=1, padx=12, pady=8)

    def main(self) -> None:
        self.mainloop()


def main() -> None:
    app = App()
    app.main()
