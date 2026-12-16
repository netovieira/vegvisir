# Prompts de Imagem — VMMS (Valheim Pre-Launcher)

Gere estes assets em qualquer modelo de geração de imagem local que você tiver.
Salve em `assets/` na raiz do projeto e referencie na UI.

---

## 1. Logo principal (ícone da janela e atalho .desktop)

**Prompt:**
> A Valheim-style logo rune, circular Nordic rune board design, dark slate background, glowing amber and teal rune symbols, Viking aesthetic, minimal vector style, flat design, no text, high contrast, suitable as app icon, 1024x1024, game mod manager branding

**Salvar como:** `assets/logo.png` (ou .svg)

**Prompt alternativo (simples):**
> Nordic rune circle, amber glow on dark background, Viking symbol, flat vector, game launcher icon, centered, transparent background

---

## 2. Background da janela principal (subtle)

**Prompt:**
> Dark Nordic landscape, misty Valheim mountains, deep teal and slate colors, subtle atmospheric fog, minimal, no text, game UI background, 1920x1080, low detail so UI elements pop on top

**Salvar como:** `assets/bg_main.png`

---

## 3. Botão "Entrar Agora" (ícone pequeno)

**Prompt:**
> Viking door or portal rune, glowing amber light, dark slate background, flat vector icon, 256x256, game button asset, Valheim style

**Salvar como:** `assets/icon_enter.png`

---

## 4. Botão "Sincronizar" (ícone pequeno)

**Prompt:**
> Circular sync arrows, Nordic knotwork, teal glow, dark slate background, flat vector icon, 256x256, game button asset

**Salvar como:** `assets/icon_sync.png`

---

## 5. Status indicators (pequenos ícones de estado)

**Prompt conjunto:**
> Small status icons, green checkmark, amber warning, red error, flat vector, dark slate background, 64x64 each, Valheim game UI style

**Salvar como:** `assets/icon_ok.png`, `assets/icon_warn.png`, `assets/icon_error.png`

---

## Como usar na UI (quando você gerar)

Edite `src/vmms/ui/app.py` e carregue as imagens com `ctk.CTkImage`:

```python
from PIL import Image
import customtkinter as ctk

logo_img = ctk.CTkImage(light_image=Image.open("assets/logo.png"), size=(64, 64))
self._logo.configure(image=logo_img, text="")
```

---

## Cores da paleta (para consistência nos assets)

- Fundo: `#0f172a` (dark slate)
- Superfície: `#1e293b` (slate panel)
- Destaque (âmbar): `#d97706` (Valheim gold)
- Destaque hover: `#b45309`
- Sucesso: `#22c55e`
- Texto: `#f8fafc`
- Muted: `#94a3b8`
