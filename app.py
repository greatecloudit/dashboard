"""MACPL Sales Dashboard (Streamlit) - replaces the Power BI sales report.

Data: SAP sales register (sap.py) + Targets.xlsx (DATA_DIR) -> metrics.py.
"""
from __future__ import annotations

import html
import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import auth
import metrics
import sap

IST = ZoneInfo("Asia/Kolkata")
DATA_DIR = Path(os.environ.get("DATA_DIR", Path(__file__).parent / "data"))
TARGETS_FILE = DATA_DIR / "Targets.xlsx"
CACHE_MINUTES = int(os.environ.get("CACHE_MINUTES", "15"))
AUTO_RELOAD_MINUTES = int(os.environ.get("AUTO_RELOAD_MINUTES", "15"))
HISTORY_DAYS = 45

NAVY = "#0a1f6e"
ORANGE = "#e8862a"

st.set_page_config(page_title="MACPL Sales Dashboard", layout="wide",
                   initial_sidebar_state="collapsed")


# ------------------------------------------------------------------ data
@st.cache_data(ttl=CACHE_MINUTES * 60, show_spinner="Fetching sales from SAP...")
def load_sales() -> tuple[pd.DataFrame, datetime]:
    today = datetime.now(IST).date()
    df = sap.fetch_sales_register(today - timedelta(days=HISTORY_DAYS), today)
    return df, datetime.now(IST)


def _codes(s: pd.Series) -> pd.Series:
    return s.astype("string").str.strip().str.replace(r"\.0$", "", regex=True)


@st.cache_data(show_spinner=False)
def load_targets(path: str, mtime: float) -> tuple[pd.DataFrame, dict[str, str]]:
    """Sheet1 (targets) and CustomerCodeMap (raw code -> primary code)."""
    sheets = pd.read_excel(path, sheet_name=None, dtype=str)
    t = sheets["Sheet1"]
    for c in ("Customer Code", "Material Code"):
        t[c] = _codes(t[c])
    t["Total Schedule"] = pd.to_numeric(t["Total Schedule"], errors="coerce")
    code_map: dict[str, str] = {}
    m = sheets.get("CustomerCodeMap")
    if m is not None and {"Raw Code", "Primary Code"} <= set(m.columns):
        m = m.dropna(subset=["Raw Code", "Primary Code"])
        code_map = dict(zip(_codes(m["Raw Code"]), _codes(m["Primary Code"])))
    return t, code_map


# ----------------------------------------------------------------- style
st.markdown(f"""
<style>
  #MainMenu, header[data-testid="stHeader"], footer, .stDeployButton {{ display: none !important; }}
  .stApp {{ background: #eef0f4; }}
  .block-container {{ padding-top: 1rem; padding-bottom: 0.5rem; max-width: 100%; }}
  .banner {{ background: {NAVY}; color: #fff; font-weight: 800; font-size: 30px;
             padding: 8px 28px; letter-spacing: .5px; display: inline-block;
             clip-path: polygon(0 0, 94% 0, 100% 50%, 94% 100%, 0 100%); padding-right: 60px; }}
  .cards {{ display: flex; gap: 22px; margin-top: 14px; }}
  .card {{ flex: 1; background: #fff; border-radius: 6px; padding: 16px 10px; text-align: center;
           box-shadow: 0 3px 10px rgba(0,0,0,.12); }}
  .card .t {{ color: {ORANGE}; font-weight: 700; font-size: 18px; }}
  .card .v {{ color: {NAVY}; font-weight: 800; font-size: 28px; margin-top: 6px; }}
  div[data-testid="stMultiSelect"] label p {{ color: {ORANGE}; font-weight: 700; font-size: 16px; }}
  .footer {{ margin-top: 10px; background: linear-gradient(100deg, {ORANGE} 78%, {NAVY} 78%);
             color: #222; text-align: center; font-weight: 800; font-size: 24px; padding: 6px; }}
</style>
""", unsafe_allow_html=True)

# Portal login, checked on every run before any data is loaded or shown.
user = auth.require_login()

if AUTO_RELOAD_MINUTES > 0:
    # Wall-screen mode: reload the page so it picks up fresh data.
    components.html(
        f"<script>setTimeout(() => window.parent.location.reload(), {AUTO_RELOAD_MINUTES * 60_000});</script>",
        height=0)

# ------------------------------------------------------------------ load
try:
    sales, fetched_at = load_sales()
except Exception as exc:  # noqa: BLE001 - show any SAP problem on the page
    st.error(f"Could not load sales data from SAP: {exc}")
    st.stop()

targets, code_map = None, {}
if TARGETS_FILE.exists():
    try:
        targets, code_map = load_targets(str(TARGETS_FILE), TARGETS_FILE.stat().st_mtime)
    except Exception as exc:  # noqa: BLE001
        st.warning(f"Targets.xlsx could not be read, target columns are blank: {exc}")
else:
    st.warning(f"No targets file at {TARGETS_FILE}; target columns are blank.")

today = fetched_at.date()

# --------------------------------------------------------- header+filters
left, f_plant, f_cust, f_prod = st.columns([3.2, 0.9, 1.4, 1.4])
with f_plant:
    plants = st.multiselect("Plant", sorted(p for p in sales["Plant"].unique() if p),
                            placeholder="All")
