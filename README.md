# MACPL Dashboards

Streamlit container that serves the MACPL internal dashboards, run next to the
vendor portal. It started as the replacement for the "Sales Data" Power BI
report and is now a host for several dashboards.

Desktop only, by design: these are office reports, not phone screens.

## Layout

```
main.py                     entry point: routes to a dashboard or shows the menu
pages/
  1_Sales.py                one file per dashboard - the screen
dashboards/
  sales/metrics.py          calculations for that dashboard only
  sales/data.py             its loading + caches
lib/
  registry.py               the list of dashboards (slug, title, permission)
  auth.py                   portal login check - ONE copy, used by every page
  sap.py                    shared SAP client
  theme.py                  shared MACPL styling
```

One container, one nginx route, one cookie, one copy of the auth code. A
dashboard owns only its page file and its folder under `dashboards/`.

## Adding a dashboard

1. `dashboards/<slug>/` - the calculations and loading for it.
2. `pages/<n>_<Title>.py` - the screen. Start it with:
   ```python
   DASHBOARD = registry.get("<slug>")
   st.set_page_config(...); theme.apply()
   user = auth.require_login(DASHBOARD)
   ```
3. One `Dashboard(...)` line in [lib/registry.py](lib/registry.py).
4. Add the permission to a role on the portal's role screen.

No new container, no nginx change, no portal deploy. Put a dashboard in its own
container only if it needs a conflicting Python package, or its query is heavy
enough to make other users wait.

## Data sources

| What | Where | Notes |
|---|---|---|
| Sales | SAP `YY1_SALESREGISTER_CDS` on `my422969` ([lib/sap.py](lib/sap.py)) | Last 45 days, sales org 1100, billing types F2/S1 (sales), G2/CBRE (rejections). Cached 15 min, shared by every page. |
| Targets | `data/Targets.xlsx` (sheets `Sheet1`, `CustomerCodeMap`) | Same file as the Power BI SharePoint `Sales Target/Targets.xlsx`. Uploaded from the **portal** (Reports > Sales Dashboard > Targets file, needs `reports.sales.targets`), which writes this folder; the dashboard only reads it and picks up a new file on the next load. The previous file is kept in `data/history/`. |

The calculations in [dashboards/sales/metrics.py](dashboards/sales/metrics.py)
are a port of the Power BI measures (see the docstring there).

## Run on the MACPL server

1. The vendor portal stack must be running (it creates the `macpl_app_net` network).
2. Create `.env` next to `docker-compose.yml` (never committed):
   ```
   SAP_USERNAME=...
   SAP_PASSWORD=...
   ```
3. Put the current `Targets.xlsx` in `data/`.
4. Copy the portal's employee **public** key (never the private one):
   ```sh
   mkdir -p keys
   cp ../deployment/macpl-vendor-portal-backend/keys/employee_public.pem keys/
   ```
   Copy it again whenever the portal's keys are rotated.
5. Start it:
   ```sh
   docker compose up -d --build
   ```

## Access

Open it from the portal: **https://vendor.macpl.com/reports/sales-dashboard**
(Reports -> Sales Dashboard). It needs a portal login whose role has the
`reports.sales` permission (super admins always have it).

Two independent checks, both against the portal's login:

1. **nginx** (portal frontend `nginx.conf`, `auth_request`) asks the portal
   backend about every request to this container.
2. **The app** ([lib/auth.py](lib/auth.py)) verifies the token's signature with
   the portal's public key and asks the backend again on every page run, naming
   the permission that page requires.

The session is an HttpOnly cookie issued by the portal backend; it ends with the
portal session (logout, expiry), and removing the permission or deactivating the
employee takes effect on the next request. The container publishes no port:
nginx is the only way in.

The permission is enforced by the portal backend, never by the page. A page
cannot grant itself access just because it runs in the same container.

Settings in `docker-compose.yml`: `CACHE_MINUTES` (how often SAP is re-read) and
`AUTO_RELOAD_MINUTES` (page reloads itself, for a TV screen; `0` turns it off).

## Still to do (stages 2-4)

The dashboard side is generic now. The portal side is not yet: the audience,
token type, cookie name, cookie path and the `reports.sales` permission are
still hardcoded in the portal backend, and the verify endpoint ignores the
`?permission=` the app now sends. Until that is generalised:

* every dashboard effectively rides on the sales session cookie, and
* the landing menu cannot list other dashboards, because the verify response
  does not return the employee's permission set.

With one dashboard registered, `main.py` goes straight to it, so none of this is
visible yet.
