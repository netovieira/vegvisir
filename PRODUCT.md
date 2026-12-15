# Product

<!-- impeccable:product-schema 1 -->

## Platform

adaptive
(Desktop app: Windows native + Linux (Ubuntu) com Valheim rodando via Steam/Proton. A UI/launcher é local; o companion mod roda dentro do Valheim/BepInEx.)

## Stack

Python 3.11+ (stdlib) para o pre-launcher/GUI/CLI; tkinter/ttk para UI cross-platform sem dependências extras. Companion mod opcional em C# (BepInEx plugin) para consumir `launch_intent.json`.

## Users

- Jogador/admin de Valheim que entra em múltiplos servidores modded.
- Usa Windows ou Linux (Ubuntu) com Steam/Proton.
- Quer entrar no servidor certo com os mods certos, sem quebrar mods instalados manualmente.

## Product Purpose

Sincronizar mods por servidor antes do Valheim iniciar (sem lock de DLL), com isolamento por servidor e segurança contra apagar mods manuais. Facilitar "Entrar agora" no servidor alvo e (quando possível) retomar o último personagem usado naquele servidor.
Sucesso = perfil correto aplicado, mods do manifesto presentes/verificados por SHA-256, mods manuais intactos, e Valheim iniciado no servidor alvo.

## Positioning

Não é um mod manager genérico. É um pre-launcher focado em **catálogo de servidores Valheim**: cada servidor tem manifesto, estado e perfil isolado; sync/remove só mexe no que o próprio gerenciador rastreou.

## Operating Context

- Roda antes do jogo abrir.
- Valheim instalado via Steam (appid 892970). No Linux, via Proton (compatdata/pfx).
- Mods BepInEx em `BepInEx/plugins` (e config quando gerenciado).
- Manifestos remotos por servidor (`manifest_url`).
- Saves locais de personagens do Valheim usados para sugerir/lembrar `last_character`.

## Capabilities and Constraints

- Ler/editar `servers.json` (id, name, host, port, password hint/opcional, manifest_url, enabled, last_character, is_target).
- Um único `is_target` por vez.
- Sync por servidor habilitado: baixa manifesto/arquivos, valida SHA-256, aplica atomicamente em perfil isolado `profiles/<server_id>/`.
- `state_<server_id>.json` rastreia apenas arquivos gerenciados.
- Remoção segura: só remove o que está no state e saiu do manifesto; nunca toca mods manuais.
- Anti path traversal / escape de symlink.
- Gerar `launch_intent.json` (one-shot) e lançar Valheim via Steam.
- Cross-platform (Windows + Ubuntu/Proton). Sem dependências Python externas obrigatórias.
- Senha não deve ser armazenada em texto puro por padrão (permitir vazio/hint/env).
- Companion BepInEx: best-effort; launcher deve funcionar mesmo sem ele.

## Brand Commitments

Nome do projeto: `vm-mod-server-updater`. Interface utilitária, clara, confiável (tema nórdico/Valheim sutil é aceitável se não prejudicar legibilidade).

## Evidence on Hand

- Prompt do usuário com regras de arquitetura/segurança.
- Código existente: `src/vmms/manifest.py`, `src/vmms/state.py`, `src/vmms/paths.py` e testes.
- Schemas/exemplos em `docs/` e `examples/`.

## Product Principles

- Segurança primeiro: nunca deletar mod manual; só tocar no que está rastreado.
- Isolamento por servidor: perfis/estados separados evitam colisão.
- Cross-platform previsível: mesmo modelo de dados no Windows e Linux/Proton.
- Transparência: mostrar o que será baixado/removido/aplicado e erros claros.
- One-shot intent: intenção de launch não deve vazar para aberturas normais.

## Accessibility & Inclusion

- UI legível, contraste adequado, textos claros, operações destrutivas explícitas.
- Funcionar com mouse/teclado; mensagens de erro acionáveis.
