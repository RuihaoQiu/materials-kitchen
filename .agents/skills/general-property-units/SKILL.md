---
name: general-property-units
description: Check and convert energy, force, stress, and pressure units in Materials Kitchen inputs and results, especially when comparing VASP, ASE, and machine-learning potential outputs.
---

# Atomistic property units

Use the files, column headers, and metadata supplied with the task. For each value, identify the producing code or calculator, its version, the exact output field, and any conversion already applied by the parser. Report an unspecified unit, sign, or normalization as unresolved.

## Compare like quantities

| Quantity | Comparison unit | Check before comparing |
| --- | --- | --- |
| Total energy | eV per configuration | The structures, energy definitions, and reference energies are comparable. |
| Energy per atom | eV/atom | Divide each configuration's total energy by its own atom count. Convert eV/atom to meV/atom by multiplying by 1,000. |
| Atomic force | eV/Å | Match atom order and Cartesian axes. State whether an error metric uses components or per-atom vector norms. |
| Stress | eV/Å³ | Match the sign convention, coordinate basis, and component order. ASE's six-component order is `xx, yy, zz, yz, xz, xy`. |
| Hydrostatic pressure | GPa | For tension-positive stress in GPa, pressure is the negative mean of the three diagonal components. |

## Convert stress explicitly

- Multiply GPa by `0.006241509074` to get eV/Å³. One kilobar (VASP `kB`) equals 0.1 GPa. These factors preserve sign.
- Raw VASP stress uses positive diagonal components for compression. ASE uses positive stress for tension. For a raw VASP component in kbar, the conversion to ASE is `-value * 0.1 * 0.006241509074`. A raw diagonal value of +10 kbar becomes −0.006241509074 eV/Å³. Check whether the parser has already converted the value or sign.
- Check the units of the exact ML calculator output field. A raw model and its ASE wrapper can use different units. Verify the wrapper's settings before converting its stress.
- Confirm that the output contains a full stress tensor before comparing components. VASP with `ISIF=1` provides a reliable trace only.

Report the original value and units, the conversion applied, and the converted value and units. Keep the source value with the result so the conversion can be checked later.

[VASP stress convention](https://vasp.at/wiki/ISIF) · [Upstream AtomisticSkills units reference](https://github.com/learningmatter-mit/AtomisticSkills/blob/0aee5ec716616344a5420af74a6c43cf92fdc9ce/skills/general-property-units/SKILL.md)
