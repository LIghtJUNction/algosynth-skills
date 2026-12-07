#!/usr/bin/env python3
"""Validate AlgoSynth uint64 examples without changing the source file."""

import argparse
import json
from pathlib import Path
import re
import sys


MAX_WORD = (1 << 64) - 1
FIELDS = frozenset(("x", "y", "out"))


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
    if not isinstance(data, list) or not data:
        raise ValueError("examples must be a non-empty JSON array")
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


def load(path):
    with Path(path).open(encoding="utf-8") as source:
        data = json.load(source, object_pairs_hook=object_without_duplicate_keys,
                         parse_constant=reject_constant)
    return validate(data)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("examples", help="JSON array with x, y, and out fields")
    parser.add_argument("--normalize", action="store_true",
                        help="write all values as decimal strings to stdout")
    arguments = parser.parse_args(argv)
    try:
        normalized, unique = load(arguments.examples)
    except (OSError, UnicodeError, ValueError) as error:
        print(f"invalid examples: {error}", file=sys.stderr)
        return 2
    if arguments.normalize:
        print(json.dumps(normalized, indent=2))
    else:
        print(json.dumps({"valid": True, "rows": len(normalized),
                          "unique_inputs": unique,
                          "duplicate_rows": len(normalized) - unique}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
