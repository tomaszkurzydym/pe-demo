-- Deal-team row-level security, PII masking and tags. Re-run after 02_model.sql (CREATE OR REPLACE drops filters).
CREATE OR REPLACE FUNCTION ${hub_catalog}.governance.portco_access(portco_id STRING)
RETURNS BOOLEAN
COMMENT 'Partners and admins see the whole fund; deal teams see only their PortCos'
RETURN is_member('admins') OR is_member('isar_partners') OR is_account_group_member('isar_partners')
  OR (portco_id IN ('ALPEN', 'MATTERHORN') AND (is_member('isar_deal_team_dach') OR is_account_group_member('isar_deal_team_dach')))
  OR (portco_id IN ('WISLA', 'MAZURY') AND (is_member('isar_deal_team_poland') OR is_account_group_member('isar_deal_team_poland')));
ALTER TABLE ${hub_catalog}.portfolio.fact_pnl_monthly SET ROW FILTER ${hub_catalog}.governance.portco_access ON (portco_id);
ALTER TABLE ${hub_catalog}.portfolio.fact_financials_monthly SET ROW FILTER ${hub_catalog}.governance.portco_access ON (portco_id);
ALTER TABLE ${hub_catalog}.portfolio.fact_operating_kpis SET ROW FILTER ${hub_catalog}.governance.portco_access ON (portco_id);
ALTER TABLE ${hub_catalog}.portfolio.fact_covenant_outlook SET ROW FILTER ${hub_catalog}.governance.portco_access ON (portco_id);
ALTER TABLE ${hub_catalog}.portfolio.silver_gl_local SET ROW FILTER ${hub_catalog}.governance.portco_access ON (portco_id);
CREATE OR REPLACE FUNCTION ${wisla_catalog}.clinical.mask_pii(v STRING)
RETURNS STRING
COMMENT 'Patient identifiers (PESEL, phone, e-mail, surname) visible only to Wisla clinical operations'
RETURN CASE WHEN is_member('wisla_clinical_ops') THEN v ELSE concat(left(v, 1), '*****') END;
ALTER TABLE ${wisla_catalog}.clinical.patients ALTER COLUMN pesel SET MASK ${wisla_catalog}.clinical.mask_pii;
ALTER TABLE ${wisla_catalog}.clinical.patients ALTER COLUMN phone SET MASK ${wisla_catalog}.clinical.mask_pii;
ALTER TABLE ${wisla_catalog}.clinical.patients ALTER COLUMN email SET MASK ${wisla_catalog}.clinical.mask_pii;
ALTER TABLE ${wisla_catalog}.clinical.patients ALTER COLUMN last_name SET MASK ${wisla_catalog}.clinical.mask_pii;
ALTER TABLE ${wisla_catalog}.clinical.patients ALTER COLUMN pesel SET TAGS ('pii' = 'national_id', 'gdpr' = 'special_category');
ALTER TABLE ${wisla_catalog}.clinical.patients ALTER COLUMN email SET TAGS ('pii' = 'email');
ALTER TABLE ${hub_catalog}.portfolio.fact_pnl_monthly SET TAGS ('data_owner' = 'isar_portfolio_analytics', 'certified' = 'true');
ALTER TABLE ${hub_catalog}.portfolio.fact_covenant_outlook SET TAGS ('data_owner' = 'isar_portfolio_analytics', 'shared_with' = 'lenders')
