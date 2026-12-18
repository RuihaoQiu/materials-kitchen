# VASP messages: likely cause and what to try

Match on the key word; the full wording varies between versions. "Try" lists candidates in the order to try them, one per attempt.

| Key word in the message | What it means | Likely causes | Try |
| --- | --- | --- | --- |
| `ZBRENT: fatal error in bracketing` | The line minimisation of the conjugate-gradient optimizer (IBRION = 2) could not bracket the minimum | Noisy forces close to the minimum; forces and energies inconsistent (EDIFF too loose, smearing) | Restart from CONTCAR; tighter EDIFF; IBRION = 1 near the minimum; smaller POTIM. If the forces are already below the target, the relaxation may simply be finished |
| `EDDDAV` with `ZHEGV` or `ZHEEV failed`, or `Sub-Space-Matrix is not hermitian in DAV` | The Davidson diagonalisation failed | Bad starting wavefunctions; atoms too close; numerical trouble in the default algorithm | Check the geometry; start without WAVECAR; ALGO = Normal or All; more bands |
| `ZPOTRF` (`LAPACK: Routine ZPOTRF failed`) | Orthonormalisation of the wavefunctions failed | Usually the same causes as EDDDAV; sometimes after a large ionic step | Check the geometry and the previous step; start without WAVECAR; another ALGO; smaller POTIM |
| `BRMIX: very serious problems the old and the new charge density differ` | The density mixer received inconsistent densities | Restart from a CHGCAR or WAVECAR of a different cell or setting; symmetry changed during the run; mixing too aggressive | Start without CHGCAR and WAVECAR; lower AMIX/BMIX; if symmetry changed, fix the structure or set ISYM = 0 and record why |
| `TOO FEW BANDS` (the highest band is occupied at some k-points) | Not enough empty bands | NBANDS too small for a metal, for smearing, or for a magnetic system | Increase NBANDS (about 20–30 % above the default is a common start) |
| `SGRCON` (non-integer element in a rotation matrix), `inverse of rotation matrix was not found`, `RHOSYG`, `POSMAP` | The symmetry analysis is inconsistent with the coordinates | Coordinates are almost, but not exactly, symmetric; SYMPREC mismatched to the coordinate precision | Symmetrise the structure, or adjust SYMPREC (the message often says which way); ISYM = 0 as a last resort, recorded |
| `PRICEL: found a more primitive cell` | The cell is a supercell of a smaller cell | Intended for supercells and defects; unintended if you meant a primitive cell | Nothing, if the supercell is intended. Otherwise check the structure |
| `The distance between some ions is very small` | Two atoms are unphysically close | Wrong coordinates, units, or a conversion error | Do not continue. Fix the structure |
| No VASP message; stderr shows `killed`, `oom`, `Bus error`, or the scheduler's memory message | The job ran out of memory | Too many plane waves or k-points per core; KPAR or NCORE choices | More nodes or memory; check the KPAR and NCORE layout; LREAL = Auto for large cells |
| No VASP message; the scheduler reports the run limit | Wall time ran out | Underestimated cost; a stalled SCF | Find out whether SCF stalled (OSZICAR) before simply asking for more time |
| `EDWAV: internal error, the gradient is not orthogonal` | The wavefunction update failed | Often a build or compiler problem; sometimes ALGO-specific | Another ALGO; if it repeats on simple systems, report the build |

If a message is not listed, search the VASP forum for its key word and record what you find as evidence for the fix.
