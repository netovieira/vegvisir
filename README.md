# vm-mod-server-updater

Valheim **Pre-Launcher & Mod Sync Manager** (BepInEx), com suporte a **Windows** e **Ubuntu/Linux via Steam Proton**.

O sync roda **antes** do Valheim abrir (sem lock de DLL). Cada servidor tem perfil/estado isolado e mods manuais nunca são apagados.

## Estado atual

Implementado:
- Esquemas JSON e arquitetura (`docs/`).
- Manifest/state + remoção segura (somente arquivos rastreados que saíram do manifest) + testes.
- Sync/download com cache por SHA-256, validação de hash/tamanho e aplicação atômica.
- `servers.json` (enabled/is_target/last_character/password_env) com validação.
- Launcher: aplica perfil do servidor alvo no diretório real do Valheim com proteção contra conflito de mods manuais.
- `launch_intent.json` one-shot (também espelhado no APPDATA do prefixo Proton).
- Detecção de personagens nos saves locais.
- GUI desktop `tkinter/ttk` (direção visual Impeccable “Nordic rune board”) com lista de servidores, detail pane, log e ações.
- CLI (`python -m vmms ...`).
- Companion BepInEx em C# em `companion-mod/` (ver pasta).

## Instalação (source)

```bash
cd /projects/vm-mod-server-updater
python3 -m pytest -q
PYTHONPATH=src python3 -m vmms gui
```

No Windows, use `py -3 -m pytest` e `set PYTHONPATH=src` (ou instale o pacote com `pip install -e .`).

## Steam: abrir a janela do mod ao clicar em “Jogar”

O truque é usar as **Opções de inicialização** da Steam para chamar o wrapper. Ele verifica se existe `launch_intent.json` válido:
- **sem intent**: abre a janela do pre-launcher;
- **com intent**: consome o intent e inicia o jogo de verdade.

Linux/Ubuntu:
```bash
PYTHONPATH=src python3 -m vmms steam-options
```
Cole a saída em Steam → Valheim → Propriedades → Opções de inicialização. Exemplo:
```
"/caminho/vm-mod-server-updater/scripts/steam-intercept.sh" %command%
```

Windows: use `scripts/steam-intercept.bat`:
```
"C:\caminho\vm-mod-server-updater\scripts\steam-intercept.bat" %command%
```

## Uso

- Abra o GUI, marque `Sync` nos servidores desejados.
- Duplo clique na coluna **Sync** alterna enabled; duplo clique em **Alvo** define o alvo.
- **Sincronizar selecionados**: baixa/valida manifestos e arquivos por servidor.
- **Entrar agora**: sincroniza o alvo (se habilitado), aplica o perfil, grava `launch_intent.json` e pede à Steam para abrir o Valheim.

CLI:
```bash
PYTHONPATH=src python3 -m vmms add-server --id br01 --name "BR Main" --host play.example.com --port 2456 --manifest-url https://example.com/manifest.json
PYTHONPATH=src python3 -m vmms sync --all
PYTHONPATH=src python3 -m vmms characters
PYTHONPATH=src python3 -m vmms enter-now --character Anthero
```

## Dados em disco

Padrão Linux: `~/.local/share/vm-mod-server-updater/`
Padrão Windows: `%APPDATA%\vm-mod-server-updater\`

```
servers.json
profiles/<server_id>/...
cache/manifests/<server_id>.json
cache/downloads/<sha256>
runtime/launch_intent.json
runtime/deploy_state_<server_id>.json
```

## Segurança

- SHA-256 obrigatório no manifesto; download vai para cache e só depois é copiado com `replace()` atômico.
- Paths relativos validados; absolutos, `..`, `\`, NUL e symlink-escape são rejeitados.
- Remoção no perfil: somente paths presentes no `state_<server_id>.json` e ausentes no manifesto.
- Deploy no diretório real do Valheim: se um arquivo já existir e não estiver em `deploy_state_<id>.json`, ele é tratado como manual e **não é sobrescrito**.

## Release

`./publi.sh` faz bump automático (`0.0.9 -> 0.1.0`), gera notas com IA, empacota, cria tag/release no repo público e faz push no privado.
