from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Dict, Iterable, List, Optional


DATE_FMT = "%Y-%m-%d %H:%M:%S"


@dataclass(frozen=True)
class DuplicateIssue:
    dataset: str
    transaction_id: str
    count: int

    @property
    def duplicate_rows(self) -> int:
        # For count=2 there is 1 duplicate row, for count=3 there are 2, etc.
        return max(self.count - 1, 0)


@dataclass(frozen=True)
class ReconcileIssue:
    transaction_id: str
    details: str


@dataclass
class ReconcileResult:
    missing: List[ReconcileIssue] = field(default_factory=list)
    extra: List[ReconcileIssue] = field(default_factory=list)
    amount_mismatch: List[ReconcileIssue] = field(default_factory=list)
    date_issues: List[ReconcileIssue] = field(default_factory=list)
    duplicates_left: List[DuplicateIssue] = field(default_factory=list)
    duplicates_right: List[DuplicateIssue] = field(default_factory=list)
    unmatched_refunds: List[ReconcileIssue] = field(default_factory=list)
    rounding_issues: List[ReconcileIssue] = field(default_factory=list)

    def summary(self) -> Dict[str, int]:
        duplicate_rows = sum(d.duplicate_rows for d in self.duplicates_left) + sum(
            d.duplicate_rows for d in self.duplicates_right
        )
        return {
            "missing": len(self.missing),
            "extra": len(self.extra),
            "amount_mismatch": len(self.amount_mismatch),
            "date_issues": len(self.date_issues),
            "duplicates": duplicate_rows,
            "unmatched_refunds": len(self.unmatched_refunds),
            "rounding_issues": len(self.rounding_issues),
        }


def safe_decimal(value: Optional[str]) -> Optional[Decimal]:
    try:
        return Decimal(value)  # type: ignore[arg-type]
    except (InvalidOperation, TypeError):
        return None


def safe_datetime(value: Optional[str]) -> Optional[datetime]:
    try:
        return datetime.strptime(value, DATE_FMT)  # type: ignore[arg-type]
    except (ValueError, TypeError):
        return None


def index_by_id(rows: Iterable[dict]) -> Dict[str, List[dict]]:
    by_id: Dict[str, List[dict]] = defaultdict(list)
    for row in rows:
        tx_id = row.get("transaction_id", "")
        if tx_id:
            by_id[tx_id].append(row)
    return by_id


def find_duplicates(rows: Iterable[dict], dataset_name: str) -> List[DuplicateIssue]:
    id_counts = Counter(r.get("transaction_id", "") for r in rows if r.get("transaction_id"))
    return [
        DuplicateIssue(dataset=dataset_name, transaction_id=tx_id, count=count)
        for tx_id, count in sorted(id_counts.items())
        if count > 1
    ]


def detect_missing(left_by_id: Dict[str, List[dict]], right_by_id: Dict[str, List[dict]]) -> List[ReconcileIssue]:
    issues: List[ReconcileIssue] = []
    for tx_id in sorted(set(left_by_id) - set(right_by_id)):
        row = left_by_id[tx_id][0]
        issues.append(
            ReconcileIssue(
                transaction_id=tx_id,
                details=(
                    "Present in left dataset, missing in right dataset "
                    f"(left_amount={row.get('amount', '')}, left_date={row.get('transaction_date', '')})"
                ),
            )
        )
    return issues


def detect_extra(left_by_id: Dict[str, List[dict]], right_by_id: Dict[str, List[dict]]) -> List[ReconcileIssue]:
    issues: List[ReconcileIssue] = []
    for tx_id in sorted(set(right_by_id) - set(left_by_id)):
        row = right_by_id[tx_id][0]
        issues.append(
            ReconcileIssue(
                transaction_id=tx_id,
                details=(
                    "Present in right dataset, extra vs left dataset "
                    f"(right_amount={row.get('amount', '')}, right_date={row.get('transaction_date', '')})"
                ),
            )
        )
    return issues


