import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/algosynth/scripts/validate_search_plan.py"
SPEC = importlib.util.spec_from_file_location("validate_search_plan", SCRIPT)
CHECKER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECKER)


class SearchPlanValidationTests(unittest.TestCase):
    def plan(self):
        return {"version": 1, "batch_size": 65536, "threads": 256,
                "check_mode": "early_exit", "sample_order": "original"}

    def test_default_and_supported_boundaries(self):
        self.assertEqual(CHECKER.validate(self.plan()), self.plan())
        for batch in (1, 2, 1 << 22):
            for threads in (64, 128, 256, 512):
                value = {**self.plan(), "batch_size": batch, "threads": threads,
                         "check_mode": "full_samples", "sample_order": "reverse"}
                self.assertEqual(CHECKER.validate(value), value)

    def test_reject_missing_extra_and_nonobject(self):
        values = [[], None, {}, {**self.plan(), "extra": 0}]
        for field in self.plan():
            values.append({key: value for key, value in self.plan().items() if key != field})
        for value in values:
            with self.subTest(value=value), self.assertRaises(ValueError):
                CHECKER.validate(value)

    def test_integer_fields_reject_bool_float_strings_and_out_of_range(self):
        invalid = {"version": [True, 1.0, "1", 0, 2],
                   "batch_size": [True, 65536.0, "65536", 0, -1, 3, (1 << 22) + 1, 1 << 23],
                   "threads": [True, 64.0, "64", 1, 32, 1024]}
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    CHECKER.validate({**self.plan(), field: value})

    def test_unknown_modes_and_nonstring_enums(self):
        for field in ("check_mode", "sample_order"):
            for value in ("", "random", "EARLY_EXIT", " original", True, [], {}):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    CHECKER.validate({**self.plan(), field: value})

    def test_reject_duplicate_keys_and_nonfinite_json(self):
        original = json.dumps(self.plan())
        values = [original.replace('"version": 1', '"version": 1, "version": 1'),
                  original.replace('"batch_size": 65536', '"batch_size": NaN'),
                  original.replace('"batch_size": 65536', '"batch_size": Infinity')]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "plan.json"
            for value in values:
                path.write_text(value)
                with self.subTest(value=value), self.assertRaises(ValueError):
                    CHECKER.load(path)

    def test_cli_fixture_normalization_and_input_preservation(self):
        fixture = ROOT / "skills/algosynth/assets/default-search-plan.json"
        original = fixture.read_bytes()
        result = subprocess.run([sys.executable, str(SCRIPT), str(fixture)],
                                capture_output=True, text=True, check=True)
        summary = json.loads(result.stdout)
        self.assertEqual(summary, {"valid": True, "cuda_required": True, "plan": self.plan()})
        result = subprocess.run([sys.executable, str(SCRIPT), str(fixture), "--normalize"],
                                capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout), self.plan())
        self.assertEqual(fixture.read_bytes(), original)

    def test_cli_rejects_invalid_plan_without_changing_it(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "invalid.json"
            text = json.dumps({**self.plan(), "batch_size": 3})
            path.write_text(text)
            result = subprocess.run([sys.executable, str(SCRIPT), str(path)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("batch_size", result.stderr)
            self.assertEqual(path.read_text(), text)


if __name__ == "__main__":
    unittest.main()
