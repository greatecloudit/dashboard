"""Dashboard calculations: a pandas port of the Power BI measures.

Power BI measure            -> here
Sales/Qty Today/Yesterday   -> billing types F2/S1 on BillingDocumentDate = today / today-1
Sales/Qty This Month        -> F2/S1 in the current calendar month
Qty Rejection This Month    -> S2/G2/CBRE, distribution channel 16/19, current month
Has Month Activity          -> any amount/qty since the 1st of the month or yesterday (row filter)
Monthly Schedule            -> Targets[Total Schedule] for (customer, part); see assign_targets
Target Qty (Daily)          -> schedule / working days in month (Mon-Sat)
Target Qty (Month To Date)  -> schedule x elapsed working days / working days in month

Unlike Power BI, target columns on customer and Total rows are the sum of the
rows shown under them (see customer_table).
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
def assign_targets(targets: pd.DataFrame | None, sales: pd.DataFrame,
                   code_map: dict[str, str] | None = None) -> dict[tuple[str, str], float]:
    """Give each Targets row (customer code, material) to exactly ONE sold
    (customer code, product), so a target is never counted twice.

    Match order: the same customer code; else a code that CustomerCodeMap maps
    to the same primary code (the biggest buyer of the part this month wins).
    Targets for parts not sold in the data window have no row to show.
    (Power BI matched on the part number alone, so a part also bought by e.g. a
    spares warehouse carried the target under both customers.)
    """
    if targets is None or targets.empty:
        return {}
    code_map = code_map or {}
    primary = lambda c: code_map.get(c, c)  # noqa: E731

    sold = (sales.groupby(["Product", "Customer"])["Amount"].sum().reset_index())
    buyers: dict[str, list[tuple[str, float]]] = {}
    for r in sold.itertuples(index=False):
        buyers.setdefault(r.Product, []).append((r.Customer, r.Amount))

    out: dict[tuple[str, str], float] = {}
    cols = ["Customer Code", "Material Code", "Total Schedule"]
    for r in targets[cols].dropna(subset=cols).itertuples(index=False):
        tc, mat, sched = str(r[0]), str(r[1]), float(r[2])
        cands = buyers.get(mat, [])
        exact = [c for c, _ in cands if c == tc]
        if exact:
            cust = exact[0]
        else:
            same = sorted((a, c) for c, a in cands if primary(c) == primary(tc))
            if not same:
                continue
            cust = same[-1][1]
        out[(cust, mat)] = out.get((cust, mat), 0.0) + sched
    return out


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


TARGET_KEYS = ("Target Qty (Daily)", "Monthly Schedule", "Target Qty (Month To Date)")


def product_targets(sched, total_wd: int, elapsed_wd: int) -> dict[str, int] | None:
    """Rounded target numbers for one product row (None = no target)."""
    if sched is None or (isinstance(sched, float) and math.isnan(sched)) or sched == 0:
        return None
    return {
        "Target Qty (Daily)": round(sched / total_wd),
        "Monthly Schedule": round(sched),
        "Target Qty (Month To Date)": round(sched * elapsed_wd / total_wd),
    }


def sum_targets(parts: list[dict[str, int] | None]) -> dict[str, int] | None:
    """Add up the rows' already-rounded targets, so a total always equals the
    sum of the numbers shown above it."""
    parts = [p for p in parts if p]
    if not parts:
        return None
    return {k: sum(p[k] for p in parts) for k in TARGET_KEYS}


def _row(label: str, v, targets: dict[str, int] | None) -> dict:
    row = {
        "label": label,
        "Qty Today": qty(v["qty_today"]),
        "Sales Today": inr_short(v["sales_today"]),
        "Qty Yesterday": qty(v["qty_yest"]),
        "Sales Yesterday": inr_short(v["sales_yest"]),
        "Total Rej (Qty)": qty(v["rej_month"]),
        "Qty Sold This Month": qty(v["qty_month"]),
        "Sales This Month": inr_short(v["sales_month"]),
        "_targets": targets,
    }
    for k in TARGET_KEYS:
        row[k] = qty(targets[k]) if targets else ""
    return row


def customer_table(df: pd.DataFrame, targets: pd.DataFrame | None, today: date,
                   code_map: dict[str, str] | None = None) -> tuple[list[dict], dict]:
    """Customer rows (each with product children) and the total row."""
    total_wd, elapsed_wd = working_days(today)
    tgt = assign_targets(targets, df, code_map)
    d = _prepare(df, today)

    # Targets are added up from the rows actually shown: product rows -> customer
    # row -> Total. (Power BI also counted products with a target but no sales
    # this month, whose rows are hidden, so its totals did not add up.)
    customers = []
    for cust, cdf in d.groupby("Customer Name", dropna=False):
        v = _sum(cdf)
        if not _is_active(v):
            continue

        children = []
        for (pcode, pname), pdf in cdf.groupby(["Product", "Product Name"], dropna=False):
            pv = _sum(pdf)
            if not _is_active(pv):
                continue
            sched = sum(tgt.get((c, pcode), 0.0) for c in pdf["Customer"].unique())
            prow = _row(product_display(pname, pcode), pv,
                        product_targets(sched, total_wd, elapsed_wd))
            prow["_sort"] = pv["sales_month"] if pd.notna(pv["sales_month"]) else float("-inf")
            children.append(prow)
        children.sort(key=lambda r: r["_sort"], reverse=True)

        row = _row(str(cust), v, sum_targets([c["_targets"] for c in children]))
        row["_sort"] = v["sales_month"] if pd.notna(v["sales_month"]) else float("-inf")
        row["children"] = children
        customers.append(row)

    customers.sort(key=lambda r: r["_sort"], reverse=True)

    visible = d[d["Customer Name"].isin([c["label"] for c in customers])]
    total = _row("Total", _sum(visible), sum_targets([c["_targets"] for c in customers]))
    return customers, total