def detect_amount_mismatch(
    left_by_id: Dict[str, List[dict]],
    right_by_id: Dict[str, List[dict]],
    tolerance: Decimal,
) -> List[ReconcileIssue]:
    issues: List[ReconcileIssue] = []
    for tx_id in sorted(set(left_by_id) & set(right_by_id)):
        left_row = left_by_id[tx_id][0]
        right_row = right_by_id[tx_id][0]
        left_raw = left_row.get("amount")
        right_raw = right_row.get("amount")
        left_amount = safe_decimal(left_raw)
        right_amount = safe_decimal(right_raw)

        if left_amount is not None and right_amount is not None:
            diff = left_amount - right_amount
            if abs(diff) > tolerance:
                issues.append(
                    ReconcileIssue(
                        transaction_id=tx_id,
                        details=f"left={left_amount}, right={right_amount}, diff={diff}",
                    )
                )
        elif left_raw != right_raw:
            issues.append(
                ReconcileIssue(
                    transaction_id=tx_id,
                    details=f"left={left_raw}, right={right_raw}, diff=non-numeric amount",
                )
            )
    return issues


def detect_date_issues(left_by_id: Dict[str, List[dict]], right_by_id: Dict[str, List[dict]]) -> List[ReconcileIssue]:
    issues: List[ReconcileIssue] = []
    for tx_id in sorted(set(left_by_id) & set(right_by_id)):
        left_row = left_by_id[tx_id][0]
        right_row = right_by_id[tx_id][0]
        left_raw = left_row.get("transaction_date")
        right_raw = right_row.get("transaction_date")
        left_dt = safe_datetime(left_raw)
        right_dt = safe_datetime(right_raw)

        if left_dt and right_dt:
            if left_dt.date() != right_dt.date():
                issues.append(
                    ReconcileIssue(
                        transaction_id=tx_id,
                        details=f"left={left_raw}, right={right_raw}, reason=Transaction dates differ",
                    )
                )
        elif left_raw != right_raw:
            issues.append(
                ReconcileIssue(
                    transaction_id=tx_id,
                    details=f"left={left_raw}, right={right_raw}, reason=Invalid/mismatched datetime format",
                )
            )
    return issues


def detect_unmatched_refunds(rows: Iterable[dict]) -> List[ReconcileIssue]:
    rows_list = list(rows)
    by_id = index_by_id(rows_list)
    issues: List[ReconcileIssue] = []
    for row in rows_list:
        if str(row.get("status", "")).strip().lower() != "refunded":
            continue
        tx_id = row.get("transaction_id", "")
        matches = by_id.get(tx_id, [])
        has_non_refund = any(str(m.get("status", "")).strip().lower() != "refunded" for m in matches)
        if not has_non_refund:
            issues.append(
                ReconcileIssue(
                    transaction_id=tx_id,
                    details=(
                        "Refund with no matching original "
                        f"(date={row.get('transaction_date', '')}, amount={row.get('amount', '')})"
                    ),
                )
            )
    return issues


def detect_rounding_issues(rows: Iterable[dict]) -> List[ReconcileIssue]:
    micro = [r for r in rows if r.get("merchant_category") == "MicroPayment"]
    if not micro:
        return []
    d_sum = sum((safe_decimal(r.get("amount")) or Decimal("0")) for r in micro)
    f_sum = sum(float(r.get("amount", "0")) for r in micro)
    float_as_decimal = Decimal(str(f_sum))
    if d_sum != float_as_decimal:
        tx_ids = ",".join(r.get("transaction_id", "") for r in micro if r.get("transaction_id"))
        return [
            ReconcileIssue(
                transaction_id=tx_ids or "MICROPAYMENT_GROUP",
                details=f"decimal_sum={d_sum}, float_sum={f_sum!r}",
            )
        ]
    return []


def reconcile_all_mismatches(
    left_rows: List[dict],
    right_rows: List[dict],
    amount_tolerance: Decimal = Decimal("0.00"),
) -> ReconcileResult:
    left_by_id = index_by_id(left_rows)
    right_by_id = index_by_id(right_rows)

    return ReconcileResult(
        missing=detect_missing(left_by_id, right_by_id),
        extra=detect_extra(left_by_id, right_by_id),
        amount_mismatch=detect_amount_mismatch(left_by_id, right_by_id, amount_tolerance),
        date_issues=detect_date_issues(left_by_id, right_by_id),
        duplicates_left=find_duplicates(left_rows, "left"),
        duplicates_right=find_duplicates(right_rows, "right"),
        unmatched_refunds=detect_unmatched_refunds(right_rows),
        rounding_issues=detect_rounding_issues(right_rows),
    )
