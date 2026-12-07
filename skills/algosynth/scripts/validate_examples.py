#!/usr/bin/env python3
"""Validate scalar, foreach-u64, or bounded calculus inputs without the engine."""

import argparse
from fractions import Fraction
import json
from pathlib import Path
import re
import sys


MAX_WORD = (1 << 64) - 1
FIELDS = frozenset(("x", "y", "out"))
MAX_EXAMPLES = 4096
MAX_SEARCH_WORDS = 4_000_000
MAX_RATIONAL_PART = (1 << 63) - 1
CALCULUS_KINDS = ("antiderivative", "definite-integral")
TRIG_ORDER = {"none": 0, "sin": 1, "cos": 2}
ARITY = {name: 1 if name in ("mov", "not", "neg") else
         3 if name == "select" else 2
         for name in ("mov", "not", "neg", "add", "sub", "mul", "xor", "and",
                      "or", "shl", "shr", "rol", "ror", "eq", "ult", "ule", "select")}


def uint64(value, context):
    if type(value) is int:
        number = value
    elif isinstance(value, str) and re.fullmatch(r"[0-9]+", value):
        number = int(value, 10)
    elif isinstance(value, str) and re.fullmatch(r"0[xX][0-9a-fA-F]+", value):
        number = int(value, 16)
    else:
        raise ValueError(f"{context}: expected an integer or unsigned integer string")
    if not 0 <= number <= MAX_WORD:
        raise ValueError(f"{context}: expected a value from 0 through {MAX_WORD}")
    return number


def object_without_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError(f"invalid JSON number: {value}")


def validate(data):
    if not isinstance(data, list) or not 1 <= len(data) <= MAX_EXAMPLES:
        raise ValueError(f"examples must contain 1..{MAX_EXAMPLES} rows")
    normalized = []
    observed = {}
    for index, row in enumerate(data, 1):
        if not isinstance(row, dict) or set(row) != FIELDS:
            raise ValueError(f"example {index}: expected exactly x, y, and out")
        values = {field: uint64(row[field], f"example {index}.{field}")
                  for field in ("x", "y", "out")}
        key = (values["x"], values["y"])
        if key in observed and observed[key][0] != values["out"]:
            previous = observed[key][1]
            raise ValueError(f"example {index} conflicts with example {previous} "
                             f"for x={key[0]}, y={key[1]}")
        if key not in observed:
            observed[key] = (values["out"], index)
        normalized.append({field: str(values[field]) for field in ("x", "y", "out")})
    return normalized, len(observed)


def bounded_index(value, upper, context):
    if type(value) is not int or not 0 <= value < upper:
        raise ValueError(f"{context}: expected a JSON integer in 0..{upper - 1}")
    return value


def operand(value, registers, parameters, context, initial=False):
    if not isinstance(value, dict) or len(value) != 1:
        raise ValueError(f"{context}: an operand needs exactly one field")
    kind, payload = next(iter(value.items()))
    if initial and kind not in ("const", "param", "length"):
        raise ValueError(f"{context}: initial state may read only const, param, or length")
    if kind in ("item", "index", "length"):
        if payload is not True:
            raise ValueError(f"{context}.{kind}: expected literal true")
        return {kind: True}
    if kind == "const":
        return {kind: str(uint64(payload, context + ".const"))}
    if kind in ("reg", "param"):
        count = registers if kind == "reg" else parameters
        return {kind: bounded_index(payload, count, context + "." + kind)}
    raise ValueError(f"{context}: unknown operand kind {kind!r}")


def instruction(value, registers, parameters, context):
    if not isinstance(value, dict) or set(value) != {"op", "dst", "args"}:
        raise ValueError(f"{context}: expected exactly op, dst, and args")
    op = value["op"]
    if not isinstance(op, str) or op not in ARITY:
        raise ValueError(f"{context}: unknown operation {op!r}")
    args = value["args"]
    if not isinstance(args, list) or len(args) != ARITY[op]:
        raise ValueError(f"{context}: {op} requires {ARITY[op]} operand(s)")
    return {"op": op,
            "dst": bounded_index(value["dst"], registers, context + ".dst"),
            "args": [operand(arg, registers, parameters, f"{context}.args[{index}]")
                     for index, arg in enumerate(args)]}


