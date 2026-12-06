"""Monthly Revenue Tracker - a local Streamlit app.

Run with:  streamlit run app.py   (or double-click run.bat)
"""

from datetime import date
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# ---- Settings ---------------------------------------------------------------
CURRENCY = "$"  # change to "€", "£", "SAR ", etc.
DATA_FILE = Path(__file__).with_name("revenue.csv")
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
               "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


# ---- Data helpers -----------------------------------------------------------
def load_data() -> pd.DataFrame:
    """Read revenue.csv -> DataFrame with columns month (date, 1st of month), revenue (float)."""
    if not DATA_FILE.exists():
        return pd.DataFrame({"month": pd.Series(dtype="object"),
                             "revenue": pd.Series(dtype="float")})
    df = pd.read_csv(DATA_FILE, dtype={"month": str})
    df["month"] = pd.to_datetime(df["month"], format="%Y-%m").dt.date
    df["revenue"] = pd.to_numeric(df["revenue"], errors="coerce")
    return df.sort_values("month").reset_index(drop=True)


def save_data(df: pd.DataFrame) -> None:
    out = df[["month", "revenue"]].sort_values("month").copy()
    out["month"] = pd.to_datetime(out["month"]).dt.strftime("%Y-%m")
    out.to_csv(DATA_FILE, index=False)


def normalize_month(value) -> date | None:
    """Turn any date-like value into the 1st of its month (or None if blank)."""
    if value is None or pd.isna(value):
        return None
    ts = pd.Timestamp(value)
    return date(ts.year, ts.month, 1)


def with_growth(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values("month").reset_index(drop=True).copy()
    df["growth"] = df["revenue"].pct_change() * 100
    return df


def money(x: float) -> str:
    return f"{CURRENCY}{x:,.2f}"


def refresh() -> None:
    """Reset the table widget so it shows the freshly saved data, then rerun."""
    st.session_state.editor_version = st.session_state.get("editor_version", 0) + 1
    st.rerun()


# ---- Page -------------------------------------------------------------------
st.set_page_config(page_title="Revenue Tracker", page_icon="📈", layout="wide")
st.title("📈 Monthly Revenue Tracker")

df = load_data()

# Flash message carried across a rerun
if msg := st.session_state.pop("flash", None):
    st.success(msg)

left, right = st.columns([1, 2], gap="large")

# ---- Quick add ----------------------------------------------------------------
with left:
    st.subheader("Add / update a month")
    today = date.today()
    with st.form("quick_add", clear_on_submit=False):
        c1, c2 = st.columns(2)
        m = c1.selectbox("Month", range(1, 13), index=today.month - 1,
                         format_func=lambda i: MONTH_NAMES[i - 1])
        years = list(range(today.year - 10, today.year + 2))
        y = c2.selectbox("Year", years, index=years.index(today.year))
        amount = st.number_input(f"Revenue ({CURRENCY.strip()})", min_value=0.0,
                                 step=100.0, format="%.2f")
        submitted = st.form_submit_button("Save", type="primary", use_container_width=True)

    if submitted:
        month = date(y, m, 1)
        existed = (df["month"] == month).any()
        df = pd.concat([df[df["month"] != month],
                        pd.DataFrame({"month": [month], "revenue": [amount]})])
        save_data(df)
        verb = "Updated" if existed else "Added"
        st.session_state.flash = f"{verb} {MONTH_NAMES[m - 1]} {y}: {money(amount)}"
        refresh()

    # ---- Editable table -------------------------------------------------------
    st.subheader("All months")
    st.caption("Edit any cell to change a month. Use the + row to add, or select rows and delete. Changes save automatically.")

    table = with_growth(df) if not df.empty else df.assign(growth=pd.Series(dtype="float"))
    edited = st.data_editor(
        table,
        key=f"editor_{st.session_state.get('editor_version', 0)}",
        num_rows="dynamic",
        hide_index=True,
        use_container_width=True,
        column_config={
            "month": st.column_config.DateColumn("Month", format="MMM YYYY", required=True),
            "revenue": st.column_config.NumberColumn(f"Revenue ({CURRENCY.strip()})",
                                                     min_value=0, format="%.2f", required=True),
            "growth": st.column_config.NumberColumn("Change vs prev. month",
                                                    format="%.1f%%", disabled=True),
        },
    )

    # Detect changes and save them
    candidate = edited[["month", "revenue"]].copy()
    candidate["month"] = candidate["month"].map(normalize_month)
    incomplete = candidate["month"].isna() | candidate["revenue"].isna()
    duplicates = candidate.loc[~incomplete, "month"].duplicated(keep=False)

    if incomplete.any():
        st.info("Fill in both Month and Revenue for the new row to save it.")
    elif duplicates.any():
        dup = sorted(set(candidate.loc[~incomplete, "month"][duplicates]))
        st.error("Each month can appear only once. Duplicate: "
                 + ", ".join(d.strftime("%b %Y") for d in dup))
    else:
        def as_rows(frame: pd.DataFrame) -> list[tuple]:
            return sorted((normalize_month(mo), round(float(r), 2))
                          for mo, r in zip(frame["month"], frame["revenue"]))

        if as_rows(df) != as_rows(candidate):
            save_data(candidate)
            st.session_state.flash = "Changes saved."
            refresh()

# ---- Chart & summary ----------------------------------------------------------
with right:
    if df.empty:
        st.info("No revenue yet. Add your first month on the left to see the chart.")
    else:
        data = with_growth(df)
        latest = data.iloc[-1]
        prev_growth = latest["growth"]

        def short(x: float) -> str:
            return f"{CURRENCY}{x:,.0f}"

        year = latest["month"].year
        best = data.loc[data["revenue"].idxmax()]
        worst = data.loc[data["revenue"].idxmin()]

        k1, k2, k3 = st.columns(3)
        k1.metric(f"Latest · {latest['month'].strftime('%b %Y')}", short(latest["revenue"]),
                  delta=None if pd.isna(prev_growth) else f"{prev_growth:.1f}% vs prev.")
        k2.metric(f"Total {year}",
                  short(data.loc[data["month"].map(lambda d: d.year) == year, "revenue"].sum()))
        k3.metric("Monthly average", short(data["revenue"].mean()))
        k4, k5, _ = st.columns(3)
        k4.metric(f"Best · {best['month'].strftime('%b %Y')}", short(best["revenue"]))
        k5.metric(f"Worst · {worst['month'].strftime('%b %Y')}", short(worst["revenue"]))

        growth_text = data["growth"].map(lambda g: "—" if pd.isna(g) else f"{g:+.1f}%")
        fig = go.Figure(go.Scatter(
            x=pd.to_datetime(data["month"]),
            y=data["revenue"],
            mode="lines+markers",
            line=dict(width=3, color="#2563eb"),
            marker=dict(size=8),
            customdata=growth_text,
            hovertemplate=f"<b>%{{x|%b %Y}}</b><br>Revenue: {CURRENCY}%{{y:,.2f}}"
                          "<br>Change: %{customdata}<extra></extra>",
        ))
        fig.update_layout(
            height=460,
            margin=dict(l=10, r=10, t=30, b=10),
            xaxis=dict(title=None, tickformat="%b %Y", dtick="M1" if len(data) <= 24 else None),
            yaxis=dict(title=f"Revenue ({CURRENCY.strip()})", tickprefix=CURRENCY,
                       separatethousands=True, rangemode="tozero"),
            hovermode="x unified",
        )
        st.plotly_chart(fig, use_container_width=True)
