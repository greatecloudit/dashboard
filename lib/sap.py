"""Fetch the SAP S/4HANA Cloud sales register (YY1_SALESREGISTER_CDS, OData V2).

Mirrors the Power BI query fnGetSalesRegister + SalesData, so the numbers match
the old Power BI dashboard.
"""
from __future__ import annotations

import os
import re
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

import pandas as pd
import requests

BASE_URL = os.environ.get("SAP_BASE_URL", "https://my422969-api.s4hana.cloud.sap").rstrip("/")
SERVICE = "/sap/opu/odata/sap/YY1_SALESREGISTER_CDS/YY1_SalesRegister"
PAGE_SIZE = 1000

SELECT = (
    "SoldToParty,SoldToPartyName,Product,ProductDescription,BillingQuantityNoUnit,"
    "BillingQuantityUnit,BASICASSVALUEININR,BillingDocumentDate,Postingdate,"
    "BillingDocument,BillingDocumentType,SalesDocument,AccountingDocument,Plant,"
    "DistributionChannel"
)

RENAME = {
    "SoldToParty": "Customer",
    "SoldToPartyName": "Customer Name",
    "ProductDescription": "Product Name",
    "BillingQuantityNoUnit": "Qty",
    "BillingQuantityUnit": "UOM",
    "BASICASSVALUEININR": "Amount",
    "Postingdate": "PostingDate",
    "BillingDocument": "Billing Document",
    "BillingDocumentType": "Billing Type",
    "SalesDocument": "Sales Document",
    "AccountingDocument": "Journal Entry",
    "DistributionChannel": "Dist Channel",
}

# Excluded in the Power BI report as well.
EXCLUDED_BILLING_DOCS = {"700000124"}

_DATE_RE = re.compile(r"/Date\((-?\d+)")


def _odata_date(value) -> date | None:
    """OData V2 '/Date(1733875200000)/' -> date."""
    if not value:
        return None
    m = _DATE_RE.search(str(value))
    if not m:
        return None
    return datetime.fromtimestamp(int(m.group(1)) / 1000, tz=timezone.utc).date()


def _filter(start: date, end: date) -> str:
    # Postingdate is required by the API: wide buffer for cross-month postings.
    pd_start = start - timedelta(days=10)
    pd_end = end + timedelta(days=10)
    return (
        "SalesOrganization eq '1100'"
        " and SoldToParty ne '2400012'"
        f" and Postingdate ge datetime'{pd_start:%Y-%m-%d}T00:00:00'"
        f" and Postingdate le datetime'{pd_end:%Y-%m-%d}T00:00:00'"
        f" and BillingDocumentDate ge datetime'{start:%Y-%m-%d}T00:00:00'"
        f" and BillingDocumentDate le datetime'{end:%Y-%m-%d}T00:00:00'"
        " and (BillingDocumentType eq 'F2' or BillingDocumentType eq 'S1'"
        " or BillingDocumentType eq 'G2' or BillingDocumentType eq 'CBRE')"
    )


def fetch_sales_register(start: date, end: date) -> pd.DataFrame:
    user = os.environ.get("SAP_USERNAME")
    password = os.environ.get("SAP_PASSWORD")
    if not user or not password:
        raise RuntimeError("SAP_USERNAME / SAP_PASSWORD are not set (see .env).")

    session = requests.Session()
    session.auth = (user, password)
    session.headers["Accept"] = "application/json"

    flt = quote(_filter(start, end), safe="")
    rows: list[dict] = []
    skip = 0
    while True:
        url = (
            f"{BASE_URL}{SERVICE}?$select={SELECT}&$filter={flt}"
            f"&$format=json&$top={PAGE_SIZE}&$skip={skip}"
        )
        resp = session.get(url, timeout=120)
        resp.raise_for_status()
        page = resp.json()["d"]["results"]
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            break
        skip += PAGE_SIZE

    cols = SELECT.split(",")
    df = pd.DataFrame(rows, columns=cols)
    df["BASICASSVALUEININR"] = pd.to_numeric(df["BASICASSVALUEININR"], errors="coerce").fillna(0.0)
    df["BillingQuantityNoUnit"] = pd.to_numeric(df["BillingQuantityNoUnit"], errors="coerce").fillna(0.0)
    df["Postingdate"] = df["Postingdate"].map(_odata_date)
    df["BillingDocumentDate"] = df["BillingDocumentDate"].map(_odata_date)
    for c in ("SoldToParty", "Product", "Plant", "DistributionChannel", "BillingDocument"):
        df[c] = df[c].fillna("").astype(str).str.strip()
    df = df.rename(columns=RENAME)
    return df[~df["Billing Document"].isin(EXCLUDED_BILLING_DOCS)].reset_index(drop=True)
