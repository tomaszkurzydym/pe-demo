-- PE standard reporting model. Every PortCo lands in the same shape regardless of source system:
--   Alpen, Wisla  : own Databricks platform, received via Delta Sharing (catalogs ${alpen_catalog}, ${wisla_catalog})
--   Matterhorn    : monthly CSV exports from Abacus ERP + Stripe dropped into the hub landing volume
--   Mazury        : Day-1 acquisition, Excel/PDF only -> extracted by AI onboarding into stg_mazury_*

CREATE OR REPLACE TABLE ${hub_catalog}.portfolio.bronze_matterhorn_gl COMMENT 'Raw Abacus GL exports (CHF)' AS
SELECT Konto::string local_account, Bezeichnung local_account_name, left(Periode::string, 7) period, Saldo_CHF::double amount_local,
       _metadata.file_name source_file, current_timestamp() ingested_at
FROM read_files('/Volumes/${hub_catalog}/landing/files/matterhorn/gl/', format => 'csv', header => true, schemaHints => 'Konto string');

CREATE OR REPLACE TABLE ${hub_catalog}.portfolio.bronze_matterhorn_mrr COMMENT 'Raw Stripe MRR snapshots per customer (CHF)' AS
SELECT customer_id, segment, mrr_chf::double mrr_chf, to_date(left(period::string, 7) || '-01') month, _metadata.file_name source_file
FROM read_files('/Volumes/${hub_catalog}/landing/files/matterhorn/subscriptions/', format => 'csv', header => true);

CREATE OR REPLACE TABLE ${hub_catalog}.portfolio.silver_gl_local COMMENT 'All PortCo GL lines in local currency and local chart of accounts' AS
SELECT 'ALPEN' portco_id, to_date(left(period::string, 7) || '-01') month, account_no local_account, account_name local_account_name, amount_chf::double amount_local, 'Delta Sharing (Databricks)' source FROM ${alpen_catalog}.finance.gl_monthly
UNION ALL SELECT 'WISLA', to_date(left(period::string, 7) || '-01'), account_no, account_name, amount_pln::double, 'Delta Sharing (Databricks)' FROM ${wisla_catalog}.finance.gl_monthly
UNION ALL SELECT 'MATTERHORN', to_date(left(period::string, 7) || '-01'), local_account, local_account_name, amount_local, 'CSV export (Abacus ERP)' FROM ${hub_catalog}.portfolio.bronze_matterhorn_gl
UNION ALL SELECT portco_id, month, local_account, local_account_name, amount_local, 'AI onboarding (Excel data room)' FROM ${hub_catalog}.portfolio.stg_mazury_gl;

CREATE OR REPLACE VIEW ${hub_catalog}.portfolio.map_chart_of_accounts COMMENT 'Local -> Isar standard chart of accounts (approved + AI-proposed and approved)' AS
SELECT portco_id, local_account, local_account_name, std_account, confidence, method, status, approved_by FROM ${hub_catalog}.reference.coa_mapping_approved
UNION ALL
SELECT portco_id, local_account, local_account_name, std_account, confidence, method, status, approved_by FROM ${hub_catalog}.ai.coa_mapping_proposed WHERE status IN ('APPROVED', 'AUTO_APPROVED');

CREATE OR REPLACE TABLE ${hub_catalog}.portfolio.fact_financials_monthly COMMENT 'PortCo financials by Isar standard account: actual, budget, prior year; local currency and EUR' AS
WITH act AS (
  SELECT g.portco_id, g.month, m.std_account, sum(g.amount_local) actual_local
  FROM ${hub_catalog}.portfolio.silver_gl_local g
  JOIN ${hub_catalog}.portfolio.map_chart_of_accounts m ON m.portco_id = g.portco_id AND m.local_account = g.local_account
  GROUP BY ALL),
