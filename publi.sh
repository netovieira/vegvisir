#!/usr/bin/env bash
set -euo pipefail

# publi.sh - build, package, tag, release (public repo) and push (private repo)
# Usage:
#   ./publi.sh                 # auto-bump from last tag (x.y.z carry-on-.9)
#   ./publi.sh --version=1.2.3 # manual version
#   ./publi.sh --dry-run       # show what would happen
#
# Repos:
#   origin (private):  code
#   releases (public): GitHub Releases + packaged artifacts

PRIVATE_REPO="netovieira/vm-mod-server-updater"
PUBLIC_RELEASE_REPO="netovieira/vm-mod-server-updater-releases"
PKG_NAME="vm-mod-server-updater"

VERSION=""
DRY_RUN=0
NO_AI=0

usage() {
  cat <<'USAGE'
Usage: ./publi.sh [--version=X.Y.Z] [--dry-run] [--no-ai]

Options:
  --version=X.Y.Z   Set version manually (semver X.Y.Z)
  --dry-run         Do not modify remote state; print planned actions
  --no-ai           Do not use AI to generate release notes (use fallback)
  -h, --help        Show this help
USAGE
}

log() { printf '[publi] %s\n' "$*"; }
err() { printf '[publi][ERROR] %s\n' "$*" >&2; }

die() { err "$*"; exit 1; }

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "comando obrigatório não encontrado: $1"
}

confirm_clean_tree() {
  if ! git diff --quiet || ! git diff --cached --quiet; then
    die "working tree sujo. Faça commit/stash antes de publicar."
  fi
  # untracked are allowed? better not for reproducibility
  if [ -n "$(git ls-files --others --exclude-standard)" ]; then
    die "há arquivos não rastreados. Commit/limpe antes de publicar."
  fi
}

validate_semver() {
  [[ "$1" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "versão inválida '$1' (esperado X.Y.Z)"
}

parse_args() {
  for arg in "$@"; do
    case "$arg" in
      --version=*) VERSION="${arg#*=}" ;;
      --dry-run) DRY_RUN=1 ;;
      --no-ai) NO_AI=1 ;;
      -h|--help) usage; exit 0 ;;
      *) die "argumento desconhecido: $arg" ;;
    esac
  done
  if [ -n "$VERSION" ]; then
    validate_semver "$VERSION"
  fi
}

last_tag() {
  git fetch --tags origin >/dev/null 2>&1 || true
  git tag --list 'v[0-9]*.[0-9]*.[0-9]*' --sort=-v:refname | head -n1 || true
}

# Bump rule (as requested): carry on .9
# 0.0.0 -> 0.0.1 | 0.0.9 -> 0.1.0 | 0.9.9 -> 1.0.0
bump_version() {
  local v="$1"
  local major minor patch
  IFS='.' read -r major minor patch <<<"$v"
  if [ "$patch" -lt 9 ]; then
    patch=$((patch + 1))
  else
    patch=0
    if [ "$minor" -lt 9 ]; then
      minor=$((minor + 1))
    else
      minor=0
      major=$((major + 1))
    fi
  fi
  printf '%s.%s.%s' "$major" "$minor" "$patch"
}

compute_version() {
  if [ -n "$VERSION" ]; then
    printf '%s' "$VERSION"
    return
  fi
  local lt base next
  lt="$(last_tag)"
  if [ -z "$lt" ]; then
    base="0.0.0"
  else
    base="${lt#v}"
  fi
  validate_semver "$base"
  next="$(bump_version "$base")"
  printf '%s' "$next"
}

ensure_repos_exist() {
  require_cmd gh
  gh auth status >/dev/null 2>&1 || die "gh não autenticado. Rode: gh auth login"
  gh repo view "$PRIVATE_REPO" >/dev/null 2>&1 || die "repo privado não encontrado: $PRIVATE_REPO"
  gh repo view "$PUBLIC_RELEASE_REPO" >/dev/null 2>&1 || die "repo público de releases não encontrado: $PUBLIC_RELEASE_REPO"
}

ensure_tag_absent() {
  local tag="$1"
  if git rev-parse -q --verify "refs/tags/$tag" >/dev/null; then
    die "tag local já existe: $tag"
  fi
  if git ls-remote --exit-code --tags origin "$tag" >/dev/null 2>&1; then
    die "tag remota já existe em origin: $tag"
  fi
}

collect_changes() {
  local prev_tag="$1"
  if [ -n "$prev_tag" ]; then
    git log --pretty=format:'- %s (%h)' "${prev_tag}..HEAD" || true
  else
    git log --pretty=format:'- %s (%h)' --max-count=30 || true
  fi
}

