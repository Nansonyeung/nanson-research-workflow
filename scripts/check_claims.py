"""Compare reported numbers to local CSV results. No network or writes."""
import argparse
import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path
import sys

FIELDS = ("location", "source", "key", "value", "column", "scale", "reported", "tolerance")


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        names = reader.fieldnames
        if not names or len(names) != len(set(names)) or "" in names:
            raise ValueError("missing or duplicate header")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError("inconsistent column count")
            yield row


def number(value):
    result = Decimal(value.strip())
    if not result.is_finite():
        raise ValueError("non-finite number")
    return result


def compare(root, item):
    if any(not item[k].strip() for k in FIELDS):
        raise ValueError("empty required field")
    path = (root / item["source"]).resolve()
    if not path.is_relative_to(root) or path.suffix.lower() != ".csv":
        raise ValueError("source must be a CSV within the results directory")
    if item["key"] == item["column"]:
        raise ValueError("key and measured column must differ")
    found = None
    for row in rows(path):
        if row[item["key"]] == item["value"]:
            if found is not None:
                raise ValueError("ambiguous result key")
            found = row[item["column"]]
    if found is None:
        raise ValueError("result key not found")
    scale, report, tolerance = (number(item[k]) for k in FIELDS[-3:])
    if tolerance < 0 or scale <= 0:
        raise ValueError("invalid tolerance or scale")
    actual = number(found) * scale
    return abs(actual - report) <= tolerance, actual, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--root", type=Path, help="results directory (default: ledger directory)")
    args = parser.parse_args()
    root = (args.root or args.ledger.parent).resolve()
    failed = False
    errors = (OSError, KeyError, ValueError, csv.Error, InvalidOperation, ArithmeticError)
    try:
        claims = list(rows(args.ledger))
        if not claims:
            raise ValueError("empty ledger")
    except errors as exc:
        print("ERROR", exc, file=sys.stderr)
        return 2
    for i, claim in enumerate(claims, 2):
        label = claim.get("location", "")
        try:
            ok, actual, report = compare(root, claim)
            print("PASS" if ok else "DIFF", i, label, "source", actual, "reported", report)
            failed |= not ok
        except errors as exc:
            print("ERROR", i, label, exc)
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
