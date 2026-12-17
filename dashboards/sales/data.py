"""Loading for the sales dashboard: SAP sales register + Targets.xlsx.

The caches live here rather than in the page, so every page and every user in
this container shares one SAP pull instead of each making its own.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from lib import sap

IST = ZoneInfo("Asia/Kolkata")
DATA_DIR = Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parents[2] / "data"))
TARGETS_FILE = DATA_DIR / "Targets.xlsx"
CACHE_MINUTES = int(os.environ.get("CACHE_MINUTES", "15"))
HISTORY_DAYS = 45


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


def load_targets_if_present() -> tuple[pd.DataFrame | None, dict[str, str], str | None]:
    """Targets, code map, and a warning to show the user (None when all is well)."""
    if not TARGETS_FILE.exists():
        return None, {}, f"No targets file at {TARGETS_FILE}; target columns are blank."
    try:
        targets, code_map = load_targets(str(TARGETS_FILE), TARGETS_FILE.stat().st_mtime)
    except Exception as exc:  # noqa: BLE001 - show any spreadsheet problem on the page
        return None, {}, f"Targets.xlsx could not be read, target columns are blank: {exc}"
    return targets, code_map, None