generate_release_notes() {
  local tag="$1" prev_tag="$2" changes="$3"
  local out_file="$4"

  if [ "$NO_AI" -eq 1 ]; then
    {
      echo "# $PKG_NAME $tag"
      echo
      echo "## Changes"
      if [ -n "$changes" ]; then echo "$changes"; else echo "- Initial release"; fi
    } >"$out_file"
    return
  fi

  # AI-generated release notes (best effort). Uses opencode if available.
  if command -v opencode >/dev/null 2>&1; then
    local prompt
    prompt=$(cat <<PROMPT
Gere notas de release em Markdown (pt-BR) para o projeto ${PKG_NAME}.
Regras:
- Saída SOMENTE o Markdown final (sem cercas, sem explicações).
- Título: "# ${PKG_NAME} ${tag}"
- Seções: "## Destaques" (2-5 bullets objetivos) e "## Commits" (lista).
- Baseie-se apenas nestes commits desde ${prev_tag:-"o início"}:

${changes:-"- (sem commits listados)"}
PROMPT
)
    # Try a few free/local models; fall back if none work.
    local model
    for model in "opencode/nemotron-3.5-lightning-free" "opencode/mimo-v2.6-flash-free" "opencode/big-pickle" "llama-local/qwen2.5-coder-7b"; do
      if opencode run --model "$model" --format default -- "$prompt" >"$out_file".tmp 2>/dev/null; then
        # basic sanity: non-empty and has a heading
        if grep -q "^# " "$out_file".tmp && [ "$(wc -c <"$out_file".tmp)" -gt 20 ]; then
          mv "$out_file".tmp "$out_file"
          return
        fi
      fi
      rm -f "$out_file".tmp || true
    done
    log "IA indisponível/falhou; usando fallback."
  else
    log "opencode não encontrado; usando fallback."
  fi

  {
    echo "# $PKG_NAME $tag"
    echo
    echo "## Destaques"
    echo "- Atualizações do ${PKG_NAME}."
    echo
    echo "## Commits"
    if [ -n "$changes" ]; then echo "$changes"; else echo "- Initial release"; fi
  } >"$out_file"
}

build_and_package() {
  local version="$1" outdir="$2"
  mkdir -p "$outdir"
  require_cmd python3

  # Build/test
  python3 -m pytest -q

  # Package source artifact (reproducible-ish, minimal)
  local tarball="$outdir/${PKG_NAME}-${version}.tar.gz"
  tar --exclude-vcs \
      --exclude='__pycache__' --exclude='*.pyc' --exclude='.pytest_cache' \
      --exclude='dist' --exclude='build' \
      -czf "$tarball" \
      --transform "s,^\.,${PKG_NAME}-${version}," \
      -C . \
      src docs examples scripts companion-mod packaging PRODUCT.md DESIGN.md README.md pyproject.toml publi.sh TODO.md

  (cd "$outdir" && sha256sum "$(basename "$tarball")" > "${PKG_NAME}-${version}.sha256")

  printf '%s\n' "$tarball"
}

main() {
  parse_args "$@"
  require_cmd git
  require_cmd tar
  require_cmd sha256sum

  local repo_root
  repo_root="$(git rev-parse --show-toplevel 2>/dev/null)" || die "não é um repositório git"
  cd "$repo_root"

  ensure_repos_exist
  confirm_clean_tree

  local prev_tag next_version tag
  prev_tag="$(last_tag)"
  next_version="$(compute_version)"
  tag="v${next_version}"

  validate_semver "$next_version"
  ensure_tag_absent "$tag"

  log "repo: $repo_root"
  log "última tag: ${prev_tag:-<nenhuma>}"
  log "nova versão: $next_version ($tag)"
  [ "$DRY_RUN" -eq 1 ] && log "modo dry-run: nenhuma alteração remota será feita"

  local dist_dir notes_file changes tarball
  dist_dir="$repo_root/dist"
  rm -rf "$dist_dir"
  mkdir -p "$dist_dir"

  tarball="$(build_and_package "$next_version" "$dist_dir")"
  log "pacote: $tarball"

  changes="$(collect_changes "$prev_tag")"
  notes_file="$dist_dir/RELEASE_NOTES_${tag}.md"
  generate_release_notes "$tag" "$prev_tag" "$changes" "$notes_file"
  log "notas: $notes_file"

  if [ "$DRY_RUN" -eq 1 ]; then
    log "dry-run: pularia commit de bump/tag/push/release."
    log "conteúdo do dist:"
    ls -la "$dist_dir"
    exit 0
  fi

  # Bump version in source files and commit
  python3 - <<PY
from pathlib import Path
v = "${next_version}"
p = Path("pyproject.toml")
s = p.read_text()
old = 'version = "0.0.0"'
# replace first version = "..." occurrence
import re
s2, n = re.subn(r'^version\s*=\s*"[^"]+"', f'version = "{v}"', s, count=1, flags=re.M)
if n == 0:
    raise SystemExit('version not found in pyproject.toml')
p.write_text(s2)
init = Path('src/vmms/__init__.py')
si = init.read_text()
si2, n2 = re.subn(r'^__version__\s*=\s*"[^"]+"', f'__version__ = "{v}"', si, count=1, flags=re.M)
if n2 == 0:
    raise SystemExit('__version__ not found')
init.write_text(si2)
print('bumped to', v)
PY

  git add pyproject.toml src/vmms/__init__.py
  git commit -m "chore(release): ${tag}"

  git tag -a "$tag" -m "${PKG_NAME} ${tag}"

  # Push code + tag to private repo
  git push origin main
  git push origin "$tag"

  # Create release on PUBLIC repo and upload artifacts
  local assets=()
  for f in "$dist_dir"/*; do
    case "$(basename "$f")" in
      RELEASE_NOTES_*) continue ;;
      *) assets+=("$f") ;;
    esac
  done
  [ "${#assets[@]}" -gt 0 ] || die "nenhum artefato para upload em $dist_dir"
  gh release create "$tag" "${assets[@]}" \
    --repo "$PUBLIC_RELEASE_REPO" \
    --title "${PKG_NAME} ${tag}" \
    --notes-file "$notes_file"

  log "release publicada: https://github.com/${PUBLIC_RELEASE_REPO}/releases/tag/${tag}"
}

main "$@"
