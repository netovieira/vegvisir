from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; WF=ROOT/'.github'/'workflows'
def texto(n): return (WF/n).read_text()

def test_precondicao_macos_fonte_unica():
 s=texto('precondicao-macos.yml'); assert 'queued in_progress' in s and 'RUN_ATUAL' in s and 'Skip neutro' in s

def test_smoke_sem_material_skip_neutro_e_mac_so_com_asset():
 s=texto('smoke-test.yml')
 assert 'assets-faltando' not in s and 'skip-sem-material' in s and 'sleep 20' not in s
 assert 'Vegvisir-mac.pkg' in s and 'MACOS_PRONTO' in s and 'plataforma' in s
 assert 'exit 1' not in s.split('skip-sem-material:')[1].split('smoke:')[0]

def test_testes_mac_sem_runner_skip_neutro():
 s=texto('testes-plataforma.yml'); assert 'precondicao-macos.yml' in s and 'skip-sem-material' in s

def test_companion_dispara_instaladores_todos_independentes():
 rel=texto('release.yml'); comp=texto('companion-dll.yml')
 assert 'disparar-unico.yml' in rel and 'workflow: companion-dll.yml' in rel
 assert 'workflow_dispatch:' in comp and 'dispara-instaladores:' in comp
 for w in ['windows-release.yml','ubuntu-release.yml','macos-release.yml']: assert w in comp
 assert 'fail-fast: false' in comp  # um dispatch falhar nao para os outros

def test_instalador_dispara_smoke_propria_plataforma():
 for nome,plat,asset in [('windows-release.yml','windows','Vegvisir-win-x64.exe'),
                         ('ubuntu-release.yml','ubuntu','Vegvisir-linux-amd64.deb'),
                         ('macos-release.yml','macos','Vegvisir-mac.pkg')]:
  s=texto(nome); assert 'if: always()' not in s
  assert s.index(asset) < s.index(f'plataforma={plat}')
  assert 'disparar-unico.yml' in s and 'gh workflow run smoke' not in s
  assert 'Skip neutro' in s
 # nenhuma plataforma dispara instalador de outra
 assert 'ubuntu-release.yml' not in texto('windows-release.yml')
 assert 'macos-release.yml' not in texto('ubuntu-release.yml')

def test_release_mac_independente_e_gate_testes():
 s=texto('macos-release.yml')
 assert 'Vegvisir-win-x64.exe' not in s and 'Vegvisir-linux-amd64.deb' not in s
 assert "needs.check.outputs.pronto == 'true'" in s
 assert "needs.testes-macos.outputs.pronto == 'true'" in s
 assert 'skip-sem-material' in s

def test_vigia_sem_material_nao_falha():
 s=texto('macos-watcher.yml')
 assert 'exit 1' not in s and 'precondicao-macos.yml' in s and 'Skip neutro' in s

def test_companion_reutilizavel_nao_redispara_instaladores():
 # causa v4.0.3: event_name do reutilizavel e o do chamador
 comp=texto('companion-dll.yml')
 assert "github.event_name == 'workflow_dispatch'" not in comp
 assert comp.count('disparar_instaladores:') == 2
 assert 'default: true' in comp and 'default: false' in comp
 assert 'if: inputs.disparar_instaladores == true' in comp
 assert 'run-name: Companion ${{ inputs.tag }}' in comp

def test_disparo_unico_por_versao_plataforma_sem_cancelar_outra():
 d=texto('disparar-unico.yml')
 assert 'group: disparar-${{ inputs.workflow }}-${{ inputs.titulo }}' in d
 assert 'cancel-in-progress: false' in d
 for st in ['queued','in_progress','pending','waiting','requested']: assert st in d
 assert 'displayTitle == \\"$TITULO\\"' in d and 'Skip neutro' in d
 # dispatch de instalador/smoke/companion so pela fonte unica
 for n in ['release.yml','companion-dll.yml','windows-release.yml','ubuntu-release.yml','macos-release.yml']:
  assert 'gh workflow run' not in texto(n), n
  assert 'disparar-unico.yml' in texto(n), n
 # concorrencia do alvo escopada por tag: outra versao nao cancela
 for n,g in [('windows-release.yml','windows-release-'),('ubuntu-release.yml','ubuntu-release-'),('macos-release.yml','macos-release-')]:
  assert f'group: {g}${{{{ inputs.tag }}}}' in texto(n)
 # vigia dedupe escopado a tag, nao qualquer run macOS
 assert 'macOS $tag' in texto('macos-watcher.yml')


def test_companion_concede_actions_write_ao_disparador():
 # causa v4.1.0: disparar-unico pede actions:write; reutilizavel nao
 # eleva permissao do chamador e o run morre em startup_failure sem jobs.
 comp=texto('companion-dll.yml')
 cabecalho=comp.split('\njobs:')[0]
 assert 'permissions:' in cabecalho and 'actions: write' in cabecalho
 for n in ['release.yml','windows-release.yml','ubuntu-release.yml','macos-release.yml']:
  assert 'actions: write' in texto(n).split('\njobs:')[0], n

def test_companion_gera_duas_dlls_loja_so_no_pacote():
 comp=texto('companion-dll.yml')
 # original p/ release/instaladores, loja com parametro condicional
 assert comp.count('dotnet build companion-mod/ValheimLaunchIntent') == 2
 assert '-p:VegvisirStoreBuild=true' in comp
 assert 'companion-cache/ValheimLaunchIntent.dll' in comp
 assert 'VegvisirCompanion-*-thunderstore.zip' in comp
 assert 'build-store-package.py companion-cache/loja/ValheimLaunchIntent.dll' in comp
 # instaladores seguem pegando a DLL original do artefato
 assert 'companion-artifact/ValheimLaunchIntent.dll' in texto('build-instalador.yml')
