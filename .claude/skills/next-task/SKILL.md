---
name: next-task
description: Take one task from brief to merged. Use when the owner says "next task", "continue" or "do T###".
argument-hint: "[task id]"
---
Task: $ARGUMENTS. If empty, the first open task of `python3 scripts/tasks.py board` whose dependencies are done.

1. Read `HANDOFF.md`, `docs/process/standing-answers.md` and the task file. Its phase must be approved by the owner. If not, stop and ask.
2. Ask once: every question only the owner can answer, in one list, each with a recommendation. Go on with what does not depend on them.
3. Create `task/T###-slug` from the latest `main`. Keep the task file's block current.
4. **Brief.** Fast: write it yourself. Full: `planner`, unless the brief is there. Compare a brief that was written earlier with the code as it is now, and correct it inside its scope.
5. **Build.** Start `builder` with the task file, or build it yourself. Then you never review it. Push and open a draft pull request, so that CI runs.
6. **Review.** Start `reviewer` without waiting for CI. Send all blockers and majors back in one pass, and check each fix against its finding yourself.
7. **Prove.** Full: `verifier`. Fast: open a changed screen yourself.
8. **Land** with the `land` skill.

Blocked: write why in `waits`, tell the owner, and take another task. Never wait in silence.

Report in a few lines: what works now, how to try it, what is not done, what is next.