def validate_loop(data):
    """Check schema and consistent examples; do not claim semantic equivalence."""
    if not isinstance(data, dict) or set(data) != {"machine", "grammar", "examples"}:
        raise ValueError("loop problem needs exactly machine, grammar, and examples")
    machine = data["machine"]
    if not isinstance(machine, dict) or set(machine) != {
            "kind", "parameters", "initial", "body", "result"}:
        raise ValueError("machine needs exactly kind, parameters, initial, body, and result")
    if machine["kind"] != "foreach-u64":
        raise ValueError("machine.kind must be foreach-u64")
    parameters = bounded_index(machine["parameters"], 33, "machine.parameters")
    initial = machine["initial"]
    if not isinstance(initial, list) or not 1 <= len(initial) <= 32:
        raise ValueError("machine.initial must contain 1..32 word registers")
    registers = len(initial)
    body = machine["body"]
    if not isinstance(body, list) or len(body) > 4096:
        raise ValueError("machine.body must be an array of at most 4096 instructions")
    normalized_machine = {
        "kind": "foreach-u64", "parameters": parameters,
        "initial": [operand(arg, registers, parameters, f"machine.initial[{index}]", True)
                    for index, arg in enumerate(initial)],
        "body": [instruction(item, registers, parameters, f"machine.body[{index}]")
                 for index, item in enumerate(body)],
        "result": bounded_index(machine["result"], registers, "machine.result")}
    grammar = data["grammar"]
    if not isinstance(grammar, list) or not 1 <= len(grammar) <= 65536:
        raise ValueError("grammar must contain 1..65536 explicit instructions")
    normalized_grammar = [instruction(item, registers, parameters, f"grammar[{index}]")
                          for index, item in enumerate(grammar)]
    examples = data["examples"]
    if not isinstance(examples, list) or not 1 <= len(examples) <= MAX_EXAMPLES:
        raise ValueError(f"examples must contain 1..{MAX_EXAMPLES} rows")
    observed, normalized, words = {}, [], 0
    for index, row in enumerate(examples, 1):
        context = f"example {index}"
        if not isinstance(row, dict) or set(row) != {"values", "parameters", "output"}:
            raise ValueError(f"{context}: expected exactly values, parameters, and output")
        if not isinstance(row["values"], list) or not isinstance(row["parameters"], list):
            raise ValueError(f"{context}: values and parameters must be arrays")
        if len(row["parameters"]) != parameters:
            raise ValueError(f"{context}: expected {parameters} scalar parameters")
        values = tuple(uint64(value, f"{context}.values[{position}]")
                       for position, value in enumerate(row["values"]))
        params = tuple(uint64(value, f"{context}.parameters[{position}]")
                       for position, value in enumerate(row["parameters"]))
        output = uint64(row["output"], context + ".output")
        key = values, params
        if key in observed and observed[key][0] != output:
            raise ValueError(f"{context} conflicts with example {observed[key][1]} "
                             "for the same array and parameters")
        if key not in observed:
            observed[key] = output, index
            words += len(values)
        normalized.append({"values": list(map(str, values)),
                           "parameters": list(map(str, params)), "output": str(output)})
    if words > MAX_SEARCH_WORDS:
        raise ValueError(f"search examples exceed {MAX_SEARCH_WORDS} unique array words")
    return {"machine": normalized_machine, "grammar": normalized_grammar,
            "examples": normalized}, len(observed)


def rational(value, context):
    if type(value) is int:
        result = Fraction(value)
    elif (isinstance(value, str) and len(value) <= 128
          and re.fullmatch(r"[+-]?\d+(?:/[1-9]\d*)?", value)):
        result = Fraction(value)
    else:
        raise ValueError(f"{context}: expected an integer or exact rational string")
    if abs(result.numerator) > MAX_RATIONAL_PART or result.denominator > MAX_RATIONAL_PART:
        raise ValueError(f"{context}: exceeds the signed 64-bit rational input limit")
    return result


def rational_text(value):
    return (str(value.numerator) if value.denominator == 1
            else f"{value.numerator}/{value.denominator}")


def bounded_integer(value, low, high, context):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{context}: expected a JSON integer in {low}..{high}")
    return value


