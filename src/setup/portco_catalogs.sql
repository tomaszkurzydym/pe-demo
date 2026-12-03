-- PortCo environment (Env B). On a single-workspace setup these catalogs live next to the hub.
CREATE CATALOG IF NOT EXISTS ${alpen_catalog} COMMENT 'Alpen Logistik AG - PortCo data platform (synthetic)';
CREATE SCHEMA IF NOT EXISTS ${alpen_catalog}.raw;
CREATE VOLUME IF NOT EXISTS ${alpen_catalog}.raw.files;
CREATE SCHEMA IF NOT EXISTS ${alpen_catalog}.finance;
CREATE SCHEMA IF NOT EXISTS ${alpen_catalog}.ops;
CREATE SCHEMA IF NOT EXISTS ${alpen_catalog}.procurement;
CREATE SCHEMA IF NOT EXISTS ${alpen_catalog}.sales;
CREATE CATALOG IF NOT EXISTS ${wisla_catalog} COMMENT 'Wisla Dental Group - PortCo data platform (synthetic)';
CREATE SCHEMA IF NOT EXISTS ${wisla_catalog}.raw;
CREATE VOLUME IF NOT EXISTS ${wisla_catalog}.raw.files;
CREATE SCHEMA IF NOT EXISTS ${wisla_catalog}.finance;
CREATE SCHEMA IF NOT EXISTS ${wisla_catalog}.clinical;
CREATE SCHEMA IF NOT EXISTS ${wisla_catalog}.procurement
