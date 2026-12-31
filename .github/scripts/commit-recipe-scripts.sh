#!/usr/bin/env bash
set -euo pipefail

# The catalog needs the SHA containing these files. Keep this commit local
# until the workflow has validated the catalog and can push both together.
pnpm scripts:build --verify-pins
git config --local user.email "github-actions[bot]@users.noreply.github.com"
git config --local user.name "github-actions[bot]"

shopt -s nullglob
outputs=(recipes/*/scripts/downloads.json)
for wrapper in recipes/*/scripts/*.sh; do
    python_entry="${wrapper%.sh}.py"
    if [[ -f "$python_entry" ]]; then
        outputs+=("$wrapper" "$python_entry")
    fi
done
if (( ${#outputs[@]} )); then
    git add -- "${outputs[@]}"
    if ! git diff --cached --quiet -- "${outputs[@]}"; then
        git commit -m "chore: rebuild recipe scripts" -- "${outputs[@]}"
    fi
fi
