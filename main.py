"""MACPL dashboards - the entry point of the container.

Every dashboard is a page under pages/, listed in lib/registry.py. This script
decides where an employee lands:

* one dashboard in the registry  -> straight into it, so the URL behaves exactly
  as it did when this container served the sales dashboard alone;
* several                        -> a menu of the ones their role may open.

The menu is built from the registry, never from the pages/ folder, and the
Streamlit sidebar page list is hidden (lib/theme.py): otherwise an employee
would see dashboards they cannot open.
"""
from __future__ import annotations

import streamlit as st

from lib import auth, registry, theme

st.set_page_config(page_title="MACPL Dashboards", layout="wide",
                   initial_sidebar_state="collapsed")
theme.apply()

if len(registry.DASHBOARDS) == 1:
    # No menu worth showing. The page itself checks the login.
    st.switch_page(registry.DASHBOARDS[0].page)

# The landing page has no permission of its own, so it establishes who the
# employee is against the first dashboard's permission and then filters the
# tiles. Once the portal's verify endpoint returns the full permission set
# (stage 2), this becomes a plain session check with no permission at all.
user = auth.require_any_login(registry.DASHBOARDS[0].permission)
allowed = [d for d in registry.DASHBOARDS if user.may_open(d)]

st.markdown(theme.banner("MACPL Dashboards"), unsafe_allow_html=True)
st.write("")

if not allowed:
    st.warning("Your role does not have access to any dashboard yet. "
               "Ask an administrator to add a reports permission to your role.")
    st.stop()

for d in allowed:
    st.markdown(f'<div class="tile"><div class="n">{d.title}</div>'
                f'<div class="b">{d.blurb}</div></div>', unsafe_allow_html=True)
    if st.button(f"Open {d.title}", key=f"open_{d.slug}"):
        st.switch_page(d.page)

st.caption(f"Signed in as {user.full_name} ({user.employee_code})")
