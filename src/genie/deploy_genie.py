"""Create or update the 'Ask the portfolio' Genie space.

    python src/genie/deploy_genie.py --profile hub [--catalog isar_hub]
"""
from __future__ import annotations

import argparse
import json
import uuid

from databricks.sdk import WorkspaceClient

TITLE = "Ask the portfolio - Isar Capital Fund III"
DESCRIPTION = ("Ask questions about Isar Capital Fund III portfolio companies: financials vs budget, covenants and forecasts, "
               "operating KPIs, value-creation initiatives, valuations and procurement synergies. Synthetic demo data.")
TABLES = ["portfolio.portco_financials_metrics", "portfolio.fact_pnl_monthly", "portfolio.fact_financials_monthly",
          "portfolio.fact_operating_kpis", "portfolio.fact_covenant_tests", "portfolio.fact_covenant_outlook",
          "portfolio.fact_procurement_synergies", "reference.dim_portco", "reference.valuation_quarterly",
          "reference.fund_performance_quarterly", "reference.vcp_initiatives", "reference.covenants"]
INSTRUCTIONS = """* Isar Capital Partners is a Munich-based PE firm; Fund III owns Alpen Logistik (CH), Wisla Dental Group (PL), Matterhorn Software (CH) and Mazury Foods (PL, acquired 31 Oct 2026).
* Report money in EUR (columns ending _eur) unless the user asks for local currency (_local = CHF or PLN). Show EUR in millions with one decimal.
* Use the metric view portco_financials_metrics for revenue, EBITDA, margins, budget and prior-year comparisons so numbers match the dashboards.
* "YTD" means January to the latest month with actuals (revenue_eur is not null) of the current year; latest actuals are November 2026.
* "LTM" means the last twelve months ending at the latest month with actuals.
* Net leverage = net debt / LTM EBITDA in local currency; covenant headroom = 1 - actual/threshold for max covenants.
* Forecast covenant questions use fact_covenant_outlook (kind = 'Forecast'); always mention the threshold in force and any scheduled step-down.
* Always show the PortCo name, not the portco_id."""
SAMPLE_QUESTIONS = [
    "Which portfolio companies are behind budget on EBITDA year to date?",
    "Which covenants are forecast to breach in the next 12 months?",
    "Show Matterhorn's net revenue retention trend for the SMB segment",
    "What is the total indicative procurement saving across the portfolio, by vendor group?",
    "Compare EBITDA margin by PortCo for 2025 and 2026",
    "Which value creation initiatives are at risk and how much EBITDA is at stake?",
]
EXAMPLE_SQL = [
    ("EBITDA vs budget year to date by portfolio company",
     "SELECT `PortCo`, MEASURE(`EBITDA EUR`) AS ebitda_eur, MEASURE(`Budget EBITDA EUR`) AS budget_ebitda_eur, MEASURE(`EBITDA vs budget`) AS vs_budget\n"
     "FROM {c}.portfolio.portco_financials_metrics WHERE `Year` = 2026 GROUP BY ALL ORDER BY vs_budget"),
    ("Forecast covenant breaches",
     "SELECT portco_name, test_date, round(net_leverage, 2) AS forecast_leverage, threshold, round(headroom_pct, 3) AS headroom\n"
     "FROM {c}.portfolio.fact_covenant_outlook WHERE kind = 'Forecast' AND breach ORDER BY test_date"),
]


def _id() -> str:
    return uuid.uuid4().hex


def serialized(c: str) -> str:
    return json.dumps({
        "version": 2,
        "config": {"sample_questions": [{"id": _id(), "question": [q]} for q in SAMPLE_QUESTIONS]},
        "data_sources": {"tables": sorted([{"identifier": f"{c}.{t}"} for t in TABLES], key=lambda t: t["identifier"])},
        "instructions": {
            "text_instructions": [{"id": _id(), "content": [l + "\n" for l in INSTRUCTIONS.split("\n")]}],
            "example_question_sqls": sorted([{"id": _id(), "question": [q], "sql": [l + "\n" for l in s.format(c=c).split("\n")]} for q, s in EXAMPLE_SQL],
                                            key=lambda e: e["id"]),
        },
    })


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=None)
    ap.add_argument("--catalog", default="isar_hub")
    a = ap.parse_args()
    w = WorkspaceClient(profile=a.profile) if a.profile else WorkspaceClient()
    wh = next(x.id for x in w.warehouses.list())
    spaces = w.api_client.do("GET", "/api/2.0/genie/spaces").get("spaces", [])
    body = {"title": TITLE, "description": DESCRIPTION, "warehouse_id": wh, "serialized_space": serialized(a.catalog)}
    match = [s for s in spaces if s["title"] == TITLE]
    if match:
        sid = match[0]["space_id"]
        w.api_client.do("PATCH", f"/api/2.0/genie/spaces/{sid}", body=body)
    else:
        sid = w.api_client.do("POST", "/api/2.0/genie/spaces", body={**body, "parent_path": "/Workspace/Shared/pe-demo"})["space_id"]
    print(f"ok genie: {w.config.host.rstrip('/')}/genie/rooms/{sid}")


if __name__ == "__main__":
    main()
