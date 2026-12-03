#!/usr/bin/env bash
# Import a repo notebook to /Workspace/Shared/pe-demo and run it once on serverless. Usage: scripts/run_notebook.sh <profile> <file.py> [key=value ...]
set -euo pipefail
PROFILE=$1; FILE=$2; shift 2
NAME=$(basename "$FILE" .py)
databricks workspace mkdirs /Workspace/Shared/pe-demo -p "$PROFILE"
databricks workspace import "/Workspace/Shared/pe-demo/$NAME" --file "$FILE" --language PYTHON --format SOURCE --overwrite -p "$PROFILE"
PARAMS=$(python3 -c 'import json,sys; print(json.dumps(dict(a.split("=",1) for a in sys.argv[1:])))' "$@")
JSON=$(printf '{"run_name":"pe-demo %s","tasks":[{"task_key":"main","notebook_task":{"notebook_path":"/Workspace/Shared/pe-demo/%s","base_parameters":%s}}]}' "$NAME" "$NAME" "$PARAMS")
databricks jobs submit --json "$JSON" -p "$PROFILE" -o json > /dev/null && echo "ok $FILE"
