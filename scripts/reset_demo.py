"""Reset the hub to the pre-demo state: Mazury AI mappings back to PENDING_REVIEW, no CFO sign-offs, model refreshed.

    python scripts/reset_demo.py --profile hub [--full]   # --full also regenerates, re-uploads and rebuilds everything
"""
from __future__ import annotations

import argparse
import os
import subprocess

from databricks.sdk import WorkspaceClient

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run_job(w: WorkspaceClient, name: str) -> None:
    job = next(j for j in w.jobs.list(name=name))
    run = w.jobs.run_now(job.job_id).result()
    state = run.state.result_state.value if run.state.result_state else run.state.life_cycle_state.value
    print(f"{name}: {state}")
    if state != "SUCCESS":
        raise SystemExit(run.state.state_message)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=None)
    ap.add_argument("--hub-catalog", default="isar_hub")
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args()
    w = WorkspaceClient(profile=a.profile) if a.profile else WorkspaceClient()
    if a.full:
        subprocess.run(["python3", os.path.join(ROOT, "datagen", "generate.py")], check=True, stdout=subprocess.DEVNULL)
        subprocess.run([os.path.join(ROOT, "scripts", "upload_data.sh"), a.profile or "DEFAULT"], check=True)
        run_job(w, "PE demo - Full rebuild")
    wh = next(x.id for x in w.warehouses.list())
    w.statement_execution.execute_statement(statement=f"TRUNCATE TABLE {a.hub_catalog}.governance.reporting_submissions",
                                            warehouse_id=wh, wait_timeout="30s")
    w.statement_execution.execute_statement(
        statement=f"DELETE FROM {a.hub_catalog}.ai.coa_mapping_proposed WHERE portco_id = 'MAZURY' AND status = 'APPROVED'",
        warehouse_id=wh, wait_timeout="30s")
    run_job(w, "PE demo - Day-1 onboarding (Mazury)")


if __name__ == "__main__":
    main()
