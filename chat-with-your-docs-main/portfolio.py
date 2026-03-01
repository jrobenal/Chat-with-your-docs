import streamlit as st
import yaml
import pandas as pd
import yfinance as yf
import plotly.express as px
from pathlib import Path
from datetime import datetime

st.set_page_config(page_title="Portfolio Tracker", page_icon="📈", layout="wide")

HOLDINGS_FILE = Path(__file__).parent / "holdings.yaml"

# Map internal tickers → yfinance symbols
TICKER_MAP = {
    "BTC": "BTC-USD",
    "02315M107": "VIIIX",   # Vanguard Institutional 500 Index (401k CUSIP)
}

# 529 unit prices are not publicly listed — current price shown as cost basis
NO_LIVE_PRICE = {"VTSMX_529_J", "VFINX_529_J", "VTSMX_529_M", "VFINX_529_M", "DFALV_529_M"}


@st.cache_data(ttl=300)
def load_holdings():
    with open(HOLDINGS_FILE) as f:
        return yaml.safe_load(f)["holdings"]


@st.cache_data(ttl=300)
def fetch_prices(tickers: tuple) -> dict:
    """Fetch latest close price for each ticker via yfinance (5-min cache)."""
    prices = {}
    for orig in tickers:
        if orig in NO_LIVE_PRICE:
            continue
        sym = TICKER_MAP.get(orig, orig)
        try:
            hist = yf.Ticker(sym).history(period="5d")
            if not hist.empty:
                prices[orig] = float(hist["Close"].dropna().iloc[-1])
        except Exception:
            pass
    return prices


def build_df(holdings: list, prices: dict) -> pd.DataFrame:
    rows = []
    for h in holdings:
        ticker = h["ticker"]
        shares = float(h["shares"])
        total_cost = float(h["total_cost_basis"])
        cost_per = float(h["cost_basis_per_unit"])

        if ticker in NO_LIVE_PRICE:
            cur_price = cost_per
            has_live = False
        elif ticker in prices:
            cur_price = prices[ticker]
            has_live = True
        else:
            cur_price = None
            has_live = False

        cur_val = shares * cur_price if cur_price is not None else None
        gain = (cur_val - total_cost) if cur_val is not None else None
        gain_pct = (gain / total_cost * 100) if (gain is not None and total_cost > 0) else None

        rows.append({
            "Account":        h["account"],
            "Ticker":         ticker,
            "Name":           h["name"],
            "Type":           h["asset_type"].capitalize(),
            "Shares":         shares,
            "Cost/Unit":      cost_per,
            "Total Cost":     total_cost,
            "Current Price":  cur_price,
            "Current Value":  cur_val,
            "Gain $":         gain,
            "Gain %":         gain_pct,
            "has_live":       has_live,
            "Acquired":       h["acquisition_date"],
        })
    return pd.DataFrame(rows)


