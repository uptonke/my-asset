#!/usr/bin/env bash
# Publish only refreshed holdings. Never force-push or replace remote holdings changes.
set -euo pipefail
if [[ "$(git symbolic-ref --quiet --short HEAD || true)" != main ]]; then
    echo "::error::Holdings publishing requires a checked-out main branch." >&2
    exit 1
fi
base="$(git rev-parse HEAD)"
git add -- data/holdings/latest/
if [[ -d data/holdings/archive ]]; then git add -- data/holdings/archive/; fi
if ! git diff --cached --quiet -- . ':(exclude)data/holdings/latest/**' ':(exclude)data/holdings/archive/**' ||
   ! git diff --quiet; then
    echo "::error::Unexpected tracked changes; refusing to publish holdings." >&2
    exit 1
fi
if ! git diff --cached --quiet; then
    git commit -m "Auto-update holdings: $(date -u +'%Y-%m-%d')"
else
    echo "No holdings changes to commit; checking remote freshness."
fi
for attempt in 1 2 3; do
    git fetch --no-tags origin refs/heads/main
    remote="$(git rev-parse FETCH_HEAD)"
    if ! git merge-base --is-ancestor "$base" "$remote"; then
        echo "::error::Remote main history was rewritten or diverged; start a fresh workflow." >&2
        exit 1
    fi
    if [[ "$base" != "$remote" ]]; then
        if ! git diff --quiet "$base" "$remote" -- data/holdings/ scripts/fetch_portfolio_holdings.py; then
            echo "::error::Remote holdings or generator changed; start a fresh workflow to regenerate." >&2
            exit 1
        fi
        if [[ "$(git rev-parse HEAD)" == "$base" ]]; then
            git merge --ff-only "$remote"
        else
            if ! git rebase --onto "$remote" "$base"; then
                git rebase --abort || true
                echo "::error::Holdings rebase conflict; start a fresh workflow." >&2
                exit 1
            fi
        fi
        base="$remote"
    fi
    if git push origin HEAD:refs/heads/main; then
        echo "Holdings publication confirmed on attempt $attempt."
        exit 0
    fi
    echo "::warning::Holdings push failed on attempt $attempt/3."
    if [[ "$attempt" != 3 ]]; then sleep "$attempt"; fi
done
echo "::error::Holdings publication failed after 3 attempts; downstream refresh blocked." >&2
exit 1
