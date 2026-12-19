#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

fail() {
  printf 'FAIL: %s\n' "$1" >&2
  exit 1
}

if git ls-files | rg '(^|/)(\.env($|\.)|id_(rsa|ed25519)|.*\.(pem|key)$|dhcp\.leases$|gravity\.db$|pihole-FTL\.db$|.*\.(sqlite|sqlite3)$)' | rg -v '(^|/)\.env\.example$' >/dev/null; then
  fail "sensitive credentials or runtime state are tracked by Git"
fi

if git ls-files | rg '(^|/)(site\.env|inventory\.local\.md|ssh-access\.local\.md)$' >/dev/null; then
  fail "private operator settings are tracked by Git"
fi

if rg -q --hidden --glob '!.git/**' --glob '!scripts/check-repo.sh' --glob '!*.env.example' --glob '!*.local.md' --glob '!*.db' --glob '!*.sqlite*' -- \
  'OPENCLAW_TOKEN=[^$[:space:]]|TS_AUTHKEY=[^$[:space:]]|OPENROUTER_API_KEY=sk-or-|[0-9]{8,12}:[A-Za-z0-9_-]{30,}|-----BEGIN (OPENSSH |RSA |EC )?PRIVATE KEY-----' .; then
  fail "possible hard-coded secret found"
fi

compose_files=()
while IFS= read -r file; do
  compose_files+=("$file")
done < <(find . -type f \( -name 'docker-compose.yml' -o -name 'docker-compose.yaml' -o -name 'compose.yml' -o -name 'compose.yaml' \) -not -path './.git/*' | sort)

if ((${#compose_files[@]} == 0)); then
  printf 'WARN: no Compose files found\n'
elif command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
  validation_env="$(mktemp)"
  trap 'rm -f "$validation_env"' EXIT
  printf 'OPENCLAW_TOKEN=validation-placeholder\n' > "$validation_env"
  cat homelab/images.lock >> "$validation_env"
  for file in "${compose_files[@]}"; do
    dir="$(dirname "$file")"
    printf 'Checking Compose: %s\n' "$file"
    (cd "$dir" && docker compose --env-file "$validation_env" -f "$(basename "$file")" config --quiet)
  done
  printf 'Checking Compose with optional USB archive\n'
  (cd homelab && docker compose --env-file images.lock -f compose.yaml -f archive.yaml config --quiet)
else
  printf 'SKIP: docker compose config validation (Docker Compose not installed)\n'
fi

printf 'PASS: repository hygiene checks\n'

for script in scripts/*.sh homelab/*.sh homelab/stack; do
  bash -n "$script"
done
(
  cd homelab
  python3 -B -m unittest discover -s tests
)

python3 -B -m unittest discover -s tests
