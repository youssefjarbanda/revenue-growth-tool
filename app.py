"""Monthly Revenue Tracker - Streamlit app with Google login and per-user data.

Run locally:  streamlit run app.py   (or double-click run.bat)
Setup for Streamlit Cloud: see README.md
"""

import os
import re
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from sqlalchemy import text

# ---- Settings ---------------------------------------------------------------
CURRENCY = "$"  # change to "€", "£", "SAR ", etc.
LOCAL_DB = Path(__file__).with_name("revenue.db")
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
               "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
# For local testing only: set this environment variable to skip Google login.
# Never set it on Streamlit Cloud.
DEV_USER = os.environ.get("REVENUE_DEV_USER")

st.set_page_config(page_title="Revenue Tracker", page_icon="📈", layout="wide")


# ---- Secrets helpers --------------------------------------------------------
def secret_section(*path):
    """Return a nested section of st.secrets, or None if it (or the secrets file) is missing."""
    try:
        node = st.secrets
        for key in path:
            node = node[key]
        return node
    except (KeyError, FileNotFoundError, Exception):
        return None


# ---- Login ------------------------------------------------------------------
def current_user_email() -> str:
    """Return the signed-in user's email, or show the login screen and stop."""
    if DEV_USER:
        st.sidebar.warning(f"Dev mode: signed in as {DEV_USER}")
        return DEV_USER.lower()

    if secret_section("auth") is None:
        st.title("📈 Monthly Revenue Tracker")
        st.error("Google login isn't configured yet. Add the [auth] section to your "
                 "Streamlit secrets. See README.md.")
        st.stop()

    if not st.user.is_logged_in:
        st.title("📈 Monthly Revenue Tracker")
        st.write("Sign in to see and track your own revenue. Your data is private to your account.")
        if st.button("Sign in with Google", type="primary"):
            st.login("google")
        st.stop()

    with st.sidebar:
        st.write(f"Signed in as **{st.user.email}**")
        if st.button("Log out"):
            st.logout()
    return str(st.user.email).lower()


# ---- Database ---------------------------------------------------------------
@st.cache_resource
def get_connection():
    if secret_section("connections", "revenue_db") is not None:
        conn = st.connection("revenue_db", type="sql")  # Supabase / Postgres from secrets
    else:
        conn = st.connection("revenue_db", type="sql", url=f"sqlite:///{LOCAL_DB.as_posix()}")
    with conn.session as s:
        s.execute(text("""
            CREATE TABLE IF NOT EXISTS revenue (
                user_email TEXT NOT NULL,
                month      TEXT NOT NULL,          -- 'YYYY-MM'
                revenue    NUMERIC(14, 2) NOT NULL,
                PRIMARY KEY (user_email, month)
            )
        """))
        s.commit()
    return conn


def load_data(email: str) -> pd.DataFrame:
    """This user's rows -> DataFrame with columns month (date, 1st of month), revenue (float)."""
    with get_connection().session as s:
        rows = s.execute(text("SELECT month, revenue FROM revenue WHERE user_email = :e"),
                         {"e": email}).fetchall()
    df = pd.DataFrame(rows, columns=["month", "revenue"])
    df["month"] = [date(int(m[:4]), int(m[5:7]), 1) for m in df["month"]]
    df["month"] = df["month"].astype("object")
    df["revenue"] = df["revenue"].astype(float)
    return df.sort_values("month").reset_index(drop=True)


def upsert_month(email: str, month: date, amount: float) -> None:
    with get_connection().session as s:
        s.execute(text("""
            INSERT INTO revenue (user_email, month, revenue) VALUES (:e, :m, :r)
            ON CONFLICT (user_email, month) DO UPDATE SET revenue = excluded.revenue
        """), {"e": email, "m": month.strftime("%Y-%m"), "r": round(amount, 2)})
        s.commit()


def replace_all(email: str, df: pd.DataFrame) -> None:
    """Replace all of this user's rows with df (used by the editable table)."""
    rows = [{"e": email, "m": m.strftime("%Y-%m"), "r": round(float(r), 2)}
            for m, r in zip(df["month"], df["revenue"])]
    with get_connection().session as s:
        s.execute(text("DELETE FROM revenue WHERE user_email = :e"), {"e": email})
        if rows:
            s.execute(text("INSERT INTO revenue (user_email, month, revenue) VALUES (:e, :m, :r)"),
                      rows)
        s.commit()


