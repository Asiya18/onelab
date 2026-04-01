import csv
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path


DATASET_PATH = Path("transaction_dataset.csv")


def parse_dt(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")


def load_rows(path: Path):
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def detect_next_month_settlements(rows):
    months = [parse_dt(r["transaction_date"]).strftime("%Y-%m") for r in rows]
    month_counts = defaultdict(int)
    for m in months:
        month_counts[m] += 1

    dominant_month = max(month_counts.items(), key=lambda x: x[1])[0]
    next_month_rows = []
    for r in rows:
        month = parse_dt(r["transaction_date"]).strftime("%Y-%m")
        if month != dominant_month:
            next_month_rows.append(r)
    return dominant_month, next_month_rows


def detect_rounding_diff(rows):
    # Compare Decimal sum vs float sum to surface precision issues.
    decimal_sum = sum(Decimal(r["amount"]) for r in rows)
    float_sum = sum(float(r["amount"]) for r in rows)
    diff = abs(decimal_sum - Decimal(str(float_sum)))
    micro_rows = [r for r in rows if r["merchant_category"] == "MicroPayment"]
    micro_decimal = sum(Decimal(r["amount"]) for r in micro_rows) if micro_rows else Decimal("0")
    micro_float = sum(float(r["amount"]) for r in micro_rows) if micro_rows else 0.0
    return decimal_sum, float_sum, diff, micro_decimal, micro_float


def detect_duplicate_entries(rows):
    # Duplicate = full duplicate row payload.
    seen = {}
    duplicates = []
    for r in rows:
        key = tuple(r.items())
        if key in seen:
            duplicates.append(r)
        else:
            seen[key] = True
    return duplicates


def detect_unmatched_refunds(rows):
    tx_by_id = defaultdict(list)
    for r in rows:
        tx_by_id[r["transaction_id"]].append(r)

    unmatched = []
    for r in rows:
        if r["status"].strip().lower() == "refunded":
            # Mark as unmatched if no same-ID non-refund original exists.
            candidates = tx_by_id[r["transaction_id"]]
            has_original = any(
                c["status"].strip().lower() != "refunded" for c in candidates
            )
            if not has_original:
                unmatched.append(r)
    return unmatched


def main():
    if not DATASET_PATH.exists():
        raise FileNotFoundError(f"Dataset not found: {DATASET_PATH.resolve()}")

    rows = load_rows(DATASET_PATH)
    print(f"Loaded {len(rows)} rows from {DATASET_PATH}")
    print("-" * 60)

    dominant_month, next_month_rows = detect_next_month_settlements(rows)
    print(f"Dominant month: {dominant_month}")
    print(f"Rows outside dominant month: {len(next_month_rows)}")
    for r in next_month_rows:
        print(
            f"  - {r['transaction_id']} | {r['transaction_date']} | amount={r['amount']} | status={r['status']}"
        )
    print("-" * 60)

    decimal_sum, float_sum, diff, micro_decimal, micro_float = detect_rounding_diff(rows)
    print(f"Decimal sum(amount): {decimal_sum}")
    print(f"Float sum(amount):   {float_sum}")
    print(f"Precision difference: {diff}")
    print(
        f"MicroPayment check (Decimal vs float): {micro_decimal} vs {micro_float!r}"
    )
    print("-" * 60)

    duplicates = detect_duplicate_entries(rows)
    print(f"Duplicate row count: {len(duplicates)}")
    for r in duplicates:
        print(
            f"  - Duplicate: {r['transaction_id']} | {r['transaction_date']} | amount={r['amount']} | user={r['user_id']}"
        )
    print("-" * 60)

    unmatched_refunds = detect_unmatched_refunds(rows)
    print(f"Refunds with no matching original: {len(unmatched_refunds)}")
    for r in unmatched_refunds:
        print(
            f"  - Unmatched refund: {r['transaction_id']} | {r['transaction_date']} | amount={r['amount']} | user={r['user_id']}"
        )


if __name__ == "__main__":
    main()
