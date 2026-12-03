# Databricks notebook source
# MAGIC %md Runs the repo's `.sql` model files on serverless compute, substituting `${var}` placeholders. Used by the bundle jobs.

# COMMAND ----------

import os
import re

dbutils.widgets.text("files", "")
dbutils.widgets.text("hub_catalog", "isar_hub")
dbutils.widgets.text("alpen_catalog", "alpen_logistik")
dbutils.widgets.text("wisla_catalog", "wisla_dental")
dbutils.widgets.text("llm_endpoint", "databricks-meta-llama-3-3-70b-instruct")
VARS = {k: dbutils.widgets.get(k) for k in ["hub_catalog", "alpen_catalog", "wisla_catalog", "llm_endpoint"]}

# COMMAND ----------

def split_sql(text):
    text = re.sub(r"^\s*--.*$", "", text, flags=re.M)
    return [s.strip() for s in re.split(r";\s*$", text, flags=re.M) if s.strip()]


base = "/Workspace" + os.path.dirname(os.path.dirname(os.path.dirname(dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get())))
for rel in [f.strip() for f in dbutils.widgets.get("files").split(",") if f.strip()]:
    text = open(os.path.join(base, rel)).read()
    for k, v in VARS.items():
        text = text.replace("${" + k + "}", v)
    stmts = split_sql(text)
    for s in stmts:
        spark.sql(s)
    print(f"ok {rel}: {len(stmts)} statements")
