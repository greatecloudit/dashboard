"""Loading for the sales dashboard: SAP sales register + Targets.xlsx.

The caches live here rather than in the page, so every page and every user in
this container shares one SAP pull instead of each making its own.
"""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timedelta
from io import BytesIO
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


# ------------------------------------------------------- updating targets
HISTORY_DIR = DATA_DIR / "history"
META_FILE = DATA_DIR / "targets_meta.json"
REQUIRED_COLUMNS = {"Customer Code", "Material Code", "Total Schedule"}


class TargetsRejected(Exception):
    """The uploaded spreadsheet is not a usable Targets.xlsx."""


def validate_targets(raw: bytes) -> int:
    """Check an uploaded file before it is allowed to replace the live one.

    Returns the number of target rows. Raises TargetsRejected with a message
    meant for the person who uploaded it.
    """
    try:
        sheets = pd.read_excel(BytesIO(raw), sheet_name=None, dtype=str)
    except Exception as exc:  # noqa: BLE001 - any unreadable file
        raise TargetsRejected(f"This file could not be read as an Excel workbook: {exc}")
    if "Sheet1" not in sheets:
        raise TargetsRejected(
            "The workbook has no sheet named 'Sheet1'. Found: "
            + ", ".join(sheets) + ".")
    missing = REQUIRED_COLUMNS - set(sheets["Sheet1"].columns)
    if missing:
        raise TargetsRejected(
            "Sheet1 is missing these columns: " + ", ".join(sorted(missing)) + ".")
    rows = len(sheets["Sheet1"].dropna(how="all"))
    if rows == 0:
        raise TargetsRejected("Sheet1 has no target rows.")
    return rows


def save_targets(raw: bytes, who: str) -> None:
    """Replace Targets.xlsx, keeping the previous file in data/history/.

    Call validate_targets first. The write is atomic: the new file is written
    beside the live one and renamed over it, so a half-written spreadsheet is
    never read by the dashboard.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if TARGETS_FILE.exists():
        HISTORY_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(IST).strftime("%Y%m%d-%H%M%S")
        shutil.copy2(TARGETS_FILE, HISTORY_DIR / f"Targets-{stamp}.xlsx")

    tmp = TARGETS_FILE.with_suffix(".xlsx.incoming")
    tmp.write_bytes(raw)
    os.replace(tmp, TARGETS_FILE)

    META_FILE.write_text(json.dumps({
        "uploaded_at": datetime.now(IST).isoformat(timespec="seconds"),
        "uploaded_by": who,
    }))
    load_targets.clear()


def targets_updated() -> str | None:
    """'17-Dec-2026 05:40 PM by R. Patil', or None if never uploaded here."""
    try:
        meta = json.loads(META_FILE.read_text())
        when = datetime.fromisoformat(meta["uploaded_at"])
    except (OSError, ValueError, KeyError):
        return None
    return f"{when:%d-%b-%Y %I:%M %p} by {meta.get('uploaded_by') or 'unknown'}"