bud AS (
  SELECT 'ALPEN' portco_id, month, reporting_line std_account, budget_chf::double budget_local FROM ${alpen_catalog}.finance.budget_monthly
  UNION ALL SELECT 'WISLA', month, reporting_line, budget_pln::double FROM ${wisla_catalog}.finance.budget_monthly
  UNION ALL SELECT 'MATTERHORN', to_date(month), std_account, budget_local::double
    FROM read_files('/Volumes/${hub_catalog}/landing/files/matterhorn/budget/', format => 'csv', header => true)
  UNION ALL SELECT b.portco_id, b.month, m.std_account, sum(b.budget_local) FROM ${hub_catalog}.portfolio.stg_mazury_budget b
    JOIN ${hub_catalog}.portfolio.map_chart_of_accounts m ON m.portco_id = b.portco_id AND m.local_account = b.local_account
    WHERE m.std_account != 'NONE' GROUP BY ALL),
base AS (
  SELECT coalesce(a.portco_id, b.portco_id) portco_id, coalesce(a.month, b.month) month, coalesce(a.std_account, b.std_account) std_account,
         a.actual_local, b.budget_local
  FROM act a FULL OUTER JOIN bud b ON a.portco_id = b.portco_id AND a.month = b.month AND a.std_account = b.std_account)
SELECT b.portco_id, p.name portco_name, p.currency, b.month, b.std_account, c.std_account_name, c.statement, c.ebitda_sign,
       b.actual_local, b.budget_local, py.actual_local py_actual_local,
       CASE WHEN c.statement = 'BS' THEN fx.eur_per_unit_eom ELSE fx.eur_per_unit_avg END fx_to_eur,
       b.actual_local * CASE WHEN c.statement = 'BS' THEN fx.eur_per_unit_eom ELSE fx.eur_per_unit_avg END actual_eur,
       b.budget_local * fx.eur_per_unit_avg budget_eur,
       py.actual_local * CASE WHEN c.statement = 'BS' THEN fx.eur_per_unit_eom ELSE fx.eur_per_unit_avg END py_actual_eur_at_cy_fx
FROM base b
JOIN ${hub_catalog}.reference.dim_portco p ON p.portco_id = b.portco_id
JOIN ${hub_catalog}.reference.std_coa c ON c.std_account = b.std_account
LEFT JOIN ${hub_catalog}.reference.fx_rates fx ON fx.currency = p.currency AND fx.month = b.month
LEFT JOIN base py ON py.portco_id = b.portco_id AND py.std_account = b.std_account AND py.month = add_months(b.month, -12);

CREATE OR REPLACE TABLE ${hub_catalog}.portfolio.fact_pnl_monthly COMMENT 'One row per PortCo and month: P&L, cash, net debt, capex, budget and prior year, in EUR and local currency' AS
WITH w AS (
  SELECT portco_id, portco_name, currency, month,
    sum(CASE WHEN std_account = 'REV' THEN actual_local END) revenue_local,
    sum(CASE WHEN ebitda_sign <> 0 THEN actual_local * ebitda_sign END) ebitda_local,
    sum(CASE WHEN std_account = 'FIN' THEN actual_local END) interest_local,
    sum(CASE WHEN std_account = 'DEBT' THEN actual_local END) - coalesce(sum(CASE WHEN std_account = 'CASH' THEN actual_local END), 0) net_debt_local,
    sum(CASE WHEN std_account = 'REV' THEN actual_eur END) revenue_eur,
    sum(CASE WHEN std_account = 'COGS' THEN actual_eur END) cogs_eur,
    sum(CASE WHEN std_account = 'PERS' THEN actual_eur END) personnel_eur,
    sum(CASE WHEN std_account IN ('RENT', 'SGA') THEN actual_eur END) other_opex_eur,
    sum(CASE WHEN ebitda_sign <> 0 THEN actual_eur * ebitda_sign END) ebitda_eur,
    sum(CASE WHEN std_account = 'CAPEX' THEN actual_eur END) capex_eur,
    sum(CASE WHEN std_account = 'CASH' THEN actual_eur END) cash_eur,
    sum(CASE WHEN std_account = 'DEBT' THEN actual_eur END) debt_eur,
    sum(CASE WHEN std_account = 'REV' THEN budget_eur END) budget_revenue_eur,
    sum(CASE WHEN ebitda_sign <> 0 THEN budget_eur * ebitda_sign END) budget_ebitda_eur,
    sum(CASE WHEN std_account = 'REV' THEN py_actual_eur_at_cy_fx END) py_revenue_eur,
    sum(CASE WHEN ebitda_sign <> 0 THEN py_actual_eur_at_cy_fx * ebitda_sign END) py_ebitda_eur
  FROM ${hub_catalog}.portfolio.fact_financials_monthly GROUP BY ALL)
