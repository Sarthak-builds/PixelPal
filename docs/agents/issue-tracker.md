# Issue tracker: phase specs

Work items are task checklists in `context/feature-specs/`. Status lives in `context/progress-tracker.md`. There is no GitHub issue board.

## Conventions
- One phase = one spec file `context/feature-specs/NN-name.md`.
- Each `### N.M Title — Mode` heading in a spec is one ticket. One ticket = one session.
- Statuses: `not started`, `in progress`, `blocked`, `done`. The spec header holds the phase status. The tracker holds the current task.
- The tracker's "Now" block names the active spec and task.

## When a skill says "publish to the issue tracker"
Create a new spec file in `context/feature-specs/` from the template in CLAUDE.md, or add new `### N.M` tasks to the active spec. Then update the tracker.

## When a skill says "fetch the relevant ticket"
Read the active spec named in `context/progress-tracker.md`. Read only the task for the current session, plus the spec's Goal, Scope, and Acceptance criteria.

## When a skill says "triage"
Move a task between statuses by editing the spec header and the tracker. Record a blocker in the tracker's Blockers section.
