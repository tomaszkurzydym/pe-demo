# Cosmos OS by Cosmos Thrace - PE portfolio intelligence for Isar Capital Partners, on Databricks

Live demo of the vision in [Supercharging private equity portfolio returns](https://www.databricks.com/blog/supercharging-private-equity-portfolio-returns):
a Munich PE firm (Isar Capital Partners, Fund III, EUR 850m) gets one governed view of four PortCos in Switzerland and Poland
that report through very different channels. All data is synthetic and deterministic (seed in `datagen/model.py`).

| PortCo | Country / ccy | Reporting channel | Planted storyline |
|---|---|---|---|
| Alpen Logistik AG | CH / CHF | Delta Sharing from its own Databricks | Logistics efficiency, shared procurement |
| Wisla Dental Group | PL / PLN | Delta Sharing from its own Databricks (patient PII) | Buy-and-build leverage: forecast covenant breach after Q1 2027 step-down |
| Matterhorn Software AG | CH / CHF | CSV exports (Abacus ERP, Stripe) | SMB churn, falling NRR |
| Mazury Foods S.A. | PL / PLN | Excel + PDF data room (acquired 31 Oct 2026) | Day-1 AI onboarding, cocoa margin recovery |

## What is deployed (Env A = PE hub)
- **Portfolio Command Center** AI/BI dashboard: fund overview (NAV, TVPI, DPI, IRR), monitoring (actual vs budget vs PY, covenant headroom, data freshness), PortCo deep dive, value creation plan, synergies.
- **Ask the portfolio** Genie space on the governed metric view `portfolio.portco_financials_metrics`.
- **pe-portfolio-portal** Databricks App: PortCo CFO reporting portal (upload, AI-mapping review, validation checks, sign-off) and the Portfolio Copilot for partners (Genie numbers + board-pack citations).
- **AI functions**: `ai_parse_document` on board packs, `ai_query` chart-of-accounts mapping and vendor entity resolution, `ai_forecast` covenant early warning.
- **Governance**: deal-team row filters (`isar_deal_team_dach`, `isar_deal_team_poland`, `isar_partners`), PESEL/contact masking for Wisla patients, tags, lineage in Unity Catalog.
- **Jobs**: `PE demo - Full rebuild`, `PE demo - Refresh portfolio model`, `PE demo - Day-1 onboarding (Mazury)`.

Pending a second (paid) environment: PortCo-side workspace with Databricks-to-Databricks Delta Sharing, open sharing of the covenant pack to a lender, and the Clean Room. Databricks Free Edition does not support Clean Rooms or external sharing; until then the PortCo catalogs `alpen_logistik` and `wisla_dental` live in the hub workspace.

## Deploy
Requires the Databricks CLI with a profile (`hub`) for a service principal or user with workspace admin rights, and Python 3.11+ with `databricks-sdk pandas openpyxl reportlab`.
```bash
python3 datagen/generate.py
for f in src/setup/hub_catalog.sql src/setup/portco_catalogs.sql; do python3 scripts/run_sql.py --profile hub $f; done
scripts/upload_data.sh hub
python3 scripts/run_sql.py --profile hub src/portco/load_portco_tables.sql
python3 scripts/deploy_jobs.py --profile hub          # syncs src/ to /Workspace/Shared/pe-demo and creates jobs
python3 scripts/reset_demo.py --profile hub --full    # full rebuild + Day-1 onboarding
python3 scripts/deploy_dashboards.py --profile hub
python3 src/genie/deploy_genie.py --profile hub
python3 scripts/deploy_app.py --profile hub
```
The portal's "Signed in as" and Workspace selectors are a demo persona switcher; a production portal would derive the PortCo and role from the signed-in user (`X-Forwarded-Email`) and Unity Catalog groups.

Presenter access: Unity Catalog grants need account-level principals, so grant the presenter's user directly (`GRANT USE CATALOG, USE SCHEMA, SELECT ON CATALOG isar_hub TO \`<email>\``, likewise for the PortCo catalogs) and add them to the `isar_partners` workspace group so row filters show all PortCos.

Before every demo run: `python3 scripts/reset_demo.py --profile hub` (Mazury mappings back to review, sign-offs cleared).

## 25-minute demo flow
1. **The problem (2 min)** - four PortCos, three countries, three currencies, four reporting channels; today this is a monthly Excel chase.
2. **Fund overview (4 min)** - dashboard page 1: NAV, TVPI/DPI/IRR, value bridge. Every number is EUR-normalised with month-end/average FX.
3. **Early warning (4 min)** - Monitoring page: Wisla's net leverage 5.5x vs 5.75x today, `ai_forecast` shows a breach once the covenant steps down to 5.25x in March 2027. Matterhorn behind budget on churn.
4. **Day-1 onboarding (5 min, CFO audience)** - App as Mazury's CFO: upload the Polish Excel pack, AI maps Polish account names to the Isar chart of accounts, CFO approves the 8 low-confidence lines, validation checks, sign-off. Mazury appears on the dashboard.
5. **Ask the portfolio (3 min)** - Genie: "Which covenants are forecast to breach in the next 12 months?"
6. **Copilot (3 min)** - App: "Why is Wisla's covenant headroom shrinking and what does management say about it?" - numbers plus board-pack citations and recommended actions.
7. **Value creation and synergies (2 min)** - VCP tracker; AI vendor resolution finds DHL, AWS, Adecco, Allianz, Microsoft across PortCos (~EUR 3.5m indicative savings).
8. **Governance and sharing (2 min)** - deal-team row filters, masked PESEL, lineage from dashboard tile to PortCo source; Delta Sharing / Clean Room once Env B exists.
