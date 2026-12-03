"""Run one or more .sql files (statements separated by ';' at end of line) on a SQL warehouse.

    python scripts/run_sql.py --profile hub src/setup/hub_catalog.sql
Variables like ${hub_catalog} are substituted from --var k=v and the defaults below.
"""
from __future__ import annotations

import argparse
import re
import sys
import time

from databricks.sdk import WorkspaceClient

DEFAULTS = {"hub_catalog": "isar_hub", "alpen_catalog": "alpen_logistik", "wisla_catalog": "wisla_dental",
            "llm_endpoint": "databricks-meta-llama-3-3-70b-instruct"}


def split_sql(text: str) -> list[str]:
    text = re.sub(r"^\s*--.*$", "", text, flags=re.M)
    return [s.strip() for s in re.split(r";\s*$", text, flags=re.M) if s.strip()]


def run(w: WorkspaceClient, wh: str, stmt: str):
    r = w.statement_execution.execute_statement(statement=stmt, warehouse_id=wh, wait_timeout="50s")
    while r.status.state.value in ("PENDING", "RUNNING"):
        time.sleep(2)
        r = w.statement_execution.get_statement(r.statement_id)
    if r.status.state.value != "SUCCEEDED":
        raise RuntimeError(f"{r.status.error.message}\n--- statement ---\n{stmt[:800]}")
    return r


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--profile", default=None)
    ap.add_argument("--warehouse", default=None)
    ap.add_argument("--var", action="append", default=[])
    ap.add_argument("--show", action="store_true", help="print result rows of the last statement in each file")
    a = ap.parse_args()
    w = WorkspaceClient(profile=a.profile) if a.profile else WorkspaceClient()
    wh = a.warehouse or next(x.id for x in w.warehouses.list())
    vs = dict(DEFAULTS, **dict(v.split("=", 1) for v in a.var))
    for f in a.files:
        text = open(f).read()
        for k, v in vs.items():
            text = text.replace("${" + k + "}", v)
        stmts = split_sql(text)
        t0 = time.time()
        for i, s in enumerate(stmts):
            r = run(w, wh, s)
        print(f"ok {f}: {len(stmts)} statements in {time.time() - t0:.0f}s")
        if a.show and r.result and r.result.data_array:
            for row in r.result.data_array[:50]:
                print("  ", row)


if __name__ == "__main__":
    sys.exit(main())
