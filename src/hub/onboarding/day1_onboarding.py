# Databricks notebook source
# MAGIC %md
# MAGIC # Day-1 onboarding: Mazury Foods S.A.
# MAGIC Isar Capital closed Mazury Foods on 31 Oct 2026. The company has no data platform: the only inputs are the
# MAGIC data-room Excel (Polish management accounts, thousands of PLN) and PDF board reports.
# MAGIC
# MAGIC This notebook gets Mazury into the portfolio model in minutes:
# MAGIC 1. Extract every P&L / balance-sheet / budget line and the operating KPIs from the workbook.
# MAGIC 2. Map each Polish line to the Isar standard chart of accounts with an LLM (`ai_query`), using the mappings
# MAGIC    already approved for other PortCos as memory. Exact matches are auto-approved; the rest go to the CFO for review.
# MAGIC 3. Write the staged tables picked up by the hub model, so Mazury appears on the portfolio dashboards.

# COMMAND ----------

dbutils.widgets.text("hub_catalog", "isar_hub")
dbutils.widgets.text("llm_endpoint", "databricks-meta-llama-3-3-70b-instruct")
dbutils.widgets.dropdown("auto_approve_all", "false", ["true", "false"])
HUB = dbutils.widgets.get("hub_catalog")
LLM = dbutils.widgets.get("llm_endpoint")
FOLDER = f"/Volumes/{HUB}/landing/files/mazury/excel"

# COMMAND ----------

# MAGIC %pip install openpyxl==3.1.5 --quiet

# COMMAND ----------

import os
import re
from datetime import date, datetime

import openpyxl
import pandas as pd

HUB = dbutils.widgets.get("hub_catalog")
LLM = dbutils.widgets.get("llm_endpoint")
FOLDER = f"/Volumes/{HUB}/landing/files/mazury/excel"
MONTHS = {m: i + 1 for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])}


def parse_month(v):
    if isinstance(v, (datetime, date)):
        return date(v.year, v.month, 1)
    s = str(v).strip()
    if m := re.fullmatch(r"([A-Z][a-z]{2}) (\d{4})", s):
        return date(int(m[2]), MONTHS[m[1]], 1)
    if m := re.fullmatch(r"(\d{2})/(\d{4})", s):
        return date(int(m[2]), int(m[1]), 1)
    if m := re.fullmatch(r"(\d{4})-(\d{2})", s):
        return date(int(m[1]), int(m[2]), 1)
    return None


def wide_sheet(ws, header_row):
    """Rows of (label, month, value) for a sheet with month columns; skips headers, subtotals and blanks."""
    cols = {i: parse_month(c.value) for i, c in enumerate(ws[header_row]) if i > 0}
    out = []
    for row in ws.iter_rows(min_row=header_row + 1, values_only=True):
        label = (row[0] or "").strip()
        if not label:
            continue
        for i, v in enumerate(row[1:], start=1):
            if cols.get(i) and isinstance(v, (int, float)):
                out.append((label, cols[i], float(v) * 1000))  # workbook is in thousands of PLN
    return out


path = max((os.path.join(FOLDER, f) for f in os.listdir(FOLDER) if f.endswith(".xlsx")), key=os.path.getmtime)
wb = openpyxl.load_workbook(path, data_only=True)
pl = wide_sheet(wb["RZiS i bilans"], header_row=5)
budget = wide_sheet(wb["Budżet 2026"], header_row=3)
print(f"{os.path.basename(path)}: {len(pl)} actual values, {len(budget)} budget values, sheets {wb.sheetnames}")

# COMMAND ----------

# MAGIC %md ### 1. Extracted lines

# COMMAND ----------

gl = pd.DataFrame(pl, columns=["local_account_name", "month", "amount_local"])
gl["local_account"] = gl["local_account_name"]
gl["portco_id"] = "MAZURY"
gl["source_file"] = os.path.basename(path)
bud = pd.DataFrame(budget, columns=["local_account_name", "month", "budget_local"])
lines = pd.concat([gl[["local_account_name"]], bud[["local_account_name"]]]).drop_duplicates()
spark.createDataFrame(lines).createOrReplaceTempView("mazury_lines")
display(gl.pivot_table(index="local_account_name", columns="month", values="amount_local", sort=False).iloc[:, -6:])

# COMMAND ----------

# MAGIC %md ### 2. AI mapping to the Isar standard chart of accounts

# COMMAND ----------

mapped = spark.sql(f"""
WITH memory AS (
  SELECT concat_ws('\\n', collect_list(concat(local_account_name, ' => ', std_account))) examples
  FROM {HUB}.reference.coa_mapping_approved WHERE portco_id = 'WISLA'),
coa AS (SELECT concat_ws('; ', collect_list(concat(std_account, '=', std_account_name))) codes FROM {HUB}.reference.std_coa),
ai AS (
  SELECT l.local_account_name,
    ai_query('{LLM}', concat(
      'You map Polish management-account lines to the Isar Capital standard chart of accounts. ',
      'Codes: ', coa.codes, '; NONE=header, subtotal or formula line that must not be mapped. ',
      'Distribution logistics, sales, marketing and G&A belong in SGA; raw materials, packaging and production energy in COGS. ',
      'Previously approved mappings from another Polish PortCo:\\n', memory.examples,
      '\\nReturn the code, a confidence between 0 and 1 (lower it when the line is ambiguous or could belong to two codes) and a one-sentence English rationale. Line: ',
      l.local_account_name),
      responseFormat => 'STRUCT<mapping:STRUCT<std_account:STRING, confidence:DOUBLE, rationale:STRING>>',
      modelParameters => named_struct('temperature', 0.0)) r
  FROM mazury_lines l CROSS JOIN memory CROSS JOIN coa)
SELECT 'MAZURY' portco_id, local_account_name local_account, local_account_name,
       r:std_account::string std_account, r:confidence::double confidence, r:rationale::string rationale,
       'ai_query (' || '{LLM}' || ')' method
FROM (SELECT local_account_name, parse_json(r) r FROM ai)
""").toPandas()