with f_cust:
    customers_sel = st.multiselect("Customer Name", sorted(sales["Customer Name"].dropna().unique()),
                                   placeholder="Search")
with f_prod:
    products_sel = st.multiselect("Product Name", sorted(sales["Product Name"].dropna().unique()),
                                  placeholder="Search")

view = sales
if plants:
    view = view[view["Plant"].isin(plants)]
if customers_sel:
    view = view[view["Customer Name"].isin(customers_sel)]
if products_sel:
    view = view[view["Product Name"].isin(products_sel)]

c = metrics.cards(view, today)
with left:
    st.markdown(f"""
      <div class="banner">SALES DASHBOARD</div>
      <div class="cards">
        <div class="card"><div class="t">Today Sales</div><div class="v">{metrics.inr_short(c.today) or "₹ 0"}</div></div>
        <div class="card"><div class="t">Yesterday Sales</div><div class="v">{metrics.inr_short(c.yesterday) or "₹ 0"}</div></div>
        <div class="card"><div class="t">Total Sales</div><div class="v">{metrics.inr_short(c.month) or "₹ 0"}</div></div>
      </div>""", unsafe_allow_html=True)

# ----------------------------------------------------------------- table
rows, total = metrics.customer_table(view, targets, today, code_map)
COLS = ["Qty Today", "Sales Today", "Target Qty (Daily)", "Qty Yesterday", "Sales Yesterday",
        "Total Rej (Qty)", "Monthly Schedule", "Target Qty (Month To Date)",
        "Qty Sold This Month", "Sales This Month"]


def _cells(r: dict) -> str:
    return "".join(f"<td>{html.escape(r[k])}</td>" for k in COLS)


body = []
for i, r in enumerate(rows):
    cls = "odd" if i % 2 else "even"
    btn = '<span class="tg">+</span>' if r["children"] else '<span class="tg sp"></span>'
    body.append(f'<tr class="cust {cls}" data-i="{i}"><th>{btn}{html.escape(r["label"])}</th>{_cells(r)}</tr>')
    for ch in r["children"]:
        body.append(f'<tr class="prod p{i}" hidden><th>{html.escape(ch["label"])}</th>{_cells(ch)}</tr>')

head = "".join(f"<th>{html.escape(k)}</th>" for k in COLS)
table_height = min(64 + 44 * (len(rows) + 1), 560)
components.html(f"""
<style>
  body {{ margin: 0; font-family: "Segoe UI", Arial, sans-serif; }}
  .wrap {{ height: {table_height - 4}px; overflow: auto; background: #fff;
           box-shadow: 0 3px 10px rgba(0,0,0,.12); }}
  table {{ border-collapse: separate; border-spacing: 0; width: 100%; font-size: 15px; }}
  thead th {{ position: sticky; top: 0; background: #e6e7ea; color: {NAVY}; font-weight: 700;
              padding: 8px 6px; border-right: 3px solid #fff; z-index: 1; }}
  tbody td {{ text-align: center; font-weight: 700; padding: 7px 6px; border-right: 3px solid #fff;
              border-bottom: 3px solid #fff; white-space: nowrap; }}
  tbody th {{ text-align: left; font-weight: 700; padding: 7px 8px; border-right: 3px solid #fff;
              border-bottom: 3px solid #fff; min-width: 260px; }}
  tr.even {{ color: {ORANGE}; }}  tr.odd {{ color: {NAVY}; }}
  tr.cust {{ background: #f2f3f5; cursor: pointer; }}
  tr.prod {{ background: #fff; color: #444; font-size: 13.5px; }}
  tr.prod th {{ padding-left: 38px; font-weight: 600; }}
  tr.prod td {{ font-weight: 600; }}
  .tg {{ display: inline-block; width: 14px; height: 14px; line-height: 13px; font-size: 13px;
         text-align: center; border: 1px solid currentColor; margin-right: 10px; }}
  .tg.sp {{ border-color: transparent; }}
  tfoot td, tfoot th {{ position: sticky; bottom: 0; background: #fff; color: #111; font-weight: 800;
                        padding: 9px 6px; border-top: 2px solid #ccc; text-align: center; }}
  tfoot th {{ text-align: left; padding-left: 32px; }}
</style>
<div class="wrap"><table>
  <thead><tr><th>Customer Name</th>{head}</tr></thead>
  <tbody>{"".join(body) or '<tr><td colspan="11">No sales activity this month for the selected filters.</td></tr>'}</tbody>
  <tfoot><tr><th>Total</th>{_cells(total)}</tr></tfoot>
</table></div>
<script>
  document.querySelectorAll("tr.cust").forEach(tr => tr.addEventListener("click", () => {{
    const rows = document.querySelectorAll("tr.p" + tr.dataset.i);
    if (!rows.length) return;
    const open = rows[0].hidden;
    rows.forEach(r => r.hidden = !open);
    tr.querySelector(".tg").textContent = open ? "−" : "+";
  }}));
</script>
""", height=table_height)

st.markdown(f'<div class="footer">Last Refreshed - {fetched_at:%d-%b-%Y %I:%M %p}</div>',
            unsafe_allow_html=True)
st.caption(f"Signed in as {html.escape(user.full_name)} ({html.escape(user.employee_code)})")

if st.button("Refresh now"):
    load_sales.clear()
    st.rerun()
