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

- A lesson seen in a task starts as an Open item under Agent in `docs/IMPROVEMENTS.md`, naming the task.
- It becomes a rule through a pull request the owner approves. The item then moves to Done.
- When a later task contradicts or refines a rule, change the rule in place and add the new task to its evidence. A rule that no longer holds is deleted, with the reason in the Done entry. Git keeps the old text.

`tests/test_playbook.py` fails when a rule lacks a field, has them out of order, or has an origin outside the three forms.
