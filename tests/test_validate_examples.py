import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/algosynth/scripts/validate_examples.py"
SPEC = importlib.util.spec_from_file_location("validate_examples", SCRIPT)
CHECKER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECKER)


class ExampleValidationTests(unittest.TestCase):
    def row(self, value):
        return {"x": value, "y": 0, "out": 0}

    def test_uint64_boundaries_and_formats(self):
        values = [0, 1, (1 << 63), (1 << 64) - 1,
                  "18446744073709551615", "0xffffffffffffffff", "0007"]
        normalized, unique = CHECKER.validate([self.row(value) for value in values])
        self.assertEqual(unique, 5)
        self.assertEqual(normalized[-1]["x"], "7")
        self.assertEqual(normalized[-2]["x"], str((1 << 64) - 1))

    def test_reject_non_uint64_values(self):
        for value in [True, False, 1.0, None, [], {}, -1, 1 << 64,
                      "-1", "+1", " 1", "1 ", "1.0", "1e3", "0x", ""]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                CHECKER.validate([self.row(value)])

    def test_same_input_different_output_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "example 2 conflicts with example 1"):
            CHECKER.validate([self.row("0x1"), {"x": 1, "y": 0, "out": 1}])

    def test_consistent_duplicate_is_retained_and_counted(self):
        normalized, unique = CHECKER.validate([self.row(1), self.row("1")])
        self.assertEqual(len(normalized), 2)
        self.assertEqual(unique, 1)

    def test_all_fields_are_validated(self):
        for field in ("x", "y", "out"):
            row = self.row(0)
            row[field] = False
            with self.subTest(field=field), self.assertRaises(ValueError):
                CHECKER.validate([row])

    def test_reject_empty_nonarray_and_bad_rows(self):
        for value in [[], {}, None, [None], [{}], [{"x": 0, "y": 0}],
                      [{"x": 0, "y": 0, "out": 0, "extra": 1}]]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                CHECKER.validate(value)

    def test_reject_ambiguous_json_and_nonfinite_values(self):
        for content in ['[{"x":0,"x":1,"y":0,"out":0}]',
                        '[{"x":NaN,"y":0,"out":0}]',
                        '[{"x":Infinity,"y":0,"out":0}]']:
            with self.subTest(content=content), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "input.json"
                path.write_text(content, encoding="utf-8")
                with self.assertRaises(ValueError):
                    CHECKER.load(path)

    def test_cli_validates_real_fixture_and_normalizes(self):
        fixture = ROOT / "skills/algosynth/assets/xor.json"
        result = subprocess.run([sys.executable, str(SCRIPT), str(fixture)],
                                text=True, capture_output=True, check=True)
        self.assertEqual(json.loads(result.stdout),
                         {"valid": True, "rows": 6, "unique_inputs": 6,
                          "duplicate_rows": 0})
        result = subprocess.run([sys.executable, str(SCRIPT), str(fixture), "--normalize"],
                                text=True, capture_output=True, check=True)
        self.assertTrue(all(type(value) is str
                            for row in json.loads(result.stdout) for value in row.values()))

    def test_cli_error_is_nonzero_and_input_is_unchanged(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.json"
            content = '[{"x":false,"y":0,"out":0}]'
            path.write_text(content, encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), str(path)],
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("example 1.x", result.stderr)
            self.assertEqual(path.read_text(encoding="utf-8"), content)


if __name__ == "__main__":
    unittest.main()
