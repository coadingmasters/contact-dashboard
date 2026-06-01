#!/usr/bin/env python
"""Remove rows from CSV files when their email appears in an exclusion file."""

from __future__ import annotations

import argparse
import csv
import random
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree


ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")
XLSX_NS = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Filter one or more CSV files by removing rows whose email exists in a "
            "CSV/CSV.xls/XLSX exclusion file."
        )
    )
    parser.add_argument(
        "--exclude-file",
        required=True,
        help="CSV, CSV.xls, or XLSX file containing records to remove.",
    )
    parser.add_argument(
        "--input-csv",
        nargs="+",
        required=True,
        help="One or more CSV files to filter.",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        default="outputs/filtered_by_email",
        help="Directory for filtered CSV files. Default: %(default)s",
    )
    parser.add_argument(
        "--email-column",
        default="email",
        help="Email column name to match in all files. Default: %(default)s",
    )
    parser.add_argument(
        "--suffix",
        default="_filtered",
        help="Suffix added before each output file extension. Default: %(default)s",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Optional random seed for repeatable output shuffling.",
    )
    parser.add_argument(
        "--no-shuffle",
        action="store_true",
        help="Keep each filtered file in its current row order.",
    )
    parser.add_argument(
        "--rebalance-equal",
        action="store_true",
        help=(
            "Pool all kept rows, shuffle them, and split them evenly back across the "
            "same number of output files."
        ),
    )
    return parser.parse_args()


def read_text(path: Path) -> str:
    for encoding in ENCODINGS:
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError(
        "unknown",
        b"",
        0,
        1,
        f"Could not decode {path} with: {', '.join(ENCODINGS)}",
    )


def normalize_email(value: str | None) -> str:
    return (value or "").strip().lower()


def find_column(fieldnames: list[str], requested_name: str) -> str:
    requested = requested_name.strip().lower()
    matches = [name for name in fieldnames if name.strip().lower() == requested]
    if matches:
        return matches[0]

    available = ", ".join(fieldnames)
    raise ValueError(
        f"Could not find email column {requested_name!r}. Available columns: {available}"
    )


def read_csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    text = read_text(path)
    sample = text[:8192]
    dialect = csv.Sniffer().sniff(sample) if sample.strip() else csv.excel
    reader = csv.DictReader(text.splitlines(), dialect=dialect)
    if not reader.fieldnames:
        raise ValueError(f"{path} does not have a header row.")
    return list(reader.fieldnames), list(reader)


def cell_column(cell_ref: str) -> str:
    match = re.match(r"([A-Z]+)", cell_ref or "")
    return match.group(1) if match else ""


def read_shared_strings(workbook: zipfile.ZipFile) -> list[str]:
    try:
        shared_xml = workbook.read("xl/sharedStrings.xml")
    except KeyError:
        return []

    root = ElementTree.fromstring(shared_xml)
    strings: list[str] = []
    for item in root.findall("main:si", XLSX_NS):
        text_parts = [node.text or "" for node in item.findall(".//main:t", XLSX_NS)]
        strings.append("".join(text_parts))
    return strings


def read_xlsx_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with zipfile.ZipFile(path) as workbook:
        shared_strings = read_shared_strings(workbook)
        sheet_xml = workbook.read("xl/worksheets/sheet1.xml")

    root = ElementTree.fromstring(sheet_xml)
    matrix: list[list[str]] = []

    for row in root.findall(".//main:sheetData/main:row", XLSX_NS):
        values_by_column: dict[str, str] = {}
        for cell in row.findall("main:c", XLSX_NS):
            column = cell_column(cell.attrib.get("r", ""))
            cell_type = cell.attrib.get("t")
            value_node = cell.find("main:v", XLSX_NS)
            inline_node = cell.find("main:is", XLSX_NS)

            value = ""
            if cell_type == "s" and value_node is not None:
                value = shared_strings[int(value_node.text or "0")]
            elif cell_type == "inlineStr" and inline_node is not None:
                value = "".join(
                    node.text or "" for node in inline_node.findall(".//main:t", XLSX_NS)
                )
            elif value_node is not None:
                value = value_node.text or ""

            values_by_column[column] = value

        ordered_columns = sorted(
            values_by_column,
            key=lambda col: sum((ord(char) - 64) * (26**idx) for idx, char in enumerate(reversed(col))),
        )
        matrix.append([values_by_column.get(column, "") for column in ordered_columns])

    if not matrix:
        raise ValueError(f"{path} does not contain any rows.")

    fieldnames = [value.strip() for value in matrix[0]]
    rows = [
        {
            fieldnames[index]: row[index] if index < len(row) else ""
            for index in range(len(fieldnames))
        }
        for row in matrix[1:]
    ]
    return fieldnames, rows


