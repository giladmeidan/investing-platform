# Definition of done

**Every task**
- [ ] Each acceptance criterion is met. Fast: a test in CI or one look. Full: the verifier saw it work, with the output in the task file.
- [ ] `verify` is green on the latest push.
- [ ] New behaviour has tests. A bug fix has a test that failed before it.
- [ ] No open blocker or major.
- [ ] Nothing outside the brief changed, or the build log says why.
- [ ] Nothing private was added: keys, contact addresses, the owner's list or ideas, copied news or prices.
- [ ] Every limit, time and threshold is a setting with a default.
- [ ] Documents the change made untrue are fixed.
- [ ] The task file's block and Outcome are complete.

**A database change**
- [ ] The migration runs on an empty database and on the current one.
- [ ] It deletes nothing, or the owner said yes.

**A data source**
- [ ] It has an interface and a fake, and tests use no network.
- [ ] Timeout, refusal, empty and odd answers are tested.
- [ ] Every stored value has its source, period, currency and time.
- [ ] Someone who did not build it tried real companies of other kinds, and compared with a second source (`testing.md`).

**A screen**
- [ ] Someone other than the builder opened it.
- [ ] Empty, loading, error and old-data states exist.
- [ ] It works with the keyboard, and at laptop and narrow widths.

**An AI change** (from phase 2)
- [ ] The prompt version changed, and an evaluation ran against the baseline.
- [ ] No safety case got worse.

**A phase**
- [ ] Every exit criterion is shown or marked not met. Nothing is rounded up.
- [ ] The security pass is done.
- [ ] The owner ran the demo and said it is done. The retro's changes are made.
