"""Create/update the pe-portfolio-portal Databricks App: resources, Unity Catalog grants, source sync and deploy.

    python scripts/deploy_app.py --profile hub
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import tempfile
import time

from databricks.sdk import WorkspaceClient
from databricks.sdk.service import iam

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = "pe-portfolio-portal"
SRC = f"/Workspace/Shared/pe-demo/app/{APP}"
LLM = "databricks-meta-llama-3-3-70b-instruct"
GENIE_TITLE = "Ask the portfolio - Isar Capital Fund III"
JOBS = {"onboarding-job": "PE demo - Day-1 onboarding (Mazury)", "refresh-job": "PE demo - Refresh portfolio model"}


def wait_compute(api) -> str:
    for _ in range(60):
        st = api("GET", f"/api/2.0/apps/{APP}")["compute_status"]["state"]
        if st in ("ACTIVE", "ERROR", "STOPPED"):
            return st
        time.sleep(10)
    return st


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=None)
    ap.add_argument("--hub-catalog", default="isar_hub")
    a = ap.parse_args()
    prof = ["-p", a.profile] if a.profile else []
    w = WorkspaceClient(profile=a.profile) if a.profile else WorkspaceClient()
    api = w.api_client.do
    wh = next(x.id for x in w.warehouses.list())
    genie = next(s["space_id"] for s in api("GET", "/api/2.0/genie/spaces").get("spaces", []) if s["title"] == GENIE_TITLE)
    jobs = {j.settings.name: j.job_id for j in w.jobs.list()}
    resources = [
        {"name": "sql-warehouse", "sql_warehouse": {"id": wh, "permission": "CAN_USE"}},
        {"name": "serving-endpoint", "serving_endpoint": {"name": LLM, "permission": "CAN_QUERY"}},
        {"name": "genie-space", "genie_space": {"name": GENIE_TITLE, "space_id": genie, "permission": "CAN_RUN"}},
        *[{"name": k, "job": {"id": str(jobs[v]), "permission": "CAN_MANAGE_RUN"}} for k, v in JOBS.items()],
    ]
    names = {x["name"] for x in api("GET", "/api/2.0/apps").get("apps", [])}
    body = {"name": APP, "description": "Isar Capital - PortCo CFO reporting portal and Portfolio Copilot", "resources": resources}
    if APP in names:
        wait_compute(api)
    app = api("PATCH", f"/api/2.0/apps/{APP}", body=body) if APP in names else api("POST", "/api/2.0/apps", body=body)
    sp = app["service_principal_client_id"]
    c = a.hub_catalog
    partners = next(w.groups.list(filter='displayName eq "isar_partners"'))
    sp_id = next(w.service_principals.list(filter=f'applicationId eq "{sp}"')).id
    w.groups.patch(partners.id, operations=[iam.Patch(op=iam.PatchOp.ADD, path="members", value=[{"value": sp_id}])],
                   schemas=[iam.PatchSchema.URN_IETF_PARAMS_SCIM_API_MESSAGES_2_0_PATCH_OP])
    for g in [f"GRANT USE CATALOG, USE SCHEMA, SELECT, EXECUTE, READ VOLUME, WRITE VOLUME ON CATALOG {c} TO `{sp}`",
              f"GRANT MODIFY ON TABLE {c}.ai.coa_mapping_proposed TO `{sp}`",
              f"GRANT MODIFY ON TABLE {c}.governance.reporting_submissions TO `{sp}`"]:
        r = w.statement_execution.execute_statement(statement=g, warehouse_id=wh, wait_timeout="30s")
        assert r.status.state.value == "SUCCEEDED", r.status.error
    if wait_compute(api) == "STOPPED":
        api("POST", f"/api/2.0/apps/{APP}/start")
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(os.path.join(ROOT, "src", "app"), tmp, dirs_exist_ok=True)
        yml = os.path.join(tmp, "app.yaml")
        with open(yml) as f:
            text = f.read().replace("value: isar_hub", f"value: {c}")
        with open(yml, "w") as f:
            f.write(text)
        subprocess.run(["databricks", "sync", tmp, SRC, "--full", *prof], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["databricks", "apps", "deploy", APP, "--source-code-path", SRC, *prof], check=True, stdout=subprocess.DEVNULL)
    print(f"ok app: {app['url']}")


if __name__ == "__main__":
    main()
