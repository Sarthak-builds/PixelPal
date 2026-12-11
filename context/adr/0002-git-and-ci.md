---
status: accepted
---
# Git workflow and CI

One branch per phase (`phase/NN-name`). Conventional Commits. Merge commit only: no squash, no rebase, so the history shows each step of the learning. No push to `main`, no force-push. The owner approves every commit, push, and PR.

CI runs on GitHub Actions for each PR: `ruff check`, `mypy src`, and unit tests. The CI workflow is the first task of phase 01. The 80% coverage gate on `src/` is confirmed in phase 01, when the first code exists.