SELECT *, revenue_eur - cogs_eur gross_profit_eur, (revenue_eur - cogs_eur) / revenue_eur gross_margin, ebitda_eur / revenue_eur ebitda_margin,
       debt_eur - coalesce(cash_eur, 0) net_debt_eur,
       sum(revenue_eur) OVER (PARTITION BY portco_id ORDER BY month ROWS 11 PRECEDING) ltm_revenue_eur,
       sum(ebitda_eur) OVER (PARTITION BY portco_id ORDER BY month ROWS 11 PRECEDING) ltm_ebitda_eur,
       sum(ebitda_local) OVER (PARTITION BY portco_id ORDER BY month ROWS 11 PRECEDING) ltm_ebitda_local,
       sum(interest_local) OVER (PARTITION BY portco_id ORDER BY month ROWS 11 PRECEDING) ltm_interest_local,
       count(*) OVER (PARTITION BY portco_id ORDER BY month ROWS 11 PRECEDING) ltm_months
FROM w WHERE revenue_eur IS NOT NULL OR budget_revenue_eur IS NOT NULL;

CREATE OR REPLACE TABLE ${hub_catalog}.portfolio.fact_operating_kpis COMMENT 'Sector KPIs per PortCo and month (long format)' AS
WITH mrr AS (
  SELECT month, sum(mrr_chf) mrr, count_if(mrr_chf > 0) customers,
         sum(CASE WHEN segment = 'SMB' THEN mrr_chf END) smb_mrr FROM ${hub_catalog}.portfolio.bronze_matterhorn_mrr GROUP BY month),
nrr AS (
  SELECT add_months(p.month, 12) month, sum(c.mrr_chf) / sum(p.mrr_chf) nrr,
         sum(CASE WHEN p.segment = 'SMB' THEN c.mrr_chf END) / sum(CASE WHEN p.segment = 'SMB' THEN p.mrr_chf END) nrr_smb,
         count_if(p.mrr_chf > 0 AND coalesce(c.mrr_chf, 0) = 0) / count_if(p.mrr_chf > 0) logo_churn_ltm
  FROM ${hub_catalog}.portfolio.bronze_matterhorn_mrr p
  LEFT JOIN ${hub_catalog}.portfolio.bronze_matterhorn_mrr c ON c.customer_id = p.customer_id AND c.month = add_months(p.month, 12)
  WHERE p.mrr_chf > 0 GROUP BY 1)
SELECT 'ALPEN' portco_id, month_date month, kpi, value, unit FROM (
  SELECT month_date, stack(5, 'Shipments', shipments::double, 'count', 'On-time-in-full', on_time_in_full_pct::double / 100, 'pct',
    'Cost per shipment (CHF)', cost_per_shipment_chf::double, 'CHF', 'Warehouse utilisation', warehouse_utilisation_pct::double / 100, 'pct',
    'Fleet km (k)', fleet_km_k::double, 'count') AS (kpi, value, unit) FROM ${alpen_catalog}.ops.kpi_monthly)
UNION ALL SELECT 'WISLA', month_date, kpi, value, unit FROM (
  SELECT month_date, stack(7, 'Clinics', clinics::double, 'count', 'Dental chairs', dental_chairs::double, 'count', 'Dentist FTE', dentist_fte::double, 'count',
    'Patient visits', patient_visits::double, 'count', 'New patients', new_patients::double, 'count',
    'Revenue per chair (PLN)', revenue_per_chair_pln::double, 'PLN', 'Chair utilisation', chair_utilisation_pct::double / 100, 'pct') AS (kpi, value, unit)
  FROM ${wisla_catalog}.clinical.clinic_kpi_monthly)
