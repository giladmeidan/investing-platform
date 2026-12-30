---
name: land
description: Check that a finished pull request is ready, and merge it. Use when a task is built, reviewed and (full track) verified.
argument-hint: "[pull request number]"
---
Pull request: $ARGUMENTS

1. Read the diff yourself. Agents' reports are claims. Look for anything private: this repository is public.
2. Complete the task file: Outcome, `status: done`, `pr`, `done`, `spend`.
3. Merge `main` into the branch once, push, and mark the pull request ready.
4. Let CI finish in the background. Red: read the first real error. One repeat for a failure that has nothing to do with the change; red twice is a bug.
5. Run `python3 scripts/land_check.py <N>`.
   - **Guarded:** stop. Say in the project that it waits for a reader who did not build it. That reader checks out `main`, reads the whole diff, runs the check from there and merges only if no check gets weaker.
   - **Red** (`docs/process/standing-answers.md`): ask the owner in this conversation. The script cannot see everything that is Red, so you must.
   - **NOT READY:** fix what it lists.
6. Merge exactly the commit that was checked, squashed: `gh api -X PUT repos/{owner}/{repo}/pulls/<N>/merge -f merge_method=squash -f sha=<sha>`.
7. If the merge is refused, stop and tell the owner. Never try another way.
