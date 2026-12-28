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
 assert 'gh workflow run companion-dll.yml' in rel
 assert 'workflow_dispatch:' in comp and 'dispara-instaladores:' in comp
 for w in ['windows-release.yml','ubuntu-release.yml','macos-release.yml']: assert w in comp
 assert 'falhas=' in comp  # dispara todos mesmo se um dispatch falhar

def test_instalador_dispara_smoke_propria_plataforma():
 for nome,plat,asset in [('windows-release.yml','windows','Vegvisir-win-x64.exe'),
                         ('ubuntu-release.yml','ubuntu','Vegvisir-linux-amd64.deb'),
                         ('macos-release.yml','macos','Vegvisir-mac.pkg')]:
  s=texto(nome); assert 'if: always()' not in s
  assert s.index(asset) < s.index(f'plataforma={plat}')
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