# ---- Small helpers ----------------------------------------------------------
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


def parse_amount(raw: str) -> float | None:
    """Keep only digits and the first decimal point. Returns None if nothing numeric is left."""
    cleaned = re.sub(r"[^\d.]", "", raw or "")
    if "." in cleaned:
        whole, _, frac = cleaned.partition(".")
        cleaned = whole + "." + frac.replace(".", "")[:2]
    if cleaned in ("", "."):
        return None
    return float(cleaned)


def format_amount(value: float) -> str:
    return f"{value:,.2f}" if value % 1 else f"{value:,.0f}"


def bump_editor() -> None:
    """Reset the table widget so it shows freshly saved data."""
    st.session_state.editor_version = st.session_state.get("editor_version", 0) + 1


# ---- Widget callbacks (run before the page redraws) -------------------------
def shift_month(delta: int) -> None:
    total = st.session_state.q_year * 12 + (st.session_state.q_month - 1) + delta
    st.session_state.q_year, m0 = divmod(total, 12)
    st.session_state.q_month = m0 + 1


def clean_amount_field() -> None:
    value = parse_amount(st.session_state.q_amount)
    st.session_state.q_amount = "" if value is None else format_amount(value)


def save_month(email: str) -> None:
    value = parse_amount(st.session_state.q_amount)
    if value is None:
        st.session_state.flash = ("error", "Enter a revenue amount (numbers only) before saving.")
        return
    month = date(st.session_state.q_year, st.session_state.q_month, 1)
    upsert_month(email, month, value)
    st.session_state.flash = ("success", f"Saved {month.strftime('%b %Y')}: {money(value)}")
    st.session_state.q_amount = ""
    shift_month(+1)  # move on to the next month
    bump_editor()


# ---- Page -------------------------------------------------------------------
email = current_user_email()
st.title("📈 Monthly Revenue Tracker")

df = load_data(email)

if flash := st.session_state.pop("flash", None):
    kind, msg = flash
    (st.success if kind == "success" else st.error)(msg)

today = date.today()
st.session_state.setdefault("q_month", today.month)
st.session_state.setdefault("q_year", today.year)
st.session_state.setdefault("q_amount", "")

left, right = st.columns([1, 2], gap="large")

# ---- Quick add ----------------------------------------------------------------
with left:
    st.subheader("Add / update a month")
    with st.container(border=True):
        b_prev, c_label, b_next = st.columns([1, 2, 1], vertical_alignment="center")
        b_prev.button("◀", on_click=shift_month, args=(-1,), help="Previous month",
                      width="stretch")
        c_label.markdown(
            f"<div style='text-align:center;font-size:1.25rem;font-weight:600'>"
            f"{MONTH_NAMES[st.session_state.q_month - 1]} {st.session_state.q_year}</div>",
            unsafe_allow_html=True)
        b_next.button("▶", on_click=shift_month, args=(+1,), help="Next month",
                      width="stretch")

        c_month, c_year = st.columns(2)
        c_month.selectbox("Month", range(1, 13), key="q_month",
                          format_func=lambda i: MONTH_NAMES[i - 1])
        y = st.session_state.q_year
        years = list(range(min(today.year - 10, y), max(today.year + 2, y) + 1))
        c_year.selectbox("Year", years, key="q_year")

        st.text_input(f"Revenue ({CURRENCY.strip()})", key="q_amount",
                      placeholder="e.g. 12,500", on_change=clean_amount_field,
                      help="Numbers only. Anything else is removed automatically.")
        st.button("Save", type="primary", width="stretch",
                  on_click=save_month, args=(email,))

    # ---- Editable table -------------------------------------------------------
    st.subheader("All months")
    st.caption("Edit any cell to change a month. Use the + row to add, or select rows and delete. "
               "Changes save automatically.")

    table = with_growth(df) if not df.empty else df.assign(growth=pd.Series(dtype="float"))
    edited = st.data_editor(
        table,
        key=f"editor_{st.session_state.get('editor_version', 0)}",
        num_rows="dynamic",
        hide_index=True,
        width="stretch",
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
            replace_all(email, candidate)
            st.session_state.flash = ("success", "Changes saved.")
            bump_editor()
            st.rerun()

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
        st.plotly_chart(fig, width="stretch")
