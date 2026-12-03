"""Sync src/ to /Workspace/Shared/pe-demo/src and create/update the demo jobs.

    python scripts/deploy_jobs.py --profile hub
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess

from databricks.sdk import WorkspaceClient
from databricks.sdk.service import jobs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WS = "/Workspace/Shared/pe-demo/src"
GROUPS = ["isar_partners", "isar_deal_team_dach", "isar_deal_team_poland", "wisla_clinical_ops"]
REFRESH_FILES = "src/hub/02_model.sql,src/hub/04_insights.sql,src/hub/06_governance.sql"


def job_specs(params: dict) -> dict[str, list[jobs.Task]]:
    run_sql = lambda key, files, deps=(): jobs.Task(  # noqa: E731
        task_key=key, depends_on=[jobs.TaskDependency(d) for d in deps],
        notebook_task=jobs.NotebookTask(f"{WS}/jobs/run_sql_files", base_parameters={**params, "files": files}))
    return {
        "PE demo - Day-1 onboarding (Mazury)": [
            jobs.Task(task_key="onboard", notebook_task=jobs.NotebookTask(f"{WS}/hub/onboarding/day1_onboarding",
                                                                           base_parameters={"hub_catalog": params["hub_catalog"]})),
            run_sql("refresh_model", REFRESH_FILES, ["onboard"]),
            run_sql("documents", "src/hub/03_documents.sql", ["onboard"])],
        "PE demo - Refresh portfolio model": [run_sql("refresh_model", REFRESH_FILES)],
        "PE demo - Full rebuild": [run_sql("reference", "src/hub/01_reference.sql"),
                                   run_sql("model", "src/hub/02_model.sql", ["reference"]),
                                   run_sql("documents", "src/hub/03_documents.sql", ["model"]),
                                   run_sql("insights", "src/hub/04_insights.sql,src/hub/05_semantic.sql,src/hub/06_governance.sql", ["documents"])],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=None)
    ap.add_argument("--hub-catalog", default="isar_hub")
    a = ap.parse_args()
    prof = ["-p", a.profile] if a.profile else []
    subprocess.run(["databricks", "workspace", "import-dir", os.path.join(ROOT, "src"), WS, "--overwrite", *prof], check=True, stdout=subprocess.DEVNULL)
    w = WorkspaceClient(profile=a.profile) if a.profile else WorkspaceClient()
    groups = {g.display_name for g in w.groups.list(attributes="displayName")}
    for g in GROUPS:
        if g not in groups:
            w.groups.create(display_name=g)
    existing = {j.settings.name: j.job_id for j in w.jobs.list()}
    ids = {}
    wh = next(x.id for x in w.warehouses.list())
    for name, tasks in job_specs({"hub_catalog": a.hub_catalog, "warehouse_id": wh}).items():
        if name in existing:
            w.jobs.reset(existing[name], jobs.JobSettings(name=name, tasks=tasks, max_concurrent_runs=1))
            ids[name] = existing[name]
        else:
            ids[name] = w.jobs.create(name=name, tasks=tasks, max_concurrent_runs=1).job_id
    print(json.dumps(ids, indent=1))


if __name__ == "__main__":
    main()
