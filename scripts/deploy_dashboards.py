"""Create or update and publish the AI/BI dashboards. Also checks that every dataset query runs.

    python scripts/deploy_dashboards.py --profile hub [--catalog isar_hub]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound
from databricks.sdk.service.dashboards import Dashboard

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from run_sql import run  # noqa: E402

DASHBOARDS = {"portfolio_command_center.lvdash.json": "Isar Capital - Portfolio Command Center"}
PARENT = "/Workspace/Shared/pe-demo"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=None)
    ap.add_argument("--catalog", default="isar_hub")
    a = ap.parse_args()
    subprocess.run([sys.executable, os.path.join(ROOT, "src/dashboards/build.py"), "--catalog", a.catalog], check=True)
    w = WorkspaceClient(profile=a.profile) if a.profile else WorkspaceClient()
    wh = next(x.id for x in w.warehouses.list())
    w.workspace.mkdirs(PARENT)
    existing = {}
    for d in w.lakeview.list():
        try:  # list() may omit parent_path, so resolve the demo folder copy by its workspace path
            existing[d.display_name] = w.workspace.get_status(f"{PARENT}/{d.display_name}.lvdash.json").resource_id
        except NotFound:
            pass
    for file, name in DASHBOARDS.items():
        spec = json.load(open(os.path.join(ROOT, "src/dashboards", file)))
        for d in spec["datasets"]:
            run(w, wh, "SELECT * FROM (" + "\n".join(d["queryLines"]) + ") LIMIT 1")
        body = Dashboard(display_name=name, serialized_dashboard=json.dumps(spec), warehouse_id=wh, parent_path=PARENT)
        if name in existing:
            d = w.lakeview.update(existing[name], dashboard=Dashboard(display_name=name, serialized_dashboard=json.dumps(spec), warehouse_id=wh))
        else:
            d = w.lakeview.create(dashboard=body)
        w.lakeview.publish(d.dashboard_id, embed_credentials=True, warehouse_id=wh)
        print(f"ok {name}: {w.config.host.rstrip('/')}/dashboardsv3/{d.dashboard_id}/published")


if __name__ == "__main__":
    main()
