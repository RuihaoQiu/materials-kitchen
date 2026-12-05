# Improvements

The kitchen's to-do list and record of fixes. See the "Improving the kitchen" rules in [AGENTS.md](AGENTS.md).

1. Using MK on a task, note any friction in the task's `report.md` and add it here under **Open**.
2. Fix it in a separate builder session on a branch: kitchen problems get code plus a test that fails before the fix; agent problems get a change to `AGENTS.md`, `docs/` or a skill.
3. When the PR is merged, move the item to **Done** with the date and PR, and add an **Eval** line: what a future end-to-end check of the agent and kitchen should verify.

## Open

- [ ] Prepared inputs aren't linked to the source they came from: `mk prepare` takes a file path, so the ledger can't show which saved source output it used.
- [ ] `mk inspect-output` reports only a completion marker; it gives no facts such as final energy, SCF steps, maximum force or warnings.
- [ ] Attempts can't be compared: `mk task show` lists them but not what differs in their inputs and results.
- [ ] `source_report.py` is more complicated than its job needs.
- [ ] `models.py` has its own HTTP downloader instead of using the bounded one in `sources/http.py`.

## Done

<!-- - [x] YYYY-MM-DD What changed (PR #N)
       - Eval: what an end-to-end check should verify. -->
