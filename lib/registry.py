"""The list of dashboards this container serves.

Adding a dashboard is four steps and no deployment change:

1. `dashboards/<slug>/` with the calculations for it.
2. `pages/<n>_<Title>.py` - the screen, starting with
   `user = auth.require_login(registry.get("<slug>"))`.
3. One `Dashboard(...)` line below.
4. The permission added to a role on the portal's role screen.

The permission is enforced by the portal backend, never by the page: a page
cannot let somebody in just because it runs in the same container.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Dashboard:
    slug: str          # url-safe id, also the folder name under dashboards/
    title: str         # shown on the tile and in the page header
    permission: str    # portal permission the employee's role must hold
    page: str          # path of the page file, for st.switch_page
    blurb: str = ""    # one line on the landing tile


DASHBOARDS: list[Dashboard] = [
    Dashboard(
        slug="sales",
        title="Sales Dashboard",
        permission="reports.sales",
        page="pages/1_Sales.py",
        blurb="Daily and month-to-date sales against targets, by customer and product.",
    ),
]


def get(slug: str) -> Dashboard:
    for d in DASHBOARDS:
        if d.slug == slug:
            return d
    raise KeyError(f"No dashboard registered with slug {slug!r}")
