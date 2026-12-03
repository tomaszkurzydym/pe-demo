-- Board packs and management reports (PDF) -> parsed text chunks for the Portfolio Copilot and Genie.
-- Incremental: only new or re-uploaded PDFs are parsed, so the CFO portal upload flow stays fast.
CREATE TABLE IF NOT EXISTS ${hub_catalog}.ai.documents_parsed (file_name string, path string, parsed variant, parsed_at timestamp, modified_at timestamp)
COMMENT 'ai_parse_document output for every PortCo PDF in the landing volume';
MERGE INTO ${hub_catalog}.ai.documents_parsed t
USING (SELECT _metadata.file_name file_name, path, _metadata.file_modification_time modified_at, content
       FROM read_files('/Volumes/${hub_catalog}/landing/files/', format => 'binaryFile', recursiveFileLookup => true, pathGlobFilter => '*.pdf')) s
ON t.path = s.path
WHEN MATCHED AND s.modified_at > t.modified_at THEN
  UPDATE SET parsed = ai_parse_document(s.content), parsed_at = current_timestamp(), modified_at = s.modified_at
WHEN NOT MATCHED THEN
  INSERT (file_name, path, parsed, parsed_at, modified_at) VALUES (s.file_name, s.path, ai_parse_document(s.content), current_timestamp(), s.modified_at)
WHEN NOT MATCHED BY SOURCE THEN DELETE;
CREATE OR REPLACE TABLE ${hub_catalog}.ai.document_chunks COMMENT 'One row per parsed element (text, table, header) of PortCo board packs, for retrieval with citations'
TBLPROPERTIES (delta.enableChangeDataFeed = true) AS
WITH e AS (
  SELECT file_name, path, modified_at, regexp_extract(file_name, '(\\d{4}_Q[1-4]|\\d{4}-(?:0[1-9]|1[0-2]))(?!\\d)', 1) p, posexplode(variant_get(parsed, '$.document.elements', 'ARRAY<VARIANT>')) (pos, el) FROM ${hub_catalog}.ai.documents_parsed)
SELECT concat(path, '#', pos) chunk_id, file_name,
       -- CFO portal uploads land in the PortCo's folder under any file name; shared board packs are prefixed by PortCo
       upper(CASE WHEN regexp_extract(path, '/landing/files/([a-z_]+)/', 1) = 'boardpacks' THEN regexp_extract(file_name, '^([a-z]+)_', 1)
                  ELSE regexp_extract(path, '/landing/files/([a-z_]+)/', 1) END) portco_id,
       coalesce(nullif(p, ''), date_format(modified_at, 'yyyy-MM')) period,
       -- comparable reporting month for "latest reports": quarter packs count as the quarter's last month
       CASE WHEN p LIKE '%_Q%' THEN make_date(int(left(p, 4)), int(right(p, 1)) * 3, 1)
            ELSE coalesce(try_to_date(nullif(p, ''), 'yyyy-MM'), trunc(modified_at, 'MM')) END period_month,
       el:type::string element_type, variant_get(el, '$.bbox[0].page_id', 'INT') + 1 page,
       el:content::string content
FROM e WHERE length(el:content::string) > 20
