"""MACPL look shared by every dashboard page.

Colours and the chrome (banner, KPI cards, footer) live here so a new
dashboard inherits the house style instead of copying CSS.
"""
from __future__ import annotations

import html

import streamlit as st

NAVY = "#0a1f6e"
ORANGE = "#e8862a"

_CSS = f"""
<style>
  #MainMenu, header[data-testid="stHeader"], footer, .stDeployButton {{ display: none !important; }}
  [data-testid="stSidebarNav"], [data-testid="stSidebarNavItems"],
  [data-testid="stSidebarHeader"], [data-testid="stSidebarCollapseButton"],
  [data-testid="collapsedControl"] {{ display: none !important; }}
  section[data-testid="stSidebar"] {{ display: none !important; }}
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
  .tile {{ background: #fff; border-radius: 8px; padding: 20px 22px; margin-bottom: 14px;
           box-shadow: 0 3px 10px rgba(0,0,0,.12); border-left: 6px solid {ORANGE}; }}
  .tile .n {{ color: {NAVY}; font-weight: 800; font-size: 21px; }}
  .tile .b {{ color: #555; font-size: 15px; margin-top: 4px; }}
</style>
"""

# The sidebar page list is hidden (see the CSS above): it would show every page
# in pages/, including dashboards the signed-in employee may not open. The
# landing page builds the menu from the registry and the employee's permissions.


def apply() -> None:
    """Load the shared stylesheet. Call once, right after set_page_config."""
    st.markdown(_CSS, unsafe_allow_html=True)


def banner(title: str) -> str:
    return f'<div class="banner">{html.escape(title.upper())}</div>'


def cards(pairs: list[tuple[str, str]]) -> str:
    """A row of KPI cards from (label, value) pairs."""
    inner = "".join(
        f'<div class="card"><div class="t">{html.escape(label)}</div>'
        f'<div class="v">{html.escape(value)}</div></div>'
        for label, value in pairs)
    return f'<div class="cards">{inner}</div>'


def footer(text: str) -> None:
    st.markdown(f'<div class="footer">{html.escape(text)}</div>', unsafe_allow_html=True)