UNION ALL SELECT 'MATTERHORN', m.month, kpi, value, unit FROM (
  SELECT mrr.month, stack(6, 'ARR (CHF)', mrr * 12, 'CHF', 'Paying customers', customers::double, 'count', 'SMB share of ARR', smb_mrr / mrr, 'pct',
    'Net revenue retention', nrr, 'pct', 'NRR - SMB segment', nrr_smb, 'pct', 'Logo churn (LTM)', logo_churn_ltm, 'pct') AS (kpi, value, unit)
  FROM mrr LEFT JOIN nrr ON nrr.month = mrr.month) m WHERE value IS NOT NULL
UNION ALL SELECT portco_id, month, kpi, value, unit FROM ${hub_catalog}.portfolio.stg_mazury_kpis;

CREATE OR REPLACE TABLE ${hub_catalog}.portfolio.fact_covenant_tests COMMENT 'Quarterly covenant tests from reported actuals (local currency, as defined in the facility agreements)' AS
SELECT f.portco_id, f.portco_name, f.month test_month, last_day(f.month) test_date, c.covenant, c.metric, c.direction, c.threshold::double threshold,
       f.ltm_ebitda_local, f.net_debt_local, f.ltm_interest_local,
       CASE c.metric WHEN 'net_leverage' THEN f.net_debt_local / f.ltm_ebitda_local ELSE f.ltm_ebitda_local / f.ltm_interest_local END actual,
       CASE c.direction WHEN 'max' THEN 1 - (CASE c.metric WHEN 'net_leverage' THEN f.net_debt_local / f.ltm_ebitda_local ELSE f.ltm_ebitda_local / f.ltm_interest_local END) / c.threshold
                        ELSE (CASE c.metric WHEN 'net_leverage' THEN f.net_debt_local / f.ltm_ebitda_local ELSE f.ltm_ebitda_local / f.ltm_interest_local END) / c.threshold - 1 END headroom_pct
FROM ${hub_catalog}.portfolio.fact_pnl_monthly f
JOIN ${hub_catalog}.reference.covenants c ON c.portco_id = f.portco_id AND last_day(f.month) BETWEEN c.effective_from AND c.effective_to
WHERE month(f.month) IN (3, 6, 9, 12) AND f.ltm_months = 12 AND f.revenue_eur IS NOT NULL;

CREATE OR REPLACE TABLE ${hub_catalog}.portfolio.fact_vendor_spend COMMENT 'Accounts-payable spend by vendor across the portfolio (EUR), input to procurement synergies' AS
WITH s AS (
  SELECT 'ALPEN' portco_id, vendor_name, spend_category, to_date(left(period::string, 7) || '-01') month, invoice_count, amount_chf::double amount_local FROM ${alpen_catalog}.procurement.ap_spend_monthly
  UNION ALL SELECT 'WISLA', vendor_name, spend_category, to_date(left(period::string, 7) || '-01'), invoice_count, amount_pln::double FROM ${wisla_catalog}.procurement.ap_spend_monthly
  UNION ALL SELECT 'MATTERHORN', vendor_name, spend_category, to_date(left(period::string, 7) || '-01'), invoice_count::int, amount::double
    FROM read_files('/Volumes/${hub_catalog}/landing/files/matterhorn/ap/', format => 'csv', header => true)
  UNION ALL SELECT portco_id, vendor_name, spend_category, month, invoice_count, amount_local FROM ${hub_catalog}.portfolio.stg_mazury_vendor_ltm)
SELECT s.*, s.amount_local * fx.eur_per_unit_avg amount_eur FROM s
JOIN ${hub_catalog}.reference.dim_portco p ON p.portco_id = s.portco_id
JOIN ${hub_catalog}.reference.fx_rates fx ON fx.currency = p.currency AND fx.month = s.month
