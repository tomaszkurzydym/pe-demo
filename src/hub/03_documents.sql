-- Board packs and management reports (PDF) -> parsed text chunks for the Portfolio Copilot and Genie.
CREATE OR REPLACE TABLE ${hub_catalog}.ai.documents_parsed COMMENT 'ai_parse_document output for every PortCo PDF in the landing volume' AS
SELECT _metadata.file_name file_name, path, ai_parse_document(content) parsed, current_timestamp() parsed_at
FROM read_files('/Volumes/${hub_catalog}/landing/files/', format => 'binaryFile', recursiveFileLookup => true, pathGlobFilter => '*.pdf')
;
CREATE OR REPLACE TABLE ${hub_catalog}.ai.document_chunks COMMENT 'One row per parsed element (text, table, header) of PortCo board packs, for retrieval with citations'
TBLPROPERTIES (delta.enableChangeDataFeed = true) AS
WITH e AS (
  SELECT file_name, posexplode(variant_get(parsed, '$.document.elements', 'ARRAY<VARIANT>')) (pos, el) FROM ${hub_catalog}.ai.documents_parsed)
SELECT concat(file_name, '#', pos) chunk_id, file_name,
       upper(regexp_extract(file_name, '^([a-z]+)_', 1)) portco_id,
       regexp_extract(file_name, '(\\d{4}_Q\\d|\\d{4}-\\d{2})', 1) period,
       el:type::string element_type, variant_get(el, '$.bbox[0].page_id', 'INT') + 1 page,
       el:content::string content
FROM e WHERE length(el:content::string) > 20
