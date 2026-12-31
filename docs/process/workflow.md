# How work gets done

One owner directs AI agents. This is the path of every task.

## Two tracks

| | Fast | Full |
|---|---|---|
| For | Documentation, tools, small screens, ordinary code | Anything in the list below |
| Brief | The session writes it, 60 lines at most | `planner`, 100 lines at most |
| Build | `builder`, or the session itself | The same, in steps when big |
| Review | `reviewer`, once | `reviewer`, once |
| Proof | CI, and one look at a changed screen | `verifier` runs each acceptance criterion, then CI |

**Full track when the change touches:**
- a database change
- a new outside source, or how outside text is read
- code that calculates or checks a figure
- prompts, agents, tools, model choice or the spending limit
- secrets, or which addresses the app listens on

A fast task that turns out to touch the list becomes full at once. A full task never becomes fast to save time.

## The path

1. **Plan the phase** (`plan-phase`). The owner sees all its tasks, risks and questions together and approves once.
2. **Brief.** `tasks/T###-slug.md`, with acceptance criteria that can be checked.
3. **Build.** Branch `task/T###-slug` from the latest `main`. Tests first.
4. **Open a draft pull request.** CI runs the whole gate while the review runs. Nobody waits for one before the other.
5. **Review.** One round, never by whoever built it. Every blocker and major is fixed, and the session checks each fix against its finding, and on another case of the same fault. The fix names the other places with the same assumption, and what was done there.
6. **Verify** (full track).
7. **Land** (`land` skill). The session that built it merges it, unless it is Guarded or Red (`standing-answers.md`). Code that chooses a figure, reads a source or runs an agent is Guarded.
8. **Demo.** At the end of a phase the owner runs it, in about 15 minutes. From the rehearsal to the owner's run, nothing that the demo shows is merged.
9. **Retro.** Short. What slowed us down or slipped through becomes a check first, a written rule second.

## Findings

| Severity | What happens |
|---|---|
| Blocker, major | Fixed before the merge. If the fix is bigger than the task, the owner decides |
| Minor, about 10 lines in a file already touched | Fixed in the same pass |
| Other minor | One line in `tasks/LATER.md` with what would bring it back, or dropped |

A finding never becomes a task by itself.

## Size

- **One task is one thing the owner can try,** with its data, API, screen and tests together.
- Nothing is built before something uses it.
- Work that no exit criterion needs goes to `tasks/LATER.md`.
- The owner sees a new screen before a later task builds on it.

## The task file

Each stage writes its own section and edits no other. The block on top holds the state: `todo planned building review verifying done blocked`. Link to code instead of retelling it.

## Working side by side

At most two tasks are built at once, never with the same files, and never two with a database change. A blocked task says why; the session takes the next one.

## Questions

Look in `standing-answers.md` first. A technical choice is not a question: decide it and note it in the build log. The rest is asked once, in the thread, in one list with a recommendation each, and the answer is written into the task file.

## Git

- Everything reaches `main` by pull request, squash-merged, with `verify` green on the latest push.
- Never rebase, amend or force-push a pushed branch. Merge `main` in once, just before landing.
- The last commit carries the bookkeeping: state, pull request number, date, outcome.
- A pull request says in a few lines what now works, and links the task file.

## Agents

| Agent | Job | Model, effort |
|---|---|---|
| `planner` | Full-track briefs, phase plans | Opus, high |
| `builder` | Code and tests | Sonnet, high |
| `reviewer` | Code, tests, security and screens, with fresh eyes | Opus, high |
| `verifier` | Runs the software against each criterion | Sonnet, medium |

An evaluation agent joins with the first AI task. A specialist reviewer is added when a retro shows that something slipped through. At the end of each phase the `reviewer` makes one security pass over everything merged in it.
