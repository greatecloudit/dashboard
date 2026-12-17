"""Sales dashboard - replaces the MACPL "Sales Data" Power BI report.

Data: dashboards/sales/data.py -> dashboards/sales/metrics.py.
"""
from __future__ import annotations

import html
import os

import streamlit as st
import streamlit.components.v1 as components

from dashboards.sales import data, metrics
from lib import auth, registry, theme

DASHBOARD = registry.get("sales")
AUTO_RELOAD_MINUTES = int(os.environ.get("AUTO_RELOAD_MINUTES", "15"))

st.set_page_config(page_title=f"MACPL {DASHBOARD.title}", layout="wide",
                   initial_sidebar_state="collapsed")
theme.apply()

# Portal login, checked on every run before any data is loaded or shown.
user = auth.require_login(DASHBOARD)

if AUTO_RELOAD_MINUTES > 0:
    # Wall-screen mode: reload the page so it picks up fresh data.
    components.html(
        f"<script>setTimeout(() => window.parent.location.reload(), {AUTO_RELOAD_MINUTES * 60_000});</script>",
        height=0)

# ------------------------------------------------------------------ load
try:
    sales, fetched_at = data.load_sales()
except Exception as exc:  # noqa: BLE001 - show any SAP problem on the page
    st.error(f"Could not load sales data from SAP: {exc}")
    st.stop()

targets, code_map, targets_warning = data.load_targets_if_present()
if targets_warning:
    st.warning(targets_warning)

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
    st.markdown(
        theme.banner("Sales Dashboard")
        + theme.cards([
            ("Today Sales", metrics.inr_short(c.today) or "₹ 0"),
            ("Yesterday Sales", metrics.inr_short(c.yesterday) or "₹ 0"),
            ("Total Sales", metrics.inr_short(c.month) or "₹ 0"),
        ]), unsafe_allow_html=True)

# --------------------------------------------------------- update targets
with st.expander("Update targets (Targets.xlsx)"):
    updated = data.targets_updated()
    st.caption(
        f"Targets last uploaded here: {updated}." if updated
        else "Targets have never been uploaded here - the file was placed on the server by hand.")
    st.caption("Sheet1 must have Customer Code, Material Code and Total Schedule. "
               "The file in use is kept in data/history/ before it is replaced.")
    upload = st.file_uploader("New Targets.xlsx", type=["xlsx"], key="targets_upload",
                              label_visibility="collapsed")
    if upload is not None:
        raw = upload.getvalue()
        try:
            n_rows = data.validate_targets(raw)
        except data.TargetsRejected as exc:
            st.error(f"Not applied. {exc}")
        else:
            st.success(f"Checked: {n_rows} target rows.")
            if st.button(f"Replace targets with {upload.name}", type="primary"):
                try:
                    data.save_targets(raw, user.full_name or user.employee_code)
                except OSError as exc:
                    st.error(f"Could not save the file: {exc}")
                else:
                    st.success("Targets updated.")
                    st.rerun()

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
  thead th {{ position: sticky; top: 0; background: #e6e7ea; color: {theme.NAVY}; font-weight: 700;
              padding: 8px 6px; border-right: 3px solid #fff; z-index: 1; }}
  tbody td {{ text-align: center; font-weight: 700; padding: 7px 6px; border-right: 3px solid #fff;
              border-bottom: 3px solid #fff; white-space: nowrap; }}
  tbody th {{ text-align: left; font-weight: 700; padding: 7px 8px; border-right: 3px solid #fff;
              border-bottom: 3px solid #fff; min-width: 260px; }}
  tr.even {{ color: {theme.ORANGE}; }}  tr.odd {{ color: {theme.NAVY}; }}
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

theme.footer(f"Last Refreshed - {fetched_at:%d-%b-%Y %I:%M %p}")
st.caption(f"Signed in as {html.escape(user.full_name)} ({html.escape(user.employee_code)})")

if st.button("Refresh now"):
    data.load_sales.clear()
    st.rerun()
