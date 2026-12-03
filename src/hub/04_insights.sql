-- AI-derived insights: vendor entity resolution -> procurement synergies, forecasts -> covenant early warning.

CREATE OR REPLACE TABLE ${hub_catalog}.ai.vendor_master COMMENT 'AI entity resolution of PortCo vendor names to parent vendor groups' AS
WITH v AS (SELECT DISTINCT vendor_name, spend_category FROM ${hub_catalog}.portfolio.fact_vendor_spend),
r AS (
  SELECT vendor_name, spend_category, parse_json(ai_query('${llm_endpoint}', concat(
    'Identify the ultimate parent company group of this supplier, as a short brand name (e.g. "Microsoft", "DHL Group", "Allianz", "Adecco Group", "SAP", "Amazon Web Services", "Swisscom", "Smurfit Westrock", "Shell", "Orlen", "Raben", "Planzer", "Henry Schein", "Dentsply Sirona", "Orange", "Barry Callebaut", "KSC", "Salesforce", "Lux-Dent"). ',
    'Local subsidiaries and divisions (e.g. DHL Freight, DHL Parcel, Deutsche Post) map to the group. Supplier: ', vendor_name, ' (category: ', spend_category, ')'),
    responseFormat => 'STRUCT<v:STRUCT<vendor_group:STRING, confidence:DOUBLE>>')) j FROM v)
SELECT vendor_name, spend_category, j:vendor_group::string vendor_group, j:confidence::double confidence FROM r;

CREATE OR REPLACE TABLE ${hub_catalog}.portfolio.fact_procurement_synergies COMMENT 'LTM spend by vendor group shared by two or more PortCos, with an indicative 6% group-purchasing saving' AS
WITH ltm AS (
  SELECT s.portco_id, m.vendor_group, s.spend_category, sum(s.amount_eur) ltm_spend_eur, sum(s.invoice_count) invoices
  FROM ${hub_catalog}.portfolio.fact_vendor_spend s JOIN ${hub_catalog}.ai.vendor_master m USING (vendor_name, spend_category)
  WHERE s.month > add_months((SELECT max(month) FROM ${hub_catalog}.portfolio.fact_vendor_spend), -12)
  GROUP BY ALL),
g AS (SELECT vendor_group, count(DISTINCT portco_id) portcos, sum(ltm_spend_eur) group_spend FROM ltm GROUP BY ALL)
SELECT l.*, g.portcos portcos_using_vendor, g.group_spend group_ltm_spend_eur,
       CASE WHEN g.portcos >= 2 THEN l.ltm_spend_eur * 0.06 ELSE 0 END indicative_saving_eur
FROM ltm l JOIN g USING (vendor_group);

CREATE OR REPLACE TABLE ${hub_catalog}.ai.forecast_monthly COMMENT 'ai_forecast of monthly EBITDA and net debt (local currency) per PortCo to Dec 2027' AS
SELECT * FROM ai_forecast(
  TABLE(SELECT portco_id, month, ebitda_local, net_debt_local FROM ${hub_catalog}.portfolio.fact_pnl_monthly
        WHERE revenue_eur IS NOT NULL AND month >= '2024-01-01'),
  horizon => '2027-12-01', time_col => 'month', value_col => array('ebitda_local', 'net_debt_local'), group_col => 'portco_id');

CREATE OR REPLACE TABLE ${hub_catalog}.portfolio.fact_covenant_outlook COMMENT 'Actual and forecast quarterly net-leverage covenant tests, including scheduled step-downs' AS
WITH series AS (
  SELECT portco_id, month, ebitda_local, net_debt_local, 'Actual' kind FROM ${hub_catalog}.portfolio.fact_pnl_monthly WHERE revenue_eur IS NOT NULL
  UNION ALL
  SELECT portco_id, month, ebitda_local_forecast, net_debt_local_forecast, 'Forecast' FROM ${hub_catalog}.ai.forecast_monthly
  WHERE month > (SELECT max(month) FROM ${hub_catalog}.portfolio.fact_pnl_monthly WHERE revenue_eur IS NOT NULL)),
ltm AS (
  SELECT *, sum(ebitda_local) OVER (PARTITION BY portco_id ORDER BY month ROWS 11 PRECEDING) ltm_ebitda_local,
         count(*) OVER (PARTITION BY portco_id ORDER BY month ROWS 11 PRECEDING) n FROM series)
SELECT l.portco_id, p.name portco_name, last_day(l.month) test_date, l.kind, l.net_debt_local / l.ltm_ebitda_local net_leverage,
       c.threshold::double threshold, 1 - (l.net_debt_local / l.ltm_ebitda_local) / c.threshold headroom_pct,
       (l.net_debt_local / l.ltm_ebitda_local) > c.threshold breach
FROM ltm l
JOIN ${hub_catalog}.reference.dim_portco p ON p.portco_id = l.portco_id
JOIN ${hub_catalog}.reference.covenants c ON c.portco_id = l.portco_id AND c.metric = 'net_leverage' AND last_day(l.month) BETWEEN c.effective_from AND c.effective_to
WHERE month(l.month) IN (3, 6, 9, 12) AND l.n = 12