def read_tabular_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        return read_xlsx_rows(path)
    return read_csv_rows(path)


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def output_path_for(input_path: Path, output_dir: Path, suffix: str) -> Path:
    return output_dir / f"{input_path.stem}{suffix}{input_path.suffix}"


def main() -> int:
    args = parse_args()
    exclude_path = Path(args.exclude_file).expanduser().resolve()
    input_paths = [Path(path).expanduser().resolve() for path in args.input_csv]
    output_dir = Path(args.output_dir).expanduser().resolve()

    if not exclude_path.exists():
        print(f"Exclude file does not exist: {exclude_path}", file=sys.stderr)
        return 1
    missing_inputs = [path for path in input_paths if not path.exists()]
    if missing_inputs:
        for path in missing_inputs:
            print(f"Input CSV does not exist: {path}", file=sys.stderr)
        return 1

    exclude_fields, exclude_rows = read_tabular_rows(exclude_path)
    exclude_email_column = find_column(exclude_fields, args.email_column)
    excluded_emails = {
        email
        for email in (normalize_email(row.get(exclude_email_column)) for row in exclude_rows)
        if email
    }

    print(f"Exclude file: {exclude_path}")
    print(f"Exclude records: {len(exclude_rows)}")
    print(f"Unique nonblank exclude emails: {len(excluded_emails)}")

    randomizer = random.Random(args.seed)
    total_removed = 0
    filtered_results: list[tuple[Path, list[str], list[dict[str, str]], int, int]] = []
    expected_fieldnames: list[str] | None = None

    for input_path in input_paths:
        fieldnames, rows = read_csv_rows(input_path)
        email_column = find_column(fieldnames, args.email_column)
        if args.rebalance_equal:
            if expected_fieldnames is None:
                expected_fieldnames = fieldnames
            elif fieldnames != expected_fieldnames:
                raise ValueError(
                    "Cannot rebalance files with different headers. "
                    f"{input_path} does not match the first input file."
                )

        kept_rows: list[dict[str, str]] = []
        removed = 0

        for row in rows:
            email = normalize_email(row.get(email_column))
            if email and email in excluded_emails:
                removed += 1
                continue
            kept_rows.append(row)

        if not args.no_shuffle and not args.rebalance_equal:
            randomizer.shuffle(kept_rows)

        filtered_results.append((input_path, fieldnames, kept_rows, len(rows), removed))
        total_removed += removed

    if args.rebalance_equal:
        all_kept_rows = [
            row
            for _input_path, _fieldnames, kept_rows, _original_count, _removed in filtered_results
            for row in kept_rows
        ]
        if not args.no_shuffle:
            randomizer.shuffle(all_kept_rows)

        file_count = len(filtered_results)
        rows_per_file = len(all_kept_rows) // file_count
        leftover = len(all_kept_rows) % file_count
        if leftover:
            all_kept_rows = all_kept_rows[:-leftover]

        start = 0
        rebalanced_results: list[tuple[Path, list[str], list[dict[str, str]], int, int]] = []
        for input_path, fieldnames, _kept_rows, original_count, removed in filtered_results:
            end = start + rows_per_file
            rebalanced_results.append(
                (input_path, fieldnames, all_kept_rows[start:end], original_count, removed)
            )
            start = end

        filtered_results = rebalanced_results
        print(f"Rebalanced output records per file: {rows_per_file}")
        print(f"Dropped leftover records to rebalance evenly: {leftover}")

    for input_path, fieldnames, kept_rows, original_count, removed in filtered_results:
        output_path = output_path_for(input_path, output_dir, args.suffix)
        write_csv(output_path, fieldnames, kept_rows)

        print(f"Input: {input_path}")
        print(f"  Original records: {original_count}")
        print(f"  Removed records: {removed}")
        print(f"  Output records: {len(kept_rows)}")
        print(f"  Output: {output_path}")

    print(f"Total removed records: {total_removed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
