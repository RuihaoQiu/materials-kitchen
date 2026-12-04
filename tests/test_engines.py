"""Engine file adapters and local inventory; no scientific execution."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from ase.io import read

from materials_kitchen import compute, engines
from materials_kitchen.paths import FIXTURES_DIR


class PreparationTests(unittest.TestCase):
    def test_all_engine_files_round_trip_without_starting_a_process(self):
        atoms = read(FIXTURES_DIR / "structure.extxyz")
        with (
            tempfile.TemporaryDirectory() as temporary,
            patch.object(
                compute.subprocess,
                "run",
                side_effect=AssertionError("preparation launched a process"),
            ),
        ):
            for engine, (filename, format_name, template, _) in engines.INPUTS.items():
                with self.subTest(engine=engine):
                    target = Path(temporary) / engine
                    source = {"sha256": "fixture", "record_id": "sample"}
                    engines.prepare(engine, atoms, target, source=source)
                    restored = read(
                        target / filename,
                        format=format_name,
                        **({"Z_of_type": {1: 14}} if engine == "lammps" else {}),
                    )
                    self.assertEqual(restored.get_chemical_symbols(), atoms.get_chemical_symbols())
                    if engine != "cp2k":
                        np.testing.assert_allclose(restored.cell, atoms.cell, atol=1e-9)
                    np.testing.assert_allclose(restored.positions, atoms.positions, atol=1e-9)
                    record = json.loads((target / "provenance.json").read_text())
                    self.assertEqual(record["source"], source)
                    self.assertEqual(record["length_unit"], "angstrom")
                    self.assertEqual(record["periodicity"], [True] * 3)
                    np.testing.assert_allclose(record["cell"], atoms.cell)
                    for name, digest in record["files"].items():
                        self.assertEqual(
                            hashlib.sha256((target / name).read_bytes()).hexdigest(), digest
                        )
                    self.assertTrue((target / template).read_text())
                    self.assertFalse((target / "POTCAR").exists())
                    before = (target / filename).read_bytes()
                    with self.assertRaises(FileExistsError):
                        engines.prepare(engine, atoms, target)
                    self.assertEqual((target / filename).read_bytes(), before)

    def test_fixture_markers_do_not_claim_convergence(self):
        for engine in engines.INPUTS:
            with self.subTest(engine=engine):
                result = engines.inspect_output(engine, FIXTURES_DIR / f"{engine}.out")
                self.assertFalse(result["prefix_truncated"])
                self.assertNotIn("converged", result)
                if engine == "gpumd":
                    self.assertEqual(result["numeric_rows"], 2)
                    self.assertIn("do not establish", result["completion"])
                else:
                    self.assertTrue(result["completion_marker_seen"])

    def test_missing_marker_and_marker_beyond_prefix_are_not_success(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "output"
            path.write_text("unfinished\n")
            self.assertFalse(engines.inspect_output("vasp", path)["completion_marker_seen"])
            path.write_text("x" * (2 * 1024 * 1024) + "General timing and accounting informations")
            result = engines.inspect_output("vasp", path)
            self.assertTrue(result["prefix_truncated"])
            self.assertFalse(result["completion_marker_seen"])

    def test_nep_header_is_text_only_and_rejects_inconsistent_species(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "nep.txt"
            for text in ("nep4 2 Si O\n", "nep3_zbl 1 Si\n"):
                path.write_text(text)
                result = engines.model_metadata(path)
                self.assertEqual(len(result["species"]), int(text.split()[1]))
            for text in ("pickle blob", "nep4 2 Si", "nep4 0", "nep9 1 Si", "nep4 -1 Si"):
                with self.subTest(text=text):
                    path.write_text(text)
                    with self.assertRaises(ValueError):
                        engines.model_metadata(path)


class InventoryTests(unittest.TestCase):
    def test_inventory_checks_visibility_without_running_engines(self):
        with (
            patch.object(engines.shutil, "which", return_value=None),
            patch.object(engines.importlib.util, "find_spec", return_value=None),
            patch.object(compute.subprocess, "run") as run,
        ):
            result = engines.inventory()
            self.assertIn("awaiting", result["vasp"]["status"])
            self.assertIn("awaiting", result["pytorch"]["status"])
            self.assertEqual(result["nep"]["status"], "metadata adapter only")
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
