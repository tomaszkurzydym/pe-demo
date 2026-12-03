CREATE CATALOG IF NOT EXISTS ${hub_catalog} COMMENT 'Isar Capital Partners - portfolio intelligence hub (synthetic demo)';
CREATE SCHEMA IF NOT EXISTS ${hub_catalog}.landing COMMENT 'Files received from PortCos (CSV exports, Excel, PDF board packs)';
CREATE VOLUME IF NOT EXISTS ${hub_catalog}.landing.files;
CREATE SCHEMA IF NOT EXISTS ${hub_catalog}.reference COMMENT 'Fund, deal, covenant and value-creation reference data owned by the PE firm';
CREATE SCHEMA IF NOT EXISTS ${hub_catalog}.portfolio COMMENT 'PE standard reporting model (bronze/silver/gold, built by the hub pipeline)';
CREATE SCHEMA IF NOT EXISTS ${hub_catalog}.ai COMMENT 'AI enrichment: document parsing, COA mapping, forecasts, board-pack chunks';
CREATE SCHEMA IF NOT EXISTS ${hub_catalog}.governance COMMENT 'Access policies, row filters and column masks'
