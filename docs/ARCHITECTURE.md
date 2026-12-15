# Arquitetura (proposta)

## Visão geral
Duas partes, com o sync rodando **antes** do Valheim iniciar (sem lock de DLL):

1. **Pre-Launcher / Sync Manager (Python/CLI local, antes do jogo)**
   - Lê `servers.json` (catálogo).
   - Para cada servidor `enabled: true`, baixa/valida o `manifest.json` remoto e sincroniza o **perfil gerenciado** daquele servidor.
   - Mantém estado por servidor em `state_<server_id>.json` (somente arquivos gerenciados).
   - Ao clicar "Entrar agora" em um servidor alvo: aplica perfil do alvo, grava `launch_intent.json` (one-shot) e inicia o Valheim via Steam/Proton.

2. **Companion Mod (BepInEx C#, dentro do jogo) — opcional/complementar**
   - No boot, se existir `launch_intent.json` válido e recente, lê `server_id/host/port/password_hint` e `last_character`.
   - Auxilia a pré-selecionar personagem / auto-conectar.
   - **Apaga/invalida** `launch_intent.json` após consumir (sucesso ou falha controlada) para não afetar aberturas normais.

## Layout de diretórios (runtime)
Base padrão (Linux/Proton): `~/.local/share/vm-mod-server-updater/` (ou `XDG_DATA_HOME`).

```
~/.local/share/vm-mod-server-updater/
  servers.json
  cache/
    manifests/<server_id>.json           # último manifest baixado
    downloads/<sha256>                   # cache por hash
  profiles/
    <server_id>/
      BepInEx/                           # perfil gerenciado do servidor (isolado)
        plugins/
        config/
      state_<server_id>.json             # estado RASTREADO (somente gerenciado)
  runtime/
    launch_intent.json                   # intenção one-shot (launcher -> mod)
    logs/
```

### Isolamento entre servidores
- Cada servidor tem **perfil próprio** em `profiles/<server_id>/`.
- O sync de um servidor só lê/escreve o perfil e o `state_<server_id>.json` dele.
- "Entrar agora" ativa **apenas** o perfil alvo (deploy/cópia/symlink controlado para o destino de mods do Valheim). Nada de misturar arquivos entre perfis.
- Assim, mods de servidores diferentes nunca colidem; o state impede remoção cruzada.

### Regra de ouro (segurança contra deleção)
- `state_<server_id>.json` registra **exclusivamente** arquivos/pastas instalados pelo gerenciador para aquele servidor (path relativo + hash + tamanho).
- Remoção: somente caminhos presentes no state **e** ausentes no manifest atual **e** dentro do perfil do servidor.
- Nunca tocar em qualquer arquivo não rastreado no state (mods manuais do usuário permanecem intactos).
- Operações atômicas (baixar -> verificar hash -> mover) e validação anti path-traversal.

## Fluxo "Entrar agora"
1. Usuário escolhe servidor alvo (`is_target`) e confirma/tem `last_character`.
2. Launcher sincroniza perfil do servidor alvo (se habilitado).
3. Grava `launch_intent.json` com nonce + timestamp.
4. Inicia Valheim (Steam appid 892970, Proton).
5. Companion mod consome a intenção e apaga o arquivo. Se o launcher detectar intenção antiga/stale, limpa.
