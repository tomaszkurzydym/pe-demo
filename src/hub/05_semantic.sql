-- Governed metric definitions shared by dashboards, Genie and the Copilot: one definition of EBITDA, leverage and headroom.
CREATE OR REPLACE VIEW ${hub_catalog}.portfolio.portco_financials_metrics
COMMENT 'Isar standard PortCo financial metrics (EUR at monthly average FX; balance sheet at month-end FX)'
WITH METRICS LANGUAGE YAML AS $$
version: 0.1
source: |
  SELECT f.*, max(f.month) OVER (PARTITION BY f.portco_id) latest_month, f.ltm_ebitda_local * fx.eur_per_unit_eom ltm_ebitda_eur_eom, p.country, p.sector, p.deal_lead, p.operating_partner
  FROM ${hub_catalog}.portfolio.fact_pnl_monthly f
  JOIN ${hub_catalog}.reference.dim_portco p USING (portco_id)
  LEFT JOIN ${hub_catalog}.reference.fx_rates fx ON fx.currency = f.currency AND fx.month = f.month WHERE f.revenue_eur IS NOT NULL
dimensions:
  - name: PortCo
    expr: portco_name
  - name: Country
    expr: country
  - name: Sector
    expr: sector
  - name: Deal lead
    expr: deal_lead
  - name: Month
    expr: month
  - name: Year
    expr: year(month)
  - name: Quarter
    expr: concat(year(month), '-Q', quarter(month))
measures:
  - name: Revenue EUR
    expr: SUM(revenue_eur)
  - name: EBITDA EUR
    expr: SUM(ebitda_eur)
  - name: Budget revenue EUR
    expr: SUM(budget_revenue_eur)
  - name: Budget EBITDA EUR
    expr: SUM(budget_ebitda_eur)
  - name: Prior-year EBITDA EUR
    expr: SUM(py_ebitda_eur)
  - name: EBITDA margin
    expr: SUM(ebitda_eur) / SUM(revenue_eur)
  - name: Gross margin
    expr: SUM(gross_profit_eur) / SUM(revenue_eur)
  - name: EBITDA vs budget
    expr: SUM(ebitda_eur) / SUM(budget_ebitda_eur) - 1
  - name: EBITDA growth vs prior year
    expr: SUM(ebitda_eur) / SUM(py_ebitda_eur) - 1
  - name: Capex EUR
    expr: SUM(capex_eur)
  - name: Current net debt EUR
    expr: SUM(net_debt_eur) FILTER (WHERE month = latest_month)
  - name: Current LTM EBITDA EUR
    expr: SUM(ltm_ebitda_eur) FILTER (WHERE month = latest_month)
  - name: Current net leverage
    expr: SUM(net_debt_eur) FILTER (WHERE month = latest_month) / SUM(ltm_ebitda_eur_eom) FILTER (WHERE month = latest_month)
$$;
COMMENT ON TABLE ${hub_catalog}.portfolio.fact_pnl_monthly IS 'One row per PortCo and month: P&L, cash, net debt, capex, budget and prior year, in EUR and local currency. EBITDA = revenue - COGS - personnel - rent - other opex.';
COMMENT ON TABLE ${hub_catalog}.portfolio.fact_covenant_outlook IS 'Quarterly net-leverage covenant tests: kind=Actual from reported numbers, kind=Forecast from ai_forecast. breach=true means projected leverage exceeds the threshold in force on that date.';
COMMENT ON TABLE ${hub_catalog}.reference.vcp_initiatives IS 'Value creation plan (100-day plan and beyond) initiatives per PortCo with target and realised run-rate EBITDA in EUR thousands'
