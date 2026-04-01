from pathlib import Path

import pandas as pd
import streamlit as st


DEFAULT_REPORT_PATH = Path("reconciliation_report.csv")


@st.cache_data
def load_report(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=["category", "transaction_id", "details"])
    return pd.read_csv(path)


def render_kpis(df: pd.DataFrame) -> None:
    st.subheader("Reconciliation KPIs")
    if df.empty:
        st.info("No reconciliation data available.")
        return

    counts = df["category"].value_counts().to_dict()
    categories = [
        "missing",
        "extra",
        "amount_mismatch",
        "date_issues",
        "duplicates",
        "unmatched_refunds",
        "rounding_issues",
    ]
    cols = st.columns(len(categories))
    for idx, category in enumerate(categories):
        cols[idx].metric(category, int(counts.get(category, 0)))


def render_filters(df: pd.DataFrame) -> pd.DataFrame:
    st.subheader("Filter Results")
    if df.empty:
        return df

    available_categories = sorted(df["category"].dropna().unique().tolist())
    selected_categories = st.multiselect(
        "Mismatch categories",
        options=available_categories,
        default=available_categories,
    )

    tx_search = st.text_input("Search transaction_id", value="").strip()
    details_search = st.text_input("Search details", value="").strip().lower()

    filtered = df.copy()
    if selected_categories:
        filtered = filtered[filtered["category"].isin(selected_categories)]
    else:
        filtered = filtered.iloc[0:0]

    if tx_search:
        filtered = filtered[
            filtered["transaction_id"]
            .astype(str)
            .str.contains(tx_search, case=False, na=False)
        ]

    if details_search:
        filtered = filtered[
            filtered["details"].astype(str).str.lower().str.contains(details_search, na=False)
        ]

    return filtered


def render_distribution(df: pd.DataFrame) -> None:
    st.subheader("Mismatch Distribution")
    if df.empty:
        st.info("No data to visualize.")
        return

    chart_df = (
        df.groupby("category", as_index=False)
        .size()
        .rename(columns={"size": "count"})
        .sort_values("count", ascending=False)
    )
    st.bar_chart(chart_df.set_index("category")["count"])


def render_table(df: pd.DataFrame) -> None:
    st.subheader("Issue Details")
    if df.empty:
        st.warning("No rows match the selected filters.")
        return

    st.dataframe(df, use_container_width=True, hide_index=True)
    st.caption(f"Rows shown: {len(df)}")


def main() -> None:
    st.set_page_config(page_title="Reconciliation Dashboard", layout="wide")
    st.title("Transaction Reconciliation Dashboard")
    st.caption("View mismatch counts, distribution, and detailed issue records.")

    with st.sidebar:
        st.header("Data Source")
        report_path_str = st.text_input(
            "Reconciliation report CSV path",
            value=str(DEFAULT_REPORT_PATH),
        )
        report_path = Path(report_path_str)
        st.write(f"Exists: `{report_path.exists()}`")

    df = load_report(report_path)
    render_kpis(df)
    render_distribution(df)
    filtered_df = render_filters(df)
    render_table(filtered_df)


if __name__ == "__main__":
    main()
