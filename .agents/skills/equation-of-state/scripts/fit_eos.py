"""Fit energy-volume points with several equations of state and report how much they agree.

Usage: python fit_eos.py POINTS_FILE [--forms birchmurnaghan vinet murnaghan]

POINTS_FILE has whitespace-separated columns: volume in A^3 and energy in eV first, for the
same cell (per cell or per atom, but consistently). Further columns and lines starting with #
are skipped.
Prints one JSON object. Needs ASE and NumPy. It reports fits and warnings; judging them is yours.
"""

import argparse
import json

import numpy as np
from ase.eos import EquationOfState
from ase.units import GPa

DEFAULT_FORMS = ["birchmurnaghan", "vinet", "murnaghan"]
MIN_POINTS = 5
EDGE_FRACTION = 0.15  # a minimum this close to either end of the scanned range is flagged
MEV_PER_EV = 1000.0


def fit_one(volumes: np.ndarray, energies: np.ndarray, form: str) -> dict:
    eos = EquationOfState(volumes, energies, eos=form)
    eos.fit()
    e0, b0, b0_prime, v0 = eos.eos_parameters
    residuals = energies - eos.func(volumes, *eos.eos_parameters)
    return {
        "V0_A3": round(float(v0), 4),
        "E0_eV": round(float(e0), 6),
        "B0_GPa": round(float(b0 / GPa), 2),
        "B0_prime": round(float(b0_prime), 2),
        "rms_residual_meV": round(float(np.sqrt(np.mean(residuals**2)) * MEV_PER_EV), 3),
    }


def warnings_for(volumes: np.ndarray, energies: np.ndarray, fits: dict) -> list[str]:
    warnings = []
    if len(volumes) < MIN_POINTS:
        warnings.append(f"only {len(volumes)} points; use at least {MIN_POINTS}")
    lowest = int(np.argmin(energies))
    if lowest in (0, len(volumes) - 1):
        warnings.append("the lowest energy is at an end of the scan; the minimum is not bracketed")
    span = volumes.max() - volumes.min()
    for form, fit in fits.items():
        margin = min(fit["V0_A3"] - volumes.min(), volumes.max() - fit["V0_A3"])
        if margin < EDGE_FRACTION * span:
            warnings.append(f"{form}: V0 lies near or outside the edge of the scanned range")
    return warnings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("points")
    parser.add_argument("--forms", nargs="+", default=DEFAULT_FORMS)
    arguments = parser.parse_args()
    volumes, energies = np.loadtxt(arguments.points, comments="#", usecols=(0, 1), unpack=True)
    order = np.argsort(volumes)
    volumes, energies = volumes[order], energies[order]
    fits = {form: fit_one(volumes, energies, form) for form in arguments.forms}
    b0_values = [fit["B0_GPa"] for fit in fits.values()]
    v0_values = [fit["V0_A3"] for fit in fits.values()]
    report = {
        "points": len(volumes),
        "volume_range_A3": [round(float(volumes.min()), 4), round(float(volumes.max()), 4)],
        "fits": fits,
        "spread_between_forms": {
            "V0_A3": round(max(v0_values) - min(v0_values), 4),
            "B0_GPa": round(max(b0_values) - min(b0_values), 2),
        },
        "warnings": warnings_for(volumes, energies, fits),
    }
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
