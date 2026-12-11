"""Dashboard calculations: a pandas port of the Power BI measures.

Power BI measure            -> here
Sales/Qty Today/Yesterday   -> billing types F2/S1 on BillingDocumentDate = today / today-1
Sales/Qty This Month        -> F2/S1 in the current calendar month
Qty Rejection This Month    -> S2/G2/CBRE, distribution channel 16/19, current month
Has Month Activity          -> any amount/qty since the 1st of the month or yesterday (row filter)
Monthly Schedule            -> Targets[Total Schedule] for the products the row has sold
Target Qty (Daily)          -> schedule / working days in month (Mon-Sat)
Target Qty (Month To Date)  -> schedule x elapsed working days / working days in month
"""
from __future__ import annotations

import calendar
import math
from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

SALE_TYPES = {"F2", "S1"}
REJECTION_TYPES = {"S2", "G2", "CBRE"}
REJECTION_CHANNELS = {"16", "19"}

VALUE_COLS = [
    "qty_today", "sales_today", "qty_yest", "sales_yest", "rej_month",
    "qty_month", "sales_month", "act_amt", "act_qty",
]


# ---------------------------------------------------------------- formatting
def inr_short(x) -> str:
    """Same rule as the Power BI SWITCH(LEN(ROUND(x,0))): K / L / Cr."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return ""
    digits = len(str(int(round(abs(x)))))
    if digits in (4, 5):
        return f"₹ {x / 1_000:,.2f} K"
    if digits in (6, 7):
        return f"₹ {x / 100_000:,.2f} L"
    if digits >= 8:
        return f"₹ {x / 10_000_000:,.2f} Cr"
    return f"₹ {x:,.0f}"


def qty(x) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return ""
    return f"{round(x):,}"


def product_display(name: str, code: str) -> str:
    code = str(code)
    shown = str(int(code)) if code.isdigit() else code
    return f"{name} ({shown})"


# ------------------------------------------------------------------ calendar
def working_days(today: date) -> tuple[int, int]:
    """(working days in month, working days elapsed incl. today); Sunday is off."""
    last = calendar.monthrange(today.year, today.month)[1]
    days = [today.replace(day=d) for d in range(1, last + 1)]
    total = sum(1 for d in days if d.weekday() != 6)
    elapsed = sum(1 for d in days if d <= today and d.weekday() != 6)
    return total, elapsed


# ------------------------------------------------------------------- targets
def targets_by_product(targets: pd.DataFrame | None) -> dict[str, float]:
    if targets is None or targets.empty:
        return {}
    t = targets.dropna(subset=["Material Code"])
    return t.groupby("Material Code")["Total Schedule"].sum(min_count=1).dropna().to_dict()


# --------------------------------------------------------------------- table
def _prepare(df: pd.DataFrame, today: date) -> pd.DataFrame:
    d = df.copy()
    bd = d["BillingDocumentDate"]
    yest = today - timedelta(days=1)
    month_start = today.replace(day=1)
    sale = d["Billing Type"].isin(SALE_TYPES)
    in_month = bd.map(lambda x: x is not None and x.year == today.year and x.month == today.month)
    rej = d["Billing Type"].isin(REJECTION_TYPES) & d["Dist Channel"].isin(REJECTION_CHANNELS) & in_month
    active = bd.map(lambda x: x is not None and (x >= month_start or x == yest))

    d["qty_today"] = d["Qty"].where(sale & (bd == today))
    d["sales_today"] = d["Amount"].where(sale & (bd == today))
    d["qty_yest"] = d["Qty"].where(sale & (bd == yest))
    d["sales_yest"] = d["Amount"].where(sale & (bd == yest))
    d["rej_month"] = d["Qty"].where(rej)
    d["qty_month"] = d["Qty"].where(sale & in_month)
    d["sales_month"] = d["Amount"].where(sale & in_month)
    d["act_amt"] = d["Amount"].where(active)
    d["act_qty"] = d["Qty"].where(active)
    return d


def _sum(g):
    # min_count=1 keeps "no rows" blank, like Power BI.
    return g[VALUE_COLS].sum(min_count=1)


def _is_active(row) -> bool:
    return (row["act_amt"] if pd.notna(row["act_amt"]) else 0) != 0 or (
        row["act_qty"] if pd.notna(row["act_qty"]) else 0) != 0


@dataclass
class Cards:
    today: float
    yesterday: float
    month: float


def cards(df: pd.DataFrame, today: date) -> Cards:
    d = _prepare(df, today)
    return Cards(d["sales_today"].sum(min_count=1), d["sales_yest"].sum(min_count=1),
                 d["sales_month"].sum(min_count=1))


def _row(label: str, v, sched, total_wd: int, elapsed_wd: int) -> dict:
    has_t = sched is not None and not (isinstance(sched, float) and math.isnan(sched)) and sched != 0
    return {
        "label": label,
        "Qty Today": qty(v["qty_today"]),
        "Sales Today": inr_short(v["sales_today"]),
        "Target Qty (Daily)": qty(sched / total_wd) if has_t else "",
        "Qty Yesterday": qty(v["qty_yest"]),
        "Sales Yesterday": inr_short(v["sales_yest"]),
        "Total Rej (Qty)": qty(v["rej_month"]),
        "Monthly Schedule": qty(sched) if has_t else "",
        "Target Qty (Month To Date)": qty(sched * elapsed_wd / total_wd) if has_t else "",
        "Qty Sold This Month": qty(v["qty_month"]),
        "Sales This Month": inr_short(v["sales_month"]),
    }


def customer_table(df: pd.DataFrame, targets: pd.DataFrame | None, today: date) -> tuple[list[dict], dict]:
    """Customer rows (each with product children) and the total row."""
    total_wd, elapsed_wd = working_days(today)
    tgt = targets_by_product(targets)
    d = _prepare(df, today)

    customers = []
    visible_products: set[str] = set()
    grand_sched = 0.0
    for cust, cdf in d.groupby("Customer Name", dropna=False):
        v = _sum(cdf)
        if not _is_active(v):
            continue
        products = set(cdf["Product"].unique())
        sched = sum(tgt[p] for p in products if p in tgt) if any(p in tgt for p in products) else None
        row = _row(str(cust), v, sched, total_wd, elapsed_wd)
        row["_sort"] = v["sales_month"] if pd.notna(v["sales_month"]) else float("-inf")

        children = []
        for (pcode, pname), pdf in cdf.groupby(["Product", "Product Name"], dropna=False):
            pv = _sum(pdf)
            if not _is_active(pv):
                continue
            prow = _row(product_display(pname, pcode), pv, tgt.get(pcode), total_wd, elapsed_wd)
            prow["_sort"] = pv["sales_month"] if pd.notna(pv["sales_month"]) else float("-inf")
            children.append(prow)
        children.sort(key=lambda r: r["_sort"], reverse=True)
        row["children"] = children

        customers.append(row)
        visible_products |= products
        grand_sched += sched or 0

    customers.sort(key=lambda r: r["_sort"], reverse=True)

    visible = d[d["Customer Name"].isin([c["label"] for c in customers])]
    tv = _sum(visible)
    total = _row("Total", tv, grand_sched or None, total_wd, elapsed_wd)
    # Monthly Schedule total in Power BI counts each product once.
    month_sched = sum(tgt[p] for p in visible_products if p in tgt)
    total["Monthly Schedule"] = qty(month_sched) if month_sched else ""
    return customers, total
