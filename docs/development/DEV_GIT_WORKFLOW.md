# DEV — Git workflow & regression debugging SOP

Developer governance SOP for reproducible branch isolation, deliberate staging, optional local worktrees, offline regression bisect, and safe recovery. Preserves existing [AGENTS.md](../../AGENTS.md), [SECURITY.md](../../SECURITY.md), [VERIFICATION_PROTOCOL.md](VERIFICATION_PROTOCOL.md), [DEVELOPMENT_MEMORY.md](DEVELOPMENT_MEMORY.md), and module-specific release/rollback contracts. No GitHub setting, workflow permission, financial formula, or operational authority is changed by this document.

## 1. Preflight & branch isolation

Inspect current repository state and verify the exact base before starting work:

```bash
git status --short --branch
git fetch origin
git rev-parse origin/main
git log --oneline --decorate -n 15 origin/main
```

- One logical task per branch, created from a verified base (`origin/main` or an explicitly documented parent).
- Inspect incoming upstream changes before integrating:

```bash
git fetch origin
git log --oneline HEAD..origin/main
git diff --stat HEAD...origin/main
```

- Never force-push or rewrite shared history (`main` or published review branches). Rebase is local-only context and does not override repository no-history-rewrite rules.
- Automated workflows (`update_holdings.yml.yml`, `weekly_backup.yml.yml`, manual `validation-gate.yml.yml` / `repo-architecture-audit.yml.yml` publish jobs, and `optimizer-lab.yml.yml`) have separate repository scopes; do not infer branch protection or human push permissions from them.

## 2. Optional local `git worktree` (concurrent work)

Use a separate worktree only for an active parallel task with an unused branch name and directory outside the main working copy:

```bash
git worktree list
git worktree add -b feat/example ../my-asset-example origin/main
# When finished and landed/abandoned:
git worktree remove ../my-asset-example
```

**Shared-resource boundary:** Worktrees separate working files, but share Git object storage (`.git`), local ports, local databases, external services, credentials, and provider budgets. Never copy secrets into a worktree, overwrite an existing worktree, or bypass existing owner boundaries.

## 3. Deliberate staging & atomic commits

Stage explicit paths (or selective hunks via `git add -p`) and review the exact staged diff before committing:

```bash
git add -- path/to/intended_file
git diff --cached --stat
git diff --cached --check
git diff --cached
```

- Avoid broad staging (`git add .` / `git add -A`) unless every modified/untracked path is verified clean and intentional.
- Never commit local secrets, `.env` files, private payloads, SQLite/DB files, browser HAR captures, or Python bytecode (`scripts/dev_architecture_v110.py --check` enforces index bytecode hygiene).
- For frontend changes, edit [app.bundle.source.js](../../assets/js/src/app.bundle.source.js), rebuild via `python scripts/build_frontend_bundle.py`, and confirm `python scripts/build_frontend_bundle.py --check`.
- Prefer logically atomic, reversible commits. Where practical, separate feature/fix commits from [HANDOFF.json](HANDOFF.json) updates so a later `git revert` of code does not collide with V2 handoff retention checks in [dev_governance_v109.py](../../scripts/dev_governance_v109.py).

## 4. Offline regression debugging (`git bisect` & provenance)

Use `git bisect` only for a deterministic, reproducible regression in a disposable isolated worktree with no production secrets, private rows, schedules, or live services.

1. **Verify history depth (shallow clones break bisect and ancestor checks):**
   ```bash
   git rev-parse --is-shallow-repository
   # If true and GOOD_SHA is absent locally, fetch needed history (e.g. git fetch --unshallow origin).
   ```
2. **Create a detached disposable worktree:**
   ```bash
   git worktree add --detach /tmp/my-asset-bisect <BAD_SHA>
   ```
3. **Write a deterministic classifier script outside the checkout** (e.g. `/tmp/offline-regression-test.sh`):
   - Export `PYTHONDONTWRITEBYTECODE=1` and run `python3 -B` so rapid checkouts never read stale `.pyc` bytecode.
   - Return `0` only when the exact invariant passes.
   - Return `1` (or `1`–`127` except `125`) only for the specific observed regression.
   - Return `125` for untestable historical commits (syntax, missing dependency, unrelated build error); never misclassify build failures as `bad`.
4. **Independently verify both endpoints before bisecting:**
   ```bash
   (cd /tmp/my-asset-bisect && git checkout -q <GOOD_SHA> && /tmp/offline-regression-test.sh)  # expect 0
   (cd /tmp/my-asset-bisect && git checkout -q <BAD_SHA>  && /tmp/offline-regression-test.sh)  # expect 1
   ```
5. **Run bisect, record evidence, and verify parent vs candidate:**
   ```bash
   cd /tmp/my-asset-bisect
   git bisect start
   git bisect bad <BAD_SHA>
   git bisect good <GOOD_SHA>
   git bisect run /tmp/offline-regression-test.sh
   git bisect log
   git show <CANDIDATE_SHA>
   git bisect reset
   git worktree remove --force /tmp/my-asset-bisect
   ```

- If an untestable (`125`) commit directly precedes the regression, `git bisect run` exits with code `2` and lists the minimal candidate set (`There are only 'skip'ped commits left to test`). Inspect the neighboring diffs manually instead of forcing a single culprit.
- Always confirm the candidate by comparing `<CANDIDATE_SHA>^` (good) against `<CANDIDATE_SHA>` (bad). Non-monotonic or flaky failures make bisect inconclusive. Do not bundle unrelated fixes found during bisect.
- Provenance commands (change provenance, not personal fault): `git log -- <path>`, `git show <SHA>`, `git blame <path>`, `git log -S '<symbol>'`, `git log -G '<pattern>'`, `git diff <GOOD_SHA> <BAD_SHA> -- <path>`.

## 5. Safe recovery & rollback policy

| Command | Scope / rule |
|---|---|
| `git restore` | Restores working-tree or index state locally; inspect `git status` / `git diff` first so uncommitted work is not lost. |
| `git revert <sha>` | Creates a new inverse commit for a single/squash commit on shared history; safe for reviewed rollback PRs. |
| `git revert -m 1 <merge-sha>` | Creates a new inverse commit for a PR merge commit on `main` (`-m 1` selects the mainline parent). |
| `git reset --hard` | Destructive to uncommitted changes and branch pointers; never use to rewrite shared history or `main`. |
| `git reflog` | Local reference-movement log for recovering accidental local branch moves; not a permanent backup or permission to rewrite history. |

- **Handoff retention caveat:** [dev_governance_v109.py](../../scripts/dev_governance_v109.py) enforces append-only V2 retention on [HANDOFF.json](HANDOFF.json) and [HANDOFF_ARCHIVE.json](HANDOFF_ARCHIVE.json). When reverting a PR that also edited handoff files, preserve existing workstream IDs, archived rows, and evidence references (record rollback status via update rather than deletion).
- **Non-Git side effects:** Reverting Git commits does not automatically roll back Edge deployments, SQL migrations, database rows, scheduled jobs, or external provider spend. Follow module-specific rollback contracts and obtain separate owner authorization for live operations.

## 6. Offline regression verification

Run the disposable synthetic suite (creates temporary repos under `tempfile.TemporaryDirectory`, never touches tracked files or network):

```bash
python3 -m unittest discover -s tests -p test_dev_git_workflow.py
```

The test verifies endpoint checks, midpoint `exit 125` skip + exact culprit identification, adjacent-skip `exit 2` ambiguity handling, deliberate staging & untracked/sensitive-artifact isolation, stale-base detection without history rewrite, safe `git revert -m 1` tree parity, and relative documentation links.
