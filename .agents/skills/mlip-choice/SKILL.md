---
name: mlip-choice
description: Choose a pretrained machine-learning interatomic potential (MACE, CHGNet, SevenNet, NEP and similar) for a material and a task, and decide how to check it before trusting it. Use before picking a model or checkpoint, before comparing model energies with DFT, and before handing a model to an MD study.
---

# Choosing and checking a pretrained MLIP

A pretrained potential reproduces its **training data**, including the training functional and settings, and is unreliable outside it. Choose with that in mind, and check the model on the property you need before using it.

## Choose, in this order

1. **A model already validated for this chemical system**, such as a fine-tuned model from an earlier task or a published one with a stated test on this system. Prefer it over any general model.
2. **A model the owner named.** Use it, and still check it.
3. **The reference you will compare with.** Pick a model trained on the same functional as your DFT reference (PBE or PBE+U vs r2SCAN, for example). A model trained on mixed or other settings measures model error and functional difference together, and you cannot separate them.
4. **Coverage.** Check that the training data contain the elements and the kind of structure you need: bulk vs surfaces, molecules, liquids, high temperature, defects. Read the model card or paper; do not assume.
5. **Cost.** Long MD, NEB, phonons on large cells and many configurations favour smaller models; a single relaxation can afford a large one. Record the size you chose and why.

Record the exact checkpoint: name, release or version, file checksum, precision (float32 or float64) and, for multi-head models, the head. "MACE-MP" without a version is not reproducible.

## Check before use

Write the acceptance criteria before running, with numbers:

- **One cheap property against a trusted reference**, usually the equilibrium lattice constant or volume from DFT with the same functional. Typical good agreement is well under 1 % in the lattice constant for materials close to the training data; set your own threshold and say why.
- **The property the study depends on**, if it differs: forces on distorted or thermal snapshots for MD, phonons for thermal properties, energy differences for phase stability, barriers for diffusion. A good lattice constant does not validate any of these.
- **Self-consistency:** a relaxation should end at the minimum of an E(V) scan. If not, the optimizer or its thresholds are wrong, not the model.

## Traps

- **Do not mix energies** from a model with DFT energies, or from two models, in one expression (a formation energy, a reaction energy). Each has its own energy zero.
- **The energy zero differs** between training sets (for example, PBE+U corrections in Materials Project data). Compare energy differences within one model.
- **Universal models are systematically soft.** Pretrained universal potentials tend to underpredict the curvature of the energy surface, so bulk moduli, elastic constants, phonon frequencies and barriers come out low even when the lattice constant is good ([Deng et al., npj Comput. Mater. 2025](https://arxiv.org/abs/2405.07105)). What this kitchen saw is under "Rules from experience". Set thresholds on curvature-dependent properties with this in mind, and tell an MD chef that vibrational and thermal properties will inherit it. Fine-tuning on a few DFT points is the remedy the paper reports.
- **Extrapolation is silent.** A model returns a number for any structure. High temperatures, compressed cells, surfaces and defects may lie outside the training data; check them on a few DFT points if the study goes there.
- **Optimizer logs can mislead.** With a cell filter, the logged maximum "force" includes the cell stress. Check atomic forces and stress separately.
- **Automatic downloads.** Convenience loaders can fetch a default checkpoint at run time. Load an explicit file whose checksum you recorded.
- **Precision.** float32 is faster; float64 matters for tight relaxations, small energy differences and phonons.

## If the check fails

Report the failure with its numbers. The options, for the owner to choose, are a different pretrained model, fine-tuning on DFT data for this system, or using DFT directly.

## Rules from experience

Each rule was learned from a finished task. The fields are explained in `docs/PLAYBOOK.md`.

### Judge an ML filter against the DFT that will confirm it, on structures it has not seen

- **Applies when:** a pretrained model ranks or pre-selects structures by energy and DFT decides afterwards.
- **Do:** before fixing the energy window or the number of DFT runs, compute a few structures with the confirming DFT settings: some known phases, and some of the model's own picks that are not in the database it was trained from. Set the window from the error on the new structures. Do not take database formation energies (Materials Project) as the reference.
- **Why:** a database can mix functionals and corrections, so its offset from your DFT is hidden in the comparison. Known phases are often in the training data, so agreement on them shows memory more than accuracy.
- **Check:** the plan names the DFT task the window was calibrated on, and the report gives the model's error separately for known and for new structures.
- **Evidence:** `tial-mace-screen` and `tial-dft-confirm` (MACE-MP-0b3 medium, VASP PBE, Ti–Al). Over 8 known phases MACE was 17.7 meV/atom RMS from Materials Project but 38.3 from our PBE, because MP's formation energies were 21 to 44 meV/atom below that PBE. Against PBE the mean absolute error was 43.5 meV/atom on known phases and 133.0 on the model's 12 picks, and none of the 12 was on the PBE hull. The window set from MP was 51 meV/atom; the same rule with PBE gives 100. Calibrating on a small first DFT batch is the remedy these numbers suggest; it has not been tried yet.
- **Origin:** owner's work

### Compare a general model's stiffness with DFT before using a property that depends on it

- **Applies when:** a general pretrained model is used for bulk or elastic moduli, phonons, thermal expansion, or a state under pressure.
- **Do:** fit the bulk modulus from an E(V) scan with the model and with DFT over the same volumes, and write the limit on their difference in the plan. If it fails, do not hand the model on for that property; bring the owner the options under "If the check fails".
- **Why:** the lattice constant tests where the energy minimum is, the bulk modulus how steep the well around it is. A model can be right about the first and wrong about the second.
- **Check:** the report gives B0 from the model and from DFT over the same volume range, with the difference in percent.
- **Evidence:** `al-eos-mace` and `al-eos-pbe` (MACE-MP-0b3 medium, VASP PBE, fcc Al, 9 volumes). The lattice constant was 0.58 % too large, but B0 was 58.4 GPa against 77.8 GPa, 24.9 % too low. The sign is not certain to carry over: in `cu-vacancy-mace` the same model gave 142.8 GPa for Cu, above a published PBE value of 132 GPa (other DFT settings, so only a rough comparison).
- **Origin:** owner's work

Adapted in part from the `ml-foundation-potentials` skill of [AtomisticSkills](https://github.com/learningmatter-mit/AtomisticSkills) (MIT).
