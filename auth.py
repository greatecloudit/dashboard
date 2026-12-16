"""Portal login check inside the dashboard (second layer).

nginx already refuses every request under /sales-dashboard/ without a valid
dashboard session (auth_request -> portal backend). This module checks again,
inside the app, on every script run, so the dashboard is safe even if it is
ever reached without going through nginx:

1. Signature + claims: the HttpOnly cookie must be a JWT signed with the
   portal's EMPLOYEE key (RS256), audience "sales-dashboard", type
   "sales_dashboard", not expired.
2. Live check: the portal backend confirms the portal session was not logged
   out, the account is active and still holds reports.sales.

Any failure, including the backend being unreachable, refuses access.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import jwt
import requests
import streamlit as st

COOKIE_NAME = "macpl_sales_dashboard"
AUDIENCE = "sales-dashboard"
TOKEN_TYPE = "sales_dashboard"
PUBLIC_KEY_FILE = Path(os.environ.get("PORTAL_PUBLIC_KEY_FILE", "/app/keys/employee_public.pem"))
VERIFY_URL = os.environ.get("PORTAL_VERIFY_URL",
                            "http://backend:8095/api/v1/sales-dashboard/verify")
PORTAL_PAGE = os.environ.get("PORTAL_DASHBOARD_PAGE", "/reports/sales-dashboard")


class AccessDenied(Exception):
    pass


@dataclass
class User:
    employee_code: str
    full_name: str


@st.cache_resource
def _public_key() -> str:
    return PUBLIC_KEY_FILE.read_text()


def check(token: str | None) -> User:
    """Raise AccessDenied unless `token` is a valid, live dashboard session."""
    if not token:
        raise AccessDenied("Please open the Sales Dashboard from the MACPL portal.")
    try:
        key = _public_key()
    except OSError:
        raise AccessDenied("Dashboard is not configured: portal public key missing.")
    try:
        claims = jwt.decode(token, key, algorithms=["RS256"], audience=AUDIENCE,
                            options={"require": ["exp", "sub", "aud"]})
    except jwt.ExpiredSignatureError:
        raise AccessDenied("Your session has expired.")
    except jwt.PyJWTError:
        raise AccessDenied("Your session is not valid.")
    if claims.get("type") != TOKEN_TYPE or not claims.get("parent_jti"):
        raise AccessDenied("Your session is not valid.")

    try:
        resp = requests.get(VERIFY_URL, cookies={COOKIE_NAME: token}, timeout=5)
    except requests.RequestException:
        raise AccessDenied("The portal could not be reached to confirm your session.")
    if resp.status_code == 403:
        raise AccessDenied("Your role does not have access to the Sales Dashboard.")
    if resp.status_code != 200:
        raise AccessDenied("Your session has ended.")
    data = resp.json()
    return User(data.get("employee_code", ""), data.get("full_name", ""))


def require_login() -> User:
    """Return the signed-in employee, or show a sign-in message and stop."""
    try:
        return check(st.context.cookies.get(COOKIE_NAME))
    except AccessDenied as exc:
        st.markdown(
            f"""<div style="max-width:560px;margin:80px auto;padding:32px;background:#fff;
                 border-radius:8px;box-shadow:0 3px 10px rgba(0,0,0,.12);text-align:center;
                 font-family:'Segoe UI',Arial,sans-serif">
                 <div style="font-size:20px;font-weight:700;color:#0a1f6e;margin-bottom:10px">
                   MACPL Sales Dashboard</div>
                 <div style="color:#444;margin-bottom:18px">{exc}</div>
                 <a href="{PORTAL_PAGE}" target="_top"
                    style="background:#0a1f6e;color:#fff;padding:9px 18px;border-radius:6px;
                    text-decoration:none;font-weight:600">Sign in to the MACPL portal</a>
               </div>""",
            unsafe_allow_html=True)
        st.stop()
