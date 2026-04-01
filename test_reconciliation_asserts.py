from decimal import Decimal

from reconciliation_functions import (
    detect_amount_mismatch,
    detect_date_issues,
    detect_extra,
    detect_missing,
    detect_rounding_issues,
    detect_unmatched_refunds,
    find_duplicates,
    index_by_id,
    reconcile_all_mismatches,
)


def make_row(
    tx_id: str,
    amount: str = "10.00",
    date: str = "2026-01-01 10:00:00",
    status: str = "Completed",
    category: str = "Groceries",
):
    return {
        "transaction_id": tx_id,
        "user_id": "U1001",
        "transaction_date": date,
        "amount": amount,
        "currency": "USD",
        "payment_method": "Card",
        "merchant_category": category,
        "country": "US",
        "status": status,
        "is_fraud": "0",
    }


def test_missing_and_extra():
    left = [make_row("TXN1"), make_row("TXN2")]
    right = [make_row("TXN2"), make_row("TXN3")]
    left_by_id = index_by_id(left)
    right_by_id = index_by_id(right)

    missing = detect_missing(left_by_id, right_by_id)
    extra = detect_extra(left_by_id, right_by_id)

    assert len(missing) == 1
    assert missing[0].transaction_id == "TXN1"
    assert len(extra) == 1
    assert extra[0].transaction_id == "TXN3"


def test_amount_mismatch():
    left = [make_row("TXN1", amount="100.00")]
    right = [make_row("TXN1", amount="100.05")]
    issues = detect_amount_mismatch(index_by_id(left), index_by_id(right), Decimal("0.00"))
    assert len(issues) == 1
    assert issues[0].transaction_id == "TXN1"

    issues_with_tolerance = detect_amount_mismatch(
        index_by_id(left),
        index_by_id(right),
        Decimal("0.10"),
    )
    assert len(issues_with_tolerance) == 0


def test_date_issues():
    left = [make_row("TXN1", date="2026-01-01 10:00:00")]
    right = [make_row("TXN1", date="2026-02-01 10:00:00")]
    issues = detect_date_issues(index_by_id(left), index_by_id(right))
    assert len(issues) == 1
    assert issues[0].transaction_id == "TXN1"


def test_duplicates():
    rows = [
        make_row("TXN1"),
        make_row("TXN1"),
        make_row("TXN1"),
        make_row("TXN2"),
        make_row("TXN2"),
        make_row("TXN3"),
    ]
    duplicates = find_duplicates(rows, "right")
    assert len(duplicates) == 2
    by_id = {d.transaction_id: d for d in duplicates}
    assert by_id["TXN1"].count == 3
    assert by_id["TXN1"].duplicate_rows == 2
    assert by_id["TXN2"].count == 2
    assert by_id["TXN2"].duplicate_rows == 1


def test_unmatched_refunds():
    rows = [
        make_row("TXN1", status="Refunded"),
        make_row("TXN2", status="Completed"),
        make_row("TXN2", status="Refunded"),
    ]
    issues = detect_unmatched_refunds(rows)
    assert len(issues) == 1
    assert issues[0].transaction_id == "TXN1"


def test_rounding_issues():
    rows = [
        make_row("TXN_A", amount="0.10", category="MicroPayment"),
        make_row("TXN_B", amount="0.20", category="MicroPayment"),
    ]
    issues = detect_rounding_issues(rows)
    assert len(issues) == 1
    assert "decimal_sum=0.30" in issues[0].details


def test_reconcile_all_mismatches():
    left = [
        make_row("TXN1", amount="10.00"),
        make_row("TXN2", amount="20.00"),
        make_row("TXN_DUP", amount="30.00"),
        make_row("TXN_DUP", amount="30.00"),
        make_row("TXN_DUP", amount="30.00"),
    ]
    right = [
        make_row("TXN2", amount="21.00"),  # amount mismatch
        make_row("TXN3", amount="40.00"),  # extra
        make_row("TXN_DUP", amount="30.00", date="2026-02-01 10:00:00"),  # date issue
        make_row("TXN_DUP", amount="30.00", date="2026-02-01 10:00:00"),  # duplicate
        make_row("TXN_DUP2", amount="31.00", date="2026-02-01 10:00:00"),  # extra
        make_row("TXN_DUP2", amount="31.00", date="2026-02-01 10:00:00"),  # duplicate
        make_row("TXN_REF", amount="9.99", status="Refunded"),  # unmatched refund
        make_row("TXN_MIC1", amount="0.10", category="MicroPayment"),
        make_row("TXN_MIC2", amount="0.20", category="MicroPayment"),
    ]

    result = reconcile_all_mismatches(left, right, amount_tolerance=Decimal("0.00"))
    summary = result.summary()

    assert summary["missing"] == 1  # TXN1
    assert summary["extra"] == 5  # TXN3, TXN_DUP2, TXN_REF, TXN_MIC1, TXN_MIC2
    assert summary["amount_mismatch"] == 1  # TXN2
    assert summary["date_issues"] == 1  # TXN_DUP
    assert summary["duplicates"] == 4  # left:2 duplicate rows (TXN_DUP), right:2 (TXN_DUP, TXN_DUP2)
    assert summary["unmatched_refunds"] == 1  # TXN_REF
    assert summary["rounding_issues"] == 1  # micropayment float precision


def run_all_tests():
    test_missing_and_extra()
    test_amount_mismatch()
    test_date_issues()
    test_duplicates()
    test_unmatched_refunds()
    test_rounding_issues()
    test_reconcile_all_mismatches()
    print("All assert-based reconciliation tests passed.")


if __name__ == "__main__":
    run_all_tests()
