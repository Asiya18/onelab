import csv
import random
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Tuple


DATE_FMT = "%Y-%m-%d %H:%M:%S"


def _random_timestamp(base_date: datetime, day_span: int = 27) -> datetime:
    day_offset = random.randint(0, day_span)
    second_offset = random.randint(0, 24 * 60 * 60 - 1)
    return base_date + timedelta(days=day_offset, seconds=second_offset)


def _to_row(
    txn_id: str,
    user_id: str,
    dt: datetime,
    amount: Decimal,
    currency: str,
    payment_method: str,
    category: str,
    country: str,
    status: str,
    is_fraud: int = 0,
) -> Dict[str, str]:
    return {
        "transaction_id": txn_id,
        "user_id": user_id,
        "transaction_date": dt.strftime(DATE_FMT),
        "amount": f"{amount:.2f}",
        "currency": currency,
        "payment_method": payment_method,
        "merchant_category": category,
        "country": country,
        "status": status,
        "is_fraud": str(is_fraud),
    }


def generate_synthetic_transactions_and_settlements(
    num_transactions: int = 100,
    seed: int = 42,
    include_edge_cases: bool = True,
) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
    """
    Generate synthetic transaction and settlement datasets.

    Returns:
        (transactions, settlements): two lists of row dictionaries.

    Edge cases injected when include_edge_cases=True:
    - missing in settlements
    - extra in settlements
    - amount mismatch
    - duplicate in settlements
    - settlement date shifted to following month
    - rounding-sensitive micropayments
    - refund with no matching original
    """
    random.seed(seed)
    base_date = datetime(2026, 1, 1, 9, 0, 0)

    currencies = ["USD", "EUR", "GBP", "INR"]
    methods = ["Card", "UPI", "Wallet", "BankTransfer", "Cash"]
    categories = [
        "Groceries",
        "Electronics",
        "Restaurant",
        "Travel",
        "Streaming",
        "Utilities",
        "MicroPayment",
    ]
    countries = ["US", "IN", "GB", "DE", "FR", "NL"]

    transactions: List[Dict[str, str]] = []
    settlements: List[Dict[str, str]] = []

    for i in range(1, num_transactions + 1):
        txn_id = f"TXN{i:06d}"
        user_id = f"U{1000 + random.randint(1, 999)}"
        dt = _random_timestamp(base_date)
        amount = Decimal(str(round(random.uniform(2, 1500), 2)))
        currency = random.choice(currencies)
        method = random.choice(methods)
        category = random.choice(categories)
        country = random.choice(countries)
        status = "Completed"

        txn = _to_row(
            txn_id, user_id, dt, amount, currency, method, category, country, status
        )
        transactions.append(txn)

        # Base settlement mirrors transaction by default.
        settlements.append(dict(txn))

    if include_edge_cases and num_transactions >= 10:
        # 1) Missing: remove one settlement row that exists in transactions.
        missing_idx = 1
        settlements.pop(missing_idx)

        # 2) Extra: settlement row not present in transactions.
        extra_id = f"TXN{num_transactions + 1000:06d}"
        extra_row = _to_row(
            extra_id,
            "U1999",
            base_date + timedelta(days=5, hours=2),
            Decimal("77.77"),
            "USD",
            "Card",
            "Utilities",
            "US",
            "Completed",
        )
        settlements.append(extra_row)

        # 3) Amount mismatch on an existing settlement.
        mismatch_idx = 2
        mismatch_txn_id = transactions[mismatch_idx]["transaction_id"]
        for row in settlements:
            if row["transaction_id"] == mismatch_txn_id:
                row["amount"] = "99.91"
                break

        # 4) Duplicate settlement entry.
        duplicate_source = settlements[3]
        settlements.append(dict(duplicate_source))

        # 5) Date issue: settlement moved to following month.
        date_issue_txn_id = transactions[4]["transaction_id"]
        for row in settlements:
            if row["transaction_id"] == date_issue_txn_id:
                dt = datetime.strptime(row["transaction_date"], DATE_FMT)
                shifted = dt + timedelta(days=35)
                row["transaction_date"] = shifted.strftime(DATE_FMT)
                break

        # 6) Rounding-sensitive micropayment records.
        tx_a = _to_row(
            f"TXN{num_transactions + 1:06d}",
            "U1888",
            base_date + timedelta(days=7, minutes=10),
            Decimal("0.10"),
            "USD",
            "Card",
            "MicroPayment",
            "US",
            "Completed",
        )
        tx_b = _to_row(
            f"TXN{num_transactions + 2:06d}",
            "U1888",
            base_date + timedelta(days=7, minutes=11),
            Decimal("0.20"),
            "USD",
            "Card",
            "MicroPayment",
            "US",
            "Completed",
        )
        transactions.extend([tx_a, tx_b])
        settlements.extend([dict(tx_a), dict(tx_b)])

        # 7) Refund with no original transaction in transactions dataset.
        orphan_refund = _to_row(
            f"TXN{num_transactions + 3:06d}",
            "U1777",
            base_date + timedelta(days=9, hours=4),
            Decimal("49.99"),
            "USD",
            "Card",
            "Electronics",
            "US",
            "Refunded",
        )
        settlements.append(orphan_refund)

    return transactions, settlements


def write_csv(rows: List[Dict[str, str]], path: Path) -> None:
    if not rows:
        return
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    txns, sets = generate_synthetic_transactions_and_settlements(
        num_transactions=50,
        seed=42,
        include_edge_cases=True,
    )
    write_csv(txns, Path("transactions_generated.csv"))
    write_csv(sets, Path("settlements_generated.csv"))
    print(
        f"Generated {len(txns)} transactions and {len(sets)} settlements "
        f"with edge cases into CSV files."
    )
