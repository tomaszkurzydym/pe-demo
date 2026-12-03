-- Runs in the PortCo environment (Env B): turns the PortCos' raw extracts into their own governed tables.
CREATE OR REPLACE TABLE ${alpen_catalog}.finance.gl_monthly COMMENT 'Monthly GL balances, Swiss KMU chart of accounts (CHF)' AS
SELECT account_no::string account_no, account_name, period, amount::decimal(18,2) amount_chf, entity, current_timestamp() loaded_at
FROM read_files('/Volumes/${alpen_catalog}/raw/files/gl_monthly.csv', format => 'csv', header => true, schemaHints => 'account_no string');
CREATE OR REPLACE TABLE ${alpen_catalog}.finance.budget_monthly COMMENT 'Board-approved budget in Isar reporting lines (CHF)' AS
SELECT to_date(month) month, std_account reporting_line, budget_local::decimal(18,2) budget_chf
FROM read_files('/Volumes/${alpen_catalog}/raw/files/budget_monthly.csv', format => 'csv', header => true);
CREATE OR REPLACE TABLE ${alpen_catalog}.ops.shipments_daily COMMENT 'Daily shipments and on-time-in-full by site' AS
SELECT to_date(ship_date) ship_date, site, shipments::int shipments, on_time_in_full::int on_time_in_full,
       late_or_incomplete::int late_or_incomplete, revenue_chf::decimal(18,2) revenue_chf
FROM read_files('/Volumes/${alpen_catalog}/raw/files/shipments_daily.csv', format => 'csv', header => true);
CREATE OR REPLACE TABLE ${alpen_catalog}.ops.kpi_monthly AS
SELECT * EXCEPT (_rescued_data), to_date(month) AS month_date FROM read_files('/Volumes/${alpen_catalog}/raw/files/kpi_monthly.csv', format => 'csv', header => true);
CREATE OR REPLACE TABLE ${alpen_catalog}.procurement.ap_spend_monthly AS
SELECT vendor_name, spend_category, period, invoice_count::int invoice_count, amount::decimal(18,2) amount_chf
FROM read_files('/Volumes/${alpen_catalog}/raw/files/ap_spend_monthly.csv', format => 'csv', header => true);
CREATE OR REPLACE TABLE ${alpen_catalog}.sales.customers AS
SELECT * EXCEPT (_rescued_data) FROM read_files('/Volumes/${alpen_catalog}/raw/files/customers.csv', format => 'csv', header => true);

CREATE OR REPLACE TABLE ${wisla_catalog}.finance.gl_monthly COMMENT 'Monthly GL balances, Polish chart of accounts (PLN)' AS
SELECT account_no::string account_no, account_name, period, amount::decimal(18,2) amount_pln, entity, current_timestamp() loaded_at
FROM read_files('/Volumes/${wisla_catalog}/raw/files/gl_monthly.csv', format => 'csv', header => true, schemaHints => 'account_no string');
CREATE OR REPLACE TABLE ${wisla_catalog}.finance.budget_monthly AS
SELECT to_date(month) month, std_account reporting_line, budget_local::decimal(18,2) budget_pln
FROM read_files('/Volumes/${wisla_catalog}/raw/files/budget_monthly.csv', format => 'csv', header => true);
CREATE OR REPLACE TABLE ${wisla_catalog}.clinical.clinic_kpi_monthly AS
SELECT * EXCEPT (_rescued_data), to_date(month) AS month_date FROM read_files('/Volumes/${wisla_catalog}/raw/files/clinic_kpi_monthly.csv', format => 'csv', header => true);
CREATE OR REPLACE TABLE ${wisla_catalog}.clinical.patients COMMENT 'Patient master (PII: PESEL, phone, email) - masked for non-clinical users' AS
SELECT * EXCEPT (_rescued_data) FROM read_files('/Volumes/${wisla_catalog}/raw/files/patients.csv', format => 'csv', header => true, schemaHints => 'pesel string, phone string');
CREATE OR REPLACE TABLE ${wisla_catalog}.procurement.ap_spend_monthly AS
SELECT vendor_name, spend_category, period, invoice_count::int invoice_count, amount::decimal(18,2) amount_pln
FROM read_files('/Volumes/${wisla_catalog}/raw/files/ap_spend_monthly.csv', format => 'csv', header => true)
