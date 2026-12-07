import importlib.util
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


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


class LoopValidationTests(unittest.TestCase):
    def problem(self):
        return {"machine": {"kind": "foreach-u64", "parameters": 1,
                            "initial": [{"param": 0}, {"const": 0}],
                            "body": [], "result": 0},
                "grammar": [{"op": "add", "dst": 0,
                             "args": [{"reg": 0}, {"item": True}]}],
                "examples": [{"values": [], "parameters": ["0xffffffffffffffff"],
                              "output": "18446744073709551615"},
                             {"values": [1, 2], "parameters": [3], "output": 6}]}

    def test_real_loop_fixtures_and_normalization(self):
        for fixture in sorted((ROOT / "skills/algosynth/assets/loops").glob("*.json")):
            with self.subTest(fixture=fixture.name):
                normalized, unique = CHECKER.load(fixture)
                self.assertEqual(normalized["machine"]["kind"], "foreach-u64")
                self.assertGreater(unique, 0)
                self.assertTrue(all(type(row["output"]) is str for row in normalized["examples"]))
                self.assertEqual(CHECKER.validate_loop(normalized)[0], normalized)
        normalized, _ = CHECKER.validate_loop(self.problem())
        self.assertEqual(normalized["examples"][0]["values"], [])
        self.assertEqual(normalized["machine"]["initial"][0], {"param": 0})
        self.assertEqual(normalized["machine"]["initial"][1], {"const": "0"})

    def test_loop_duplicates_use_array_and_parameter_values(self):
        data = self.problem()
        data["examples"].append({"values": [], "parameters": [(1 << 64) - 1],
                                 "output": "0xffffffffffffffff"})
        normalized, unique = CHECKER.validate_loop(data)
        self.assertEqual((len(normalized["examples"]), unique), (3, 2))
        data["examples"][-1]["output"] = 0
        with self.assertRaisesRegex(ValueError, "example 3 conflicts with example 1"):
            CHECKER.validate_loop(data)

    def test_zero_parameters_and_maximum_registers(self):
        data = self.problem()
        data["machine"].update(parameters=0, initial=[{"length": True}] * 32, result=31)
        data["grammar"][0]["dst"] = 31
        data["examples"] = [{"values": [], "parameters": [], "output": 0}]
        CHECKER.validate_loop(data)
        data["grammar"][0]["args"][0] = {"param": 0}
        with self.assertRaises(ValueError):
            CHECKER.validate_loop(data)

    def test_reject_loop_machine_shape_and_bounds(self):
        changes = [("kind", "other"), ("parameters", True), ("parameters", 33),
                   ("parameters", -1), ("initial", []), ("initial", [{"const": 0}] * 33),
                   ("result", 2), ("result", False), ("body", {})]
        for key, value in changes:
            data = self.problem()
            data["machine"][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                CHECKER.validate_loop(data)
        for key in ("machine", "grammar", "examples"):
            data = self.problem()
            del data[key]
            with self.subTest(missing=key), self.assertRaises(ValueError):
                CHECKER.validate_loop(data)

    def test_reject_invalid_operands_and_initial_state(self):
        for value in [{"reg": 2}, {"reg": True}, {"reg": "0"}, {"param": 1},
                      {"const": False}, {"item": 1}, {"index": False}, {"length": None},
                      {"item": True, "reg": 0}, {"memory": 0}, {}]:
            data = self.problem()
            data["grammar"][0]["args"][0] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                CHECKER.validate_loop(data)
        for value in [{"reg": 0}, {"item": True}, {"index": True}]:
            data = self.problem()
            data["machine"]["initial"][0] = value
            with self.subTest(initial=value), self.assertRaises(ValueError):
                CHECKER.validate_loop(data)

    def test_select_arity_and_unknown_instruction_are_rejected(self):
        data = self.problem()
        select = {"op": "select", "dst": 0,
                  "args": [{"reg": 1}, {"item": True}, {"const": 0}]}
        data["grammar"] = [select]
        CHECKER.validate_loop(data)
        for change in [{"args": select["args"][:2]}, {"op": "call"},
                       {"op": []}, {"dst": True}, {"dst": -1}, {"extra": 1}]:
            data["grammar"] = [{**select, **change}]
            with self.subTest(change=change), self.assertRaises(ValueError):
                CHECKER.validate_loop(data)
        data["grammar"] = []
        with self.assertRaises(ValueError):
            CHECKER.validate_loop(data)

    def test_loop_samples_reject_bad_words_and_parameter_count(self):
        for change in [{"values": [False]}, {"values": [1.0]}, {"values": [-1]},
                       {"parameters": []}, {"parameters": [True]}, {"output": 1 << 64},
                       {"values": {}}, {"parameters": "1"}, {"extra": 0}]:
            data = self.problem()
            data["examples"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                CHECKER.validate_loop(data)
        data = self.problem()
        data["examples"] = []
        with self.assertRaises(ValueError):
            CHECKER.validate_loop(data)

    def test_row_and_word_budgets_are_finite(self):
        with self.assertRaises(ValueError):
            CHECKER.validate([{"x": 0, "y": 0, "out": 0}] * 4097)
        data = self.problem()
        data["examples"] = [deepcopy(data["examples"][0])] * 4097
        with self.assertRaises(ValueError):
            CHECKER.validate_loop(data)
        with patch.object(CHECKER, "MAX_SEARCH_WORDS", 1):
            with self.assertRaisesRegex(ValueError, "array words"):
                CHECKER.validate_loop(self.problem())

    def test_loop_cli_auto_detection_and_explicit_format(self):
        fixture = ROOT / "skills/algosynth/assets/loops/infer_conditional_count.json"
        original = fixture.read_bytes()
        result = subprocess.run([sys.executable, str(SCRIPT), str(fixture)],
                                text=True, capture_output=True, check=True)
        summary = json.loads(result.stdout)
        self.assertEqual((summary["format"], summary["registers"], summary["rows"]),
                         ("foreach-u64", 2, 4))
        result = subprocess.run([sys.executable, str(SCRIPT), str(fixture), "--normalize"],
                                text=True, capture_output=True, check=True)
        CHECKER.validate_loop(json.loads(result.stdout))
        result = subprocess.run([sys.executable, str(SCRIPT), str(fixture), "--format", "scalar"],
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(fixture.read_bytes(), original)


class CalculusValidationTests(unittest.TestCase):
    def term(self, coefficient="1", **fields):
        return {"coefficient": coefficient, "power": 1, "exp": 1,
                "trig": "none", "frequency": 0, **fields}

    def problem(self, *terms):
        return {"kind": "definite-integral", "integrand": list(terms),
                "lower": "0", "upper": "1"}

    def test_normalizes_exact_coefficients_and_combines_like_terms(self):
        value = self.problem(self.term("2/6"), self.term("+1/6"),
                             self.term("0", power=0), self.term("-2", power=2))
        normalized, count = CHECKER.validate_calculus(value)
        self.assertEqual(count, 2)
        self.assertEqual([row["coefficient"] for row in normalized["integrand"]],
                         ["1/2", "-2"])
        self.assertEqual(CHECKER.validate_calculus(normalized), (normalized, count))
        self.assertEqual(value["integrand"][0]["coefficient"], "2/6")

    def test_zero_integrand_and_oriented_bounds_are_valid(self):
        value = self.problem(self.term("1"), self.term("-1"))
        value.update(lower="3/2", upper=-2)
        normalized, count = CHECKER.validate_calculus(value)
        self.assertEqual((normalized["integrand"], count), ([], 0))
        self.assertEqual((normalized["lower"], normalized["upper"]), ("3/2", "-2"))
        self.assertEqual(CHECKER.validate_calculus(
            {"kind": "antiderivative", "integrand": []})[1], 0)

    def test_rejects_inexact_ambiguous_or_unbounded_rationals(self):
        bad = [True, False, 1.0, None, [], {}, "1.0", "1e3", "0x1", " 1", "1 ",
               "1/0", "1/-2", "1/02", "1/2/3", "1" * 129,
               1 << 63, -(1 << 63), f"1/{1 << 63}"]
        for value in bad:
            with self.subTest(value=value), self.assertRaises(ValueError):
                CHECKER.validate_calculus(self.problem(self.term(value)))
        for bound in ("lower", "upper"):
            value = self.problem(self.term())
            value[bound] = False
            with self.subTest(bound=bound), self.assertRaises(ValueError):
                CHECKER.validate_calculus(value)

    def test_rejects_invalid_schema_and_term_ranges(self):
        values = [None, [], {}, {"kind": "other", "integrand": []},
                  {"kind": "antiderivative", "integrand": [], "lower": "0"},
                  {"kind": "definite-integral", "integrand": [], "lower": "0"},
                  self.problem(*[self.term()] * 65)]
        for term in [{}, self.term(extra=0), self.term(power=-1), self.term(power=9),
                     self.term(power=True), self.term(exp=-17), self.term(exp=17),
                     self.term(trig=[]), self.term(trig="tan"), self.term(frequency=1),
                     self.term(trig="sin", frequency=0), self.term(trig="cos", frequency=17)]:
            values.append(self.problem(term))
        for value in values:
            with self.subTest(value=value), self.assertRaises(ValueError):
                CHECKER.validate_calculus(value)

    def test_combined_coefficient_must_fit_rational_limit(self):
        maximum = (1 << 63) - 1
        for terms in [(self.term(maximum), self.term(1)),
                      (self.term(f"1/{maximum}"), self.term("1/2"))]:
            with self.subTest(terms=terms), self.assertRaisesRegex(ValueError, "combined"):
                CHECKER.validate_calculus(self.problem(*terms))

    def test_calculus_cli_fixtures_and_format_selection(self):
        for name, kind in (("x_exp_definite.json", "definite-integral"),
                           ("exp_sin_antiderivative.json", "antiderivative")):
            fixture = ROOT / "skills/algosynth/assets/calculus" / name
            original = fixture.read_bytes()
            for option in ([], ["--format", "calculus"]):
                result = subprocess.run([sys.executable, str(SCRIPT), str(fixture), *option],
                                        text=True, capture_output=True, check=True)
                self.assertEqual(json.loads(result.stdout),
                                 {"valid": True, "format": kind, "normalized_terms": 1})
            result = subprocess.run([sys.executable, str(SCRIPT), str(fixture), "--normalize"],
                                    text=True, capture_output=True, check=True)
            self.assertEqual(json.loads(result.stdout), CHECKER.load(fixture)[0])
            result = subprocess.run([sys.executable, str(SCRIPT), str(fixture), "--format", "loop"],
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(fixture.read_bytes(), original)

    def test_calculus_loader_rejects_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.json"
            path.write_text('{"kind":"antiderivative","integrand":[],"integrand":[]}',
                            encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate JSON"):
                CHECKER.load(path)


if __name__ == "__main__":
    unittest.main()
