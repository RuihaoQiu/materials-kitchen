---
name: general-peer-review
description: Review a local Materials Kitchen research plan, simulation protocol, or results report for scientific validity, missing controls, uncertainty, and reproducibility using the supplied evidence.
---

# Review a materials study

Read the draft or results supplied for review. For a Materials Kitchen task, read its `plan.md` or `report.md` and consult the accompanying `task.json`, `decisions.md`, and provenance records when they bear on a finding. Identify the research question, the main claim or planned observable, and the evidence available for it.

Use the supplied evidence for a local review. If the user requests literature verification, trace the relevant claim to its source and record what the source actually establishes. If a claim needs outside evidence that is unavailable, state what remains unverified.

## Evaluate the methods relevant to the claim

- **DFT and structure calculations.** Check whether the functional, pseudopotentials, convergence settings, cell size, and reference structures support the comparison. A job completion marker indicates that the program reached its footer. Check electronic and ionic convergence separately.
- **Molecular dynamics.** Check the ensemble, timestep, equilibration and sampling windows, cell size, and independent runs. For a transport claim, look for documented trajectory timing, periodic-boundary treatment, a justified fit window, and uncertainty.
- **Machine-learning potentials.** Check that the model and its version suit the compositions and configurations studied. Check for leakage between training and validation sets, a meaningful baseline, comparable units, and errors on the properties that support the claim.
- **Comparable energies.** Every energy in one difference (formation, reaction, adsorption, defect, phase stability) must come from converged runs with the same functional, pseudopotentials, cutoff, k-point density and smearing, or the same model and version. Flag any term from an unconverged run, another setting or another method.
- **Reproducibility.** Check whether a reader can trace each result to the input structure, method and settings, relevant code or model version, and the calculation or data source.

## Write the review

Lead with the most consequential finding. For each finding, cite the draft section, file, or result that supports it, explain the consequence, and propose a specific check or revision. Distinguish a demonstrated flaw from a detail the record leaves open.

For plans, state which controls or decisions matter before execution. For results, identify which claims the current evidence supports and which need stronger evidence. Keep the source files intact during the review.

[Upstream AtomisticSkills peer-review skill](https://github.com/learningmatter-mit/AtomisticSkills/blob/0aee5ec716616344a5420af74a6c43cf92fdc9ce/skills/general-peer-review/SKILL.md)
