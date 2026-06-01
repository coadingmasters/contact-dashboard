#!/usr/bin/env python
"""Split a CSV-like export into two equal, shuffled files with email/domain limits."""

from __future__ import annotations

import argparse
import csv
import random
import sys
from collections import Counter
from pathlib import Path


ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Read a CSV/CSV.xls export, remove overlapping rows by email, limit records "
            "per email domain, shuffle the remaining records, and write two equal-size "
            "CSV files."
        )
    )
    parser.add_argument("input_file", help="Path to the source CSV or CSV.xls file.")
    parser.add_argument(
        "-o",
        "--output-dir",
        default="outputs/split_unique_email_records",
        help="Directory for the two output files. Default: %(default)s",
    )
    parser.add_argument(
        "--email-column",
        default="email",
        help="Email column name to use for overlap checks. Default: %(default)s",
    )
    parser.add_argument(
        "--prefix",
        default=None,
        help="Output filename prefix. Default: source filename stem.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Optional random seed for repeatable shuffling.",
    )
    parser.add_argument(
        "--keep-blank-emails",
        action="store_true",
        help=(
            "Keep rows where the email field is blank. By default these are dropped "
            "because email overlap cannot be checked for them."
        ),
    )
    parser.add_argument(
        "--max-domain-emails",
        type=int,
        default=3,
        help=(
            "Maximum records to keep for the same email domain across both output files. "
            "Use 0 to disable this cap. Default: %(default)s"
        ),
    )
    return parser.parse_args()


def read_text(path: Path) -> tuple[str, str]:
    for encoding in ENCODINGS:
        try:
            return path.read_text(encoding=encoding), encoding
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError(
        "unknown",
        b"",
        0,
        1,
        f"Could not decode {path} with: {', '.join(ENCODINGS)}",
    )


def find_column(fieldnames: list[str], requested_name: str) -> str:
    requested = requested_name.strip().lower()
    matches = [name for name in fieldnames if name.strip().lower() == requested]
    if matches:
        return matches[0]

    available = ", ".join(fieldnames)
    raise ValueError(
        f"Could not find email column {requested_name!r}. Available columns: {available}"
    )


def normalize_email(value: str | None) -> str:
    return (value or "").strip().lower()


def email_domain(email: str) -> str:
    if "@" not in email:
        return ""
    return email.rsplit("@", 1)[1].strip().lower()


def dedupe_by_email(
    rows: list[dict[str, str]],
    email_column: str,
    keep_blank_emails: bool,
) -> tuple[list[dict[str, str]], Counter[str]]:
    seen: set[str] = set()
    unique_rows: list[dict[str, str]] = []
    removed = Counter()

    for row in rows:
        email = normalize_email(row.get(email_column))

        if not email:
            if keep_blank_emails:
                unique_rows.append(row)
                continue
            removed["blank_email"] += 1
            continue

        if email in seen:
            removed["duplicate_email"] += 1
            continue

        seen.add(email)
        unique_rows.append(row)

    return unique_rows, removed


def apply_domain_cap(
    rows: list[dict[str, str]],
    email_column: str,
    max_domain_emails: int,
    removed: Counter[str],
) -> list[dict[str, str]]:
    if max_domain_emails == 0:
        return rows
    if max_domain_emails < 0:
        raise ValueError("--max-domain-emails must be 0 or greater.")

    domain_counts: Counter[str] = Counter()
    capped_rows: list[dict[str, str]] = []

    for row in rows:
        domain = email_domain(normalize_email(row.get(email_column)))
        if domain_counts[domain] >= max_domain_emails:
            removed["over_domain_cap"] += 1
            continue

        domain_counts[domain] += 1
        capped_rows.append(row)

    return capped_rows


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    args = parse_args()
    input_path = Path(args.input_file).expanduser().resolve()
    output_dir = Path(args.output_dir).expanduser().resolve()

    if not input_path.exists():
        print(f"Input file does not exist: {input_path}", file=sys.stderr)
        return 1

    text, encoding = read_text(input_path)
    sample = text[:8192]
    dialect = csv.Sniffer().sniff(sample) if sample.strip() else csv.excel
    reader = csv.DictReader(text.splitlines(), dialect=dialect)

    if not reader.fieldnames:
        print("Input file does not have a header row.", file=sys.stderr)
        return 1

    fieldnames = list(reader.fieldnames)
    email_column = find_column(fieldnames, args.email_column)
    source_rows = list(reader)
    unique_rows, removed = dedupe_by_email(
        source_rows,
        email_column=email_column,
        keep_blank_emails=args.keep_blank_emails,
    )

    randomizer = random.Random(args.seed)
    randomizer.shuffle(unique_rows)
    unique_rows = apply_domain_cap(
        unique_rows,
        email_column=email_column,
        max_domain_emails=args.max_domain_emails,
        removed=removed,
    )

    leftover_count = len(unique_rows) % 2
    if leftover_count:
        removed["leftover_to_keep_outputs_equal"] += leftover_count
        unique_rows = unique_rows[:-leftover_count]

    half = len(unique_rows) // 2
    first_rows = unique_rows[:half]
    second_rows = unique_rows[half:]

    prefix = args.prefix or input_path.stem
    first_output = output_dir / f"{prefix}_part_1.csv"
    second_output = output_dir / f"{prefix}_part_2.csv"

    write_csv(first_output, fieldnames, first_rows)
    write_csv(second_output, fieldnames, second_rows)

    print(f"Read file: {input_path}")
    print(f"Detected encoding: {encoding}")
    print(f"Email column: {email_column}")
    print(f"Input records: {len(source_rows)}")
    print(f"Removed duplicate-email records: {removed['duplicate_email']}")
    print(f"Removed blank-email records: {removed['blank_email']}")
    print(f"Max records per email domain: {args.max_domain_emails or 'no cap'}")
    print(f"Removed records over domain cap: {removed['over_domain_cap']}")
    print(
        "Removed leftover records to keep outputs equal: "
        f"{removed['leftover_to_keep_outputs_equal']}"
    )
    print(f"Output records per file: {half}")
    print(f"Part 1: {first_output}")
    print(f"Part 2: {second_output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
