# Improvements

The kitchen's to-do list and record of fixes. See the "Improving the kitchen" rules in [AGENTS.md](AGENTS.md).

1. Using MK on a task, note any friction in the task's `report.md` and add it here under **Open**.
2. Fix it in a separate builder session on a branch: kitchen problems get code plus a test that fails before the fix; agent problems get a change to `AGENTS.md`, `docs/` or a skill.
3. When the PR is merged, move the item to **Done** with the date and PR, and add an **Eval** line: what a future end-to-end check of the agent and kitchen should verify.

## Open

- [ ] `mk inspect-output` reports only a completion marker; it gives no facts such as final energy, SCF steps, maximum force or warnings.
- [ ] Attempts can't be compared: `mk task show` lists them but not what differs in their inputs and results.
- [ ] `source_report.py` is more complicated than its job needs.
- [ ] `models.py` has its own HTTP downloader instead of using the bounded one in `sources/http.py`.
- [ ] An MP bundle's `provenance.json` gives the identifier "custom API query"; the requested `material_ids` appear only in the ledger, so the bundle alone doesn't say which material it holds. (Found in task batio3-tetragonal-relax.)
- [ ] Extracting a structure from a saved MP bundle needs a hand-written script. MK could offer this format conversion, recorded in the ledger. (batio3-tetragonal-relax)
- [ ] Files the agent writes into an attempt (INCAR, KPOINTS, POTCAR.spec, extracted CIF) aren't recorded in the ledger; there's no command to record agent-written inputs with checksums. (batio3-tetragonal-relax)
- [ ] No `mk` command shows which settings are configured; `mk catalog` lists setting names but not whether each is set. (batio3-tetragonal-relax)
- [ ] COD didn't respond (ReadTimeout), and the COD connector can only fetch a CIF by ID, not search by formula. (batio3-tetragonal-relax)

## Done

- [x] 2026-12-05 `mk prepare --derived-from BUNDLE` links a prepared structure to the saved source bundle it was extracted from, after checking the bundle's artifact still matches its provenance (PR #10)
  - Eval: in a task that fetches from a source and prepares inputs, the prepare ledger entry lists the source entry's output (same path and sha256) among its inputs.

<!-- - [x] YYYY-MM-DD What changed (PR #N)
       - Eval: what an end-to-end check should verify. -->
