# Playbook

The playbook is what the chefs have learned from finished tasks, written as rules. A rule lives in the skill a chef reads for that kind of work, under the heading "Rules from experience". There is no separate store.

## A rule

The heading says what to do, in one line. Under it, six fields in this order:

- **Applies when:** the situation, narrow enough that a chef can tell at once whether the rule concerns the task.
- **Do:** the action.
- **Why:** the reason, so the chef can judge a case the rule did not foresee.
- **Check:** what a reviewer can look for in the outputs or the report to see that the rule was followed.
- **Evidence:** the task or tasks that taught it, the engine version, and what was observed, with numbers. A rule from a paper or documentation cites that instead.
- **Origin:** where the evidence came from, as one of `benchmark (NAME)`, `owner's work` or `literature`, with nothing after it. This shows how much of the playbook was learned on a test we also score ourselves with.

## How a rule is added, changed and removed

- A lesson seen in a task is proposed by the task's review, two at most, under "Proposed rules".
- It becomes a rule when the owner adds it to the skill, or asks a chef to.
- When a later task contradicts or refines a rule, change the rule in place and add the new task to its evidence. A rule that no longer holds is deleted, with the reason in the commit. Git keeps the old text.

## How a rule is used and checked

1. Before planning, the chef reads the rules in the skills for the job, and names in `decisions.md` each one that applies and what it did about it.
2. The review marks every rule that applies to the task: **followed**, **prevented a mistake**, **not followed**, **wrong**, or **too new** for a task older than the rule. The marks are in the "Rules" table of the task's `review.md`.
3. Before changing the playbook, read the marks from all reviews:

```sh
awk '/^## /{on = /^## Rules/} on && /^\|/ {print FILENAME ": " $0}' .kitchen/tasks/*/review.md
```

A rule marked wrong is corrected or deleted in the next pull request. A rule often not followed is unclear or in the wrong skill: rewrite or move it. A rule no task has met stays only while its evidence still holds for the engines and models in use.

The marks say whether a rule was used and whether it misled. They do not measure how much the playbook improves the results; that would need the same tasks run with and without it.

`tests/test_playbook.py` fails when a rule lacks a field, has them out of order, or has an origin outside the three forms.
