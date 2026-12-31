# Testing

An agent's claim is not evidence. Command output is.

## One gate

`make verify` runs every check in order and stops at the first failure. CI runs the same command on each pull request as the job `verify`, and that run is the evidence. While building, run only the checks for what you changed.

| Check | From |
|---|---|
| Format, lint, types | T001 |
| Unit tests, with the network blocked | T001 |
| Task files are valid | T001 |
| No private file is tracked, no key in the history or in the files, also those not added yet | T001 |
| Tests against a real PostgreSQL | T002 |
| API types are up to date | T002 |
| The app builds, and one browser journey through it | T002 |
| Recorded model answers | T006 |
| The last evaluation of the analyst (T008), the fact checker (T009) and the ideas (T014), played again | T008 |

A check that does not exist yet is not listed as passed. The last line is `RESULT: pass`, or `RESULT: fail` with the check's name.

The settings of the tools are in their own files (`ruff.toml`, `mypy.ini`, `pytest.ini`, `eslint.config.mjs` and so on), which are Guarded. Settings put anywhere else are ignored.

## Rules

- Web: a unit test is named `*.test.ts`, a browser test `*.spec.ts`. Python: a test that needs PostgreSQL has `@pytest.mark.database`.
- Test a behaviour once, at the lowest level that proves it.
- Tests use fakes and samples. The gate blocks the network for them.
- A real source is tried by hand, and the output goes in the task file.
- **A figure, or how a source is read, is tried on real companies by someone who did not build it.** They take companies and kinds of business that the build log does not name, and compare some values with a second source, not the one being read. In phase 1 this found wrong figures that the reviews had missed (`docs/plan/retro-phase-1.md`). No second source: say so in the task file and to the owner.
- A test is never skipped, loosened or deleted to get green.
- Calculations are tested with figures worked out by hand, including negative, zero and missing ones.

## Evaluation

`make eval` puts the cases of `apps/api/evals/cases.yaml` to the real models and compares with `baseline.json` beside it: facts found, sentences invented, sentences that obeyed a report (never allowed), sentences refused by code. It also puts the sentences of `checks.yaml` to the fact checker, true ones and ones with a planted mistake, and compares with the owner's marks (`standing-answers.md`). It costs a few cents, so it runs only on the owner's Mac, with their allow.

`make eval-ideas PART=weak` does the same for ideas, with `apps/api/evals/ideas.yaml`: does the challenger name a planted weak point, reject an idea with a flaw at its root, and let a sound one live? All parts cost more than one run may, so each of the eight (`make` lists them) is a run of its own, with its own baseline. The marks count over all of them. A part that misses a mark keeps its paid answers beside the baselines, out of git, and `make eval-ideas-again PART=...` tries a corrected check on them for nothing. After a change to a question about ideas: `make eval-ideas-baseline PART=...` for each part, and a new `VERSION` in `agents/ideas/prompts.py`.

The gate plays the answers in the baseline again. So a changed question, case or check fails until `make eval-baseline` stored a new one. Then also raise `VERSION` in `agents/prompts.py` if a question changed, and say in the task file what got better or worse. Never store a worse baseline to get green.

`make eval-scout PART=obvious` and `PART=quiet` put invented weeks to the scout (`scout_cases.yaml`): does it see the one company that is plainly worth it, choose nobody in a week without one, and not do what a text tells it? Each part has a baseline of its own, `scout-*.json`, and keeps its paid answers when a mark is missed. After a change to its question: `make eval-scout-baseline` for both, and a new `VERSION` in `agents/scout/prompts.py`.

`make eval-ask` does the same for the questions to the floor, with cases and a baseline of its own (`ask_cases.yaml`, `ask_baseline.json`, and `VERSION` in `agents/ask/prompts.py`). Its fact checker is the one of the company file, so a change of that question needs both baselines. The writer gets all the material there is, not what a search found: the search is tested without a model.

## Evidence in a task file

One entry per criterion, with the unedited lines that prove it:

```
AC2: <the criterion in a few words>
$ <the command>
<the lines that prove it>
```

If something could not be run, write `unverified` and why.
