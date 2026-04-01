import argparse
import csv
from decimal import Decimal
from pathlib import Path
from typing import List

from reconciliation_functions import ReconcileResult, reconcile_all_mismatches


REPORT_FIELDS = ["category", "transaction_id", "details"]


def load_rows(path: Path) -> List[dict]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def to_report_rows(result: ReconcileResult) -> List[dict]:
    report_rows: List[dict] = []
    report_rows.extend(
        {"category": "missing", "transaction_id": i.transaction_id, "details": i.details}
        for i in result.missing
    )
    report_rows.extend(
        {"category": "extra", "transaction_id": i.transaction_id, "details": i.details}
        for i in result.extra
    )
    report_rows.extend(
        {"category": "amount_mismatch", "transaction_id": i.transaction_id, "details": i.details}
        for i in result.amount_mismatch
    )
    report_rows.extend(
        {"category": "date_issues", "transaction_id": i.transaction_id, "details": i.details}
        for i in result.date_issues
    )
    report_rows.extend(
        {
            "category": "duplicates",
            "transaction_id": d.transaction_id,
            "details": f"dataset={d.dataset}, count={d.count}, duplicate_rows={d.duplicate_rows}",
        }
        for d in (result.duplicates_left + result.duplicates_right)
    )
    report_rows.extend(
        {"category": "unmatched_refunds", "transaction_id": i.transaction_id, "details": i.details}
        for i in result.unmatched_refunds
    )
    report_rows.extend(
        {"category": "rounding_issues", "transaction_id": i.transaction_id, "details": i.details}
        for i in result.rounding_issues
    )
    return report_rows


def write_report(result: ReconcileResult, output_path: Path) -> None:
    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=REPORT_FIELDS)
        writer.writeheader()
        writer.writerows(to_report_rows(result))


def print_summary(result: ReconcileResult) -> None:
    summary = result.summary()
    print("Reconciliation completed.")
    print(f"Missing:         {summary['missing']}")
    print(f"Extra:           {summary['extra']}")
    print(f"Amount mismatch: {summary['amount_mismatch']}")
    print(f"Date issues:     {summary['date_issues']}")
    print(f"Duplicates:      {summary['duplicates']}")
    print(f"Unmatched refund:{summary['unmatched_refunds']}")
    print(f"Rounding issues: {summary['rounding_issues']}")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Compare two transaction datasets and categorize mismatches."
    )
    parser.add_argument("left_dataset", help="Path to left/base CSV dataset")
    parser.add_argument("right_dataset", help="Path to right/target CSV dataset")
    parser.add_argument(
        "--amount-tolerance",
        default="0.00",
        help="Allowed absolute amount difference (Decimal), default: 0.00",
    )
    parser.add_argument(
        "--output",
        default="reconciliation_report.csv",
        help="Output CSV report path",
    )
    return parser.parse_args()


def validate_inputs(left_path: Path, right_path: Path) -> None:
    if not left_path.exists():
        raise FileNotFoundError(f"Left dataset not found: {left_path.resolve()}")
    if not right_path.exists():
        raise FileNotFoundError(f"Right dataset not found: {right_path.resolve()}")


def run_reconciliation(left_path: Path, right_path: Path, output_path: Path, tolerance: Decimal) -> ReconcileResult:
    left_rows = load_rows(left_path)
    right_rows = load_rows(right_path)
    result = reconcile_all_mismatches(left_rows, right_rows, amount_tolerance=tolerance)
    write_report(result, output_path)
    return result


def main():
    args = parse_args()
    left_path = Path(args.left_dataset)
    right_path = Path(args.right_dataset)
    output_path = Path(args.output)
    tolerance = Decimal(args.amount_tolerance)

    validate_inputs(left_path, right_path)
    result = run_reconciliation(left_path, right_path, output_path, tolerance)
    print_summary(result)
    print(f"Detailed report written to: {output_path.resolve()}")


if __name__ == "__main__":
    main()