def fmt_usd(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "—"
    return f"${v:,.2f}" if abs(v) < 10 else f"${v:,.0f}"


def fmt_pct(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "—"
    return f"{v:+.1f}%"


# ── Load & fetch ───────────────────────────────────────────────────────
holdings = load_holdings()
unique_tickers = tuple(dict.fromkeys(h["ticker"] for h in holdings))

# ── Header ─────────────────────────────────────────────────────────────
st.title("📈 Portfolio Tracker")

btn_col, ts_col = st.columns([1, 8])
with btn_col:
    if st.button("🔄 Refresh"):
        st.cache_data.clear()
        st.rerun()

with st.spinner("Fetching live prices…"):
    prices = fetch_prices(unique_tickers)

n_live = len(prices)
n_expected = sum(1 for t in unique_tickers if t not in NO_LIVE_PRICE)
with ts_col:
    st.caption(
        f"Updated {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} · "
        f"{n_live}/{n_expected} live prices fetched"
    )

df = build_df(holdings, prices)

# ── Summary Metrics ────────────────────────────────────────────────────
live_df  = df[df["has_live"]]
proxy_df = df[~df["has_live"]]

live_val   = live_df["Current Value"].sum()
proxy_val  = proxy_df["Current Value"].fillna(proxy_df["Total Cost"]).sum()
total_val  = live_val + proxy_val
total_cost = df["Total Cost"].sum()
live_cost  = live_df["Total Cost"].sum()
gain       = live_val - live_cost
gain_pct   = gain / live_cost * 100 if live_cost > 0 else 0

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total Portfolio",      f"${total_val:,.0f}",
          help="Live prices + cost basis for 529 plans (no public quote)")
c2.metric("Total Cost Basis",     f"${total_cost:,.0f}")
c3.metric("Unrealized Gain/Loss", f"${gain:,.0f}", f"{gain_pct:+.1f}%")
c4.metric("Lots / Tickers",       f"{len(df)} / {df['Ticker'].nunique()}")

st.divider()

# ── Holdings Table ─────────────────────────────────────────────────────
st.subheader("Holdings")

disp = df[[
    "Account", "Ticker", "Name", "Type", "Shares",
    "Cost/Unit", "Total Cost", "Current Price", "Current Value",
    "Gain $", "Gain %", "Acquired"
]].copy()

disp["Shares"]        = disp["Shares"].apply(lambda x: f"{x:,.4f}".rstrip("0").rstrip("."))
disp["Cost/Unit"]     = disp["Cost/Unit"].apply(fmt_usd)
disp["Total Cost"]    = disp["Total Cost"].apply(fmt_usd)
disp["Current Price"] = disp["Current Price"].apply(fmt_usd)
disp["Current Value"] = disp["Current Value"].apply(fmt_usd)
disp["Gain $"]        = disp["Gain $"].apply(fmt_usd)
disp["Gain %"]        = disp["Gain %"].apply(fmt_pct)

st.dataframe(disp, use_container_width=True, hide_index=True)
st.caption("529 positions show cost basis as current price — unit values are not publicly listed.")

st.divider()

# ── Allocation Charts ──────────────────────────────────────────────────
st.subheader("Allocation")

eff = df.copy()
eff["Val"] = eff["Current Value"].fillna(eff["Total Cost"])

acct_agg = eff.groupby("Account")["Val"].sum().reset_index()
tick_agg = (
    eff.groupby("Ticker")["Val"].sum()
    .sort_values(ascending=False)
    .reset_index()
)

# Collapse small tickers into "Other"
TOP_N = 12
if len(tick_agg) > TOP_N:
    top = tick_agg.head(TOP_N).copy()
    other_val = tick_agg.tail(len(tick_agg) - TOP_N)["Val"].sum()
    top = pd.concat(
        [top, pd.DataFrame([{"Ticker": "Other", "Val": other_val}])],
        ignore_index=True
    )
else:
    top = tick_agg

ch1, ch2 = st.columns(2)
with ch1:
    fig = px.pie(acct_agg, values="Val", names="Account", title="By Account")
    fig.update_traces(textposition="inside", textinfo="percent+label")
    fig.update_layout(showlegend=False, margin=dict(t=40, b=0, l=0, r=0))
    st.plotly_chart(fig, use_container_width=True)

with ch2:
    fig2 = px.pie(top, values="Val", names="Ticker", title="By Ticker (top 12 + other)")
    fig2.update_traces(textposition="inside", textinfo="percent+label")
    fig2.update_layout(showlegend=False, margin=dict(t=40, b=0, l=0, r=0))
    st.plotly_chart(fig2, use_container_width=True)

st.divider()

# ── Account Summary ────────────────────────────────────────────────────
st.subheader("By Account")

summary_rows = []
for acct in sorted(df["Account"].unique()):
    sub      = df[df["Account"] == acct]
    cost     = sub["Total Cost"].sum()
    val      = sub.assign(V=sub["Current Value"].fillna(sub["Total Cost"]))["V"].sum()
    live_sub = sub[sub["has_live"]]
    if not live_sub.empty:
        gl      = live_sub["Current Value"].sum() - live_sub["Total Cost"].sum()
        gl_cost = live_sub["Total Cost"].sum()
        gl_pct  = gl / gl_cost * 100 if gl_cost > 0 else None
    else:
        gl, gl_pct = None, None

    summary_rows.append({
        "Account":      acct,
        "Cost Basis":   fmt_usd(cost),
        "Est. Value":   fmt_usd(val),
        "Gain $ (live)": fmt_usd(gl),
        "Gain % (live)": fmt_pct(gl_pct),
        "Lots":         len(sub),
    })

st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)
