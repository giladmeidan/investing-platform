---
name: new-adr
description: Record a decision that is expensive to reverse, such as a dependency, a data rule or a security boundary. Use in the same pull request as the change.
argument-hint: "[title]"
---
1. Look in `docs/decisions/README.md` for the next number and for a record that already covers it. To change one, write a new record and mark the old one as replaced.
2. Copy `docs/decisions/TEMPLATE.md` to `docs/decisions/ADR-0NN-title.md`, for: $ARGUMENTS
3. Be honest about the cost, name what you rejected, and give a "revisit when" that can be observed.
4. Add the row to the index, and correct any rule or document it changes.

A choice that is cheap to change belongs in the task's build log instead.