def validate_calculus(data):
    """Validate and normalize the input family; do not search or prove a solution."""
    if not isinstance(data, dict) or data.get("kind") not in CALCULUS_KINDS:
        raise ValueError("calculus kind must be antiderivative or definite-integral")
    expected = {"kind", "integrand"}
    if data["kind"] == "definite-integral":
        expected |= {"lower", "upper"}
    if set(data) != expected:
        raise ValueError("calculus problem has missing or unexpected fields")
    terms = data["integrand"]
    if not isinstance(terms, list) or len(terms) > 64:
        raise ValueError("integrand must be an array of at most 64 terms")
    collected = {}
    for index, term in enumerate(terms):
        context = f"integrand[{index}]"
        if not isinstance(term, dict) or set(term) != {
                "coefficient", "power", "exp", "trig", "frequency"}:
            raise ValueError(f"{context}: missing or unexpected fields")
        power = bounded_integer(term["power"], 0, 8, context + ".power")
        exponential = bounded_integer(term["exp"], -16, 16, context + ".exp")
        trig = term["trig"]
        if not isinstance(trig, str) or trig not in TRIG_ORDER:
            raise ValueError(f"{context}.trig: expected none, sin, or cos")
        frequency = bounded_integer(term["frequency"], 0 if trig == "none" else 1,
                                    0 if trig == "none" else 16, context + ".frequency")
        key = power, exponential, trig, frequency
        collected[key] = collected.get(key, Fraction(0)) + rational(
            term["coefficient"], context + ".coefficient")
    normalized = []
    for (power, exponential, trig, frequency), coefficient in sorted(
            collected.items(), key=lambda item: (
                item[0][0], item[0][1], TRIG_ORDER[item[0][2]], item[0][3])):
        if not coefficient:
            continue
        if (abs(coefficient.numerator) > MAX_RATIONAL_PART
                or coefficient.denominator > MAX_RATIONAL_PART):
            raise ValueError("combined integrand coefficient exceeds the signed 64-bit rational input limit")
        normalized.append({"coefficient": rational_text(coefficient), "power": power,
                           "exp": exponential, "trig": trig, "frequency": frequency})
    result = {"kind": data["kind"], "integrand": normalized}
    if data["kind"] == "definite-integral":
        result.update(lower=rational_text(rational(data["lower"], "lower")),
                      upper=rational_text(rational(data["upper"], "upper")))
    return result, len(normalized)


def load(path, input_format="auto"):
    with Path(path).open(encoding="utf-8") as source:
        data = json.load(source, object_pairs_hook=object_without_duplicate_keys,
                         parse_constant=reject_constant)
    if input_format == "calculus" or (input_format == "auto" and isinstance(data, dict)
                                       and data.get("kind") in CALCULUS_KINDS):
        return validate_calculus(data)
    if input_format == "loop" or (input_format == "auto" and isinstance(data, dict)):
        return validate_loop(data)
    if input_format not in ("auto", "scalar"):
        raise ValueError("format must be auto, scalar, loop, or calculus")
    return validate(data)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("examples", help="scalar examples, foreach-u64 problem, or bounded calculus problem")
    parser.add_argument("--format", choices=("auto", "scalar", "loop", "calculus"), default="auto",
                        help="auto detects scalar, foreach-u64, or calculus input")
    parser.add_argument("--normalize", action="store_true",
                        help="write normalized JSON to stdout; use exact number strings and retain integer indices")
    arguments = parser.parse_args(argv)
    try:
        normalized, unique = load(arguments.examples, arguments.format)
    except (OSError, UnicodeError, ValueError) as error:
        print(f"invalid examples: {error}", file=sys.stderr)
        return 2
    if arguments.normalize:
        print(json.dumps(normalized, indent=2))
    elif isinstance(normalized, dict) and normalized.get("kind") in CALCULUS_KINDS:
        print(json.dumps({"valid": True, "format": normalized["kind"],
                          "normalized_terms": unique}))
    else:
        loop = isinstance(normalized, dict)
        rows = normalized["examples"] if loop else normalized
        result = {"valid": True, "rows": len(rows), "unique_inputs": unique,
                  "duplicate_rows": len(rows) - unique}
        if loop:
            result.update(format="foreach-u64", registers=len(normalized["machine"]["initial"]),
                          parameters=normalized["machine"]["parameters"],
                          grammar_entries=len(normalized["grammar"]))
        print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
