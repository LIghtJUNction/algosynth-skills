#!/usr/bin/env python3
"""Validate an AlgoSynth CUDA search plan without running or installing the engine."""

import argparse
import json
from pathlib import Path
import sys


FIELDS = ("version", "batch_size", "threads", "check_mode", "sample_order")


def validate(value):
    if not isinstance(value, dict) or set(value) != set(FIELDS):
        raise ValueError("plan needs exactly version, batch_size, threads, check_mode, sample_order")
    if type(value["version"]) is not int or value["version"] != 1:
        raise ValueError("version must be the JSON integer 1")
    batch = value["batch_size"]
    if type(batch) is not int or not 1 <= batch <= 1 << 22 or batch & (batch - 1):
        raise ValueError("batch_size must be a JSON integer power of two in 1..2^22")
    if type(value["threads"]) is not int or value["threads"] not in (64, 128, 256, 512):
        raise ValueError("threads must be the JSON integer 64, 128, 256, or 512")
    if type(value["check_mode"]) is not str or value["check_mode"] not in ("early_exit", "full_samples"):
        raise ValueError("check_mode must be early_exit or full_samples")
    if type(value["sample_order"]) is not str or value["sample_order"] not in ("original", "reverse"):
        raise ValueError("sample_order must be original or reverse")
    return {field: value[field] for field in FIELDS}


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def invalid_constant(value):
    raise ValueError(f"invalid JSON number: {value}")


def load(path):
    with Path(path).open(encoding="utf-8") as stream:
        return validate(json.load(stream, object_pairs_hook=unique_object,
                                  parse_constant=invalid_constant))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", help="best-plan.json from self-search or a version-1 plan")
    parser.add_argument("--normalize", action="store_true", help="print only the canonical plan to stdout")
    args = parser.parse_args(argv)
    try:
        plan = load(args.plan)
    except (OSError, UnicodeError, ValueError) as error:
        print(f"invalid search plan: {error}", file=sys.stderr)
        return 2
    print(json.dumps(plan if args.normalize else {"valid": True, "cuda_required": True, "plan": plan},
                     indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
