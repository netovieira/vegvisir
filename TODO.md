# TODO - Valheim Pre-Launcher & Mod Sync Manager

## Ordem de execução (pedido pelo usuário)
- [x] 1. Criar repositório local
- [x] 2. Executar plano/prompt (projeto do mod manager)
- [x] 3. Criar repositórios remotos (privado do mod + público de releases) se ainda não existirem
- [x] 4. Criar script `publi.sh` (build/package/tag/release/push + bump de versão + IA para mensagem)

## 2) Plano/Prompt - passos

### 2.1 Estrutura de diretórios e esquemas JSON (propor)
- [x] Definir layout do projeto (`docs/ARCHITECTURE.md`)
- [x] Esquema/exemplos: `servers.json`, `manifest.json`, `state_<server_id>.json`, `launch_intent.json` (`docs/SCHEMAS.md`, `examples/`)
- [x] Documentar regras (nunca apagar mods manuais; isolamento por servidor; launch intent one-shot)

### 2.2 Módulo 1 (implementar primeiro) - manifest + state + remoção segura
- [x] Modelos/validação de manifesto (arquivos gerenciados, hash SHA-256, URL, caminho relativo seguro) (`src/vmms/manifest.py`)
- [x] Load/save de `state_<server_id>.json` (rastreamento apenas do que o gerenciador instalou) (`src/vmms/state.py`)
- [x] Regra segura de remoção: remover SOMENTE arquivos/pastas registrados no state do servidor e que saíram do manifesto (`compute_removals`/`safe_remove_managed`)
- [x] Proteção contra path traversal (`../`, paths absolutos, symlink escape) (`src/vmms/paths.py`)
- [x] Testes unitários do módulo (`tests/`, 36 passing)

### 2.3 Próximos módulos (futuros, fora deste passo)
- [ ] Sync/download + verificação SHA-256 + aplicação atômica
- [ ] Gerenciador de `servers.json` (enabled/is_target/last_character)
- [ ] Geração de `launch_intent.json` e fluxo "Entrar agora"
- [ ] Integração com Proton/Steam (launch do Valheim)
- [ ] Companion mod C# (BepInEx) leitor de `launch_intent.json` (one-shot)

## 3) Repositórios remotos (esquema)
- [x] Privado (código): `netovieira/vm-mod-server-updater` (privado) - origin
- [x] Público (releases): `netovieira/vm-mod-server-updater-releases` (público, só artefatos/releases)
- [x] `origin` -> privado; release assets publicados no repo público via `gh release` (no `publi.sh`)

## 4) Script `publi.sh`
- [x] Aceita `--version=X.Y.Z` (manual) ou calcula bump automático da última tag
- [x] Bump padrão: `0.0.0 -> 0.0.1`, `0.0.9 -> 0.1.0`, `0.9.9 -> 1.0.0` (carry em .9)
- [x] Usa IA para gerar mensagem da release/tag (com fallback) via `opencode run`
- [x] Builda (pytest), empacota (tar.gz + sha256), gera tag, cria release no repo público, faz push do código/tag no privado
- [x] Idempotente/seguro (falha em dirty tree, valida versão, dry-run, checa tag existente)