known = spark.table(f"{HUB}.reference.coa_mapping_approved").toPandas()
known_pairs = set(zip(known.local_account_name.str.strip().str.lower(), known.std_account))
auto_all = dbutils.widgets.get("auto_approve_all") == "true"


def status(r):
    if r.std_account == "NONE":
        return "EXCLUDED"
    if auto_all or (r.local_account_name.strip().lower(), r.std_account) in known_pairs or r.confidence >= 0.9:
        return "AUTO_APPROVED"
    return "PENDING_REVIEW"


mapped["status"] = mapped.apply(status, axis=1)
mapped["approved_by"] = mapped.status.map({"AUTO_APPROVED": "ai-onboarding (memory match)"}).fillna("")
# Approved mappings (CFO or auto) survive re-extraction, so the review queue only holds new or still-unreviewed lines
prior = spark.sql(f"SELECT local_account_name, std_account, approved_by, status FROM {HUB}.ai.coa_mapping_proposed "
                  f"WHERE portco_id = 'MAZURY' AND status IN ('APPROVED', 'AUTO_APPROVED')").toPandas().set_index("local_account_name")
keep = mapped.local_account_name.isin(prior.index)
for col in ["std_account", "approved_by", "status"]:
    mapped.loc[keep, col] = mapped.loc[keep, "local_account_name"].map(prior[col])
mapped["proposed_at"] = datetime.utcnow()
spark.sql(f"DELETE FROM {HUB}.ai.coa_mapping_proposed WHERE portco_id = 'MAZURY'")
spark.createDataFrame(mapped).write.mode("append").saveAsTable(f"{HUB}.ai.coa_mapping_proposed")
display(mapped[["local_account_name", "std_account", "confidence", "status", "rationale"]])

# COMMAND ----------

# MAGIC %md ### 3. Stage actuals, budget and KPIs for the hub model

# COMMAND ----------

gl["extracted_at"] = datetime.utcnow()
spark.createDataFrame(gl[["portco_id", "month", "local_account", "local_account_name", "amount_local", "source_file", "extracted_at"]]) \
    .write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{HUB}.portfolio.stg_mazury_gl")

bud["portco_id"] = "MAZURY"
bud = bud.rename(columns={"local_account_name": "local_account"}).groupby(["portco_id", "month", "local_account"], as_index=False).budget_local.sum()
spark.createDataFrame(bud).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{HUB}.portfolio.stg_mazury_budget")

KPI_NAMES = {"Wolumen (t)": ("Volume (tonnes)", "count"), "Cena kakao (EUR/t, ICE)": ("Cocoa price (EUR/t)", "EUR"),
             "OEE %": ("OEE", "pct"), "Marża brutto %": ("Gross margin (reported)", "pct"),
             "Udział eksportu %": ("Export share", "pct"), "Aktywne SKU": ("Active SKUs", "count")}
ws = wb["KPI operacyjne"]
hdr = [c.value for c in ws[1]]
kpis = []
for row in ws.iter_rows(min_row=2, values_only=True):
    mo = parse_month(row[0])
    for h, v in zip(hdr[1:], row[1:]):
        if mo and h in KPI_NAMES and isinstance(v, (int, float)):
            name, unit = KPI_NAMES[h]
            kpis.append(("MAZURY", mo, name, float(v) / 100 if unit == "pct" else float(v), unit))
spark.createDataFrame(pd.DataFrame(kpis, columns=["portco_id", "month", "kpi", "value", "unit"])) \
    .write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{HUB}.portfolio.stg_mazury_kpis")

ws = wb["Dostawcy LTM"]
vend = [("MAZURY", r[0], r[1], date(2026, 11, 1), int(r[3]), float(r[2])) for r in ws.iter_rows(min_row=2, values_only=True) if r[0] and isinstance(r[2], (int, float))]
spark.createDataFrame(pd.DataFrame(vend, columns=["portco_id", "vendor_name", "spend_category", "month", "invoice_count", "amount_local"])) \
    .write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{HUB}.portfolio.stg_mazury_vendor_ltm")
ws = wb["Odbiorcy"]
hdr = [c.value for c in ws[1]]
cust = pd.DataFrame([r for r in ws.iter_rows(min_row=2, values_only=True) if r[0]], columns=hdr)
spark.createDataFrame(cust).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{HUB}.portfolio.stg_mazury_customers")

pending = (mapped.status == "PENDING_REVIEW").sum()
print(f"Staged {len(gl)} GL values, {len(bud)} budget values, {len(kpis)} KPI values. {pending} mappings waiting for CFO review.")
