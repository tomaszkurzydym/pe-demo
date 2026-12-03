"""Builds the AI/BI dashboard definitions (.lvdash.json) from compact Python specs.

    python src/dashboards/build.py [--catalog isar_hub]
"""
from __future__ import annotations

import argparse
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
C = "{c}"

DATASETS = {
    "fund_latest": f"""
SELECT * FROM {C}.reference.fund_performance_quarterly
WHERE valuation_date = (SELECT max(valuation_date) FROM {C}.reference.fund_performance_quarterly)""",
    "fund_history": f"SELECT valuation_date, nav_eur, paid_in_eur, distributions_eur, tvpi, dpi, gross_irr FROM {C}.reference.fund_performance_quarterly",
    "nav_by_portco": f"""
SELECT v.valuation_date, p.name portco_name, v.fund_nav_eur, v.gross_moic, v.gross_irr, v.ev_multiple
FROM {C}.reference.valuation_quarterly v JOIN {C}.reference.dim_portco p USING (portco_id) WHERE NOT v.is_entry""",
    "portfolio_summary": f"""
WITH last AS (SELECT portco_id, max(month) m FROM {C}.portfolio.fact_pnl_monthly WHERE revenue_eur IS NOT NULL GROUP BY ALL),
ytd AS (
  SELECT f.portco_id, sum(f.revenue_eur) ytd_rev, sum(f.budget_revenue_eur) ytd_bud_rev, sum(f.ebitda_eur) ytd_ebitda,
         sum(f.budget_ebitda_eur) ytd_bud_ebitda, sum(f.py_ebitda_eur) ytd_py_ebitda
  FROM {C}.portfolio.fact_pnl_monthly f JOIN last l ON f.portco_id = l.portco_id AND year(f.month) = year(l.m) AND f.month <= l.m GROUP BY ALL),
cur AS (SELECT f.* FROM {C}.portfolio.fact_pnl_monthly f JOIN last l ON f.portco_id = l.portco_id AND f.month = l.m),
cov AS (SELECT portco_id, min_by(headroom_pct, headroom_pct) min_headroom, min_by(covenant, headroom_pct) tightest_covenant
        FROM {C}.portfolio.fact_covenant_tests WHERE test_date = (SELECT max(test_date) FROM {C}.portfolio.fact_covenant_tests t WHERE t.portco_id = fact_covenant_tests.portco_id) GROUP BY ALL),
val AS (SELECT portco_id, max_by(fund_nav_eur, valuation_date) nav, max_by(gross_moic, valuation_date) moic, max_by(gross_irr, valuation_date) irr
        FROM {C}.reference.valuation_quarterly GROUP BY ALL)
SELECT p.name portco_name, p.country, p.sector, p.currency, p.entry_date, p.reporting_channel,
       cur.ltm_revenue_eur, cur.ltm_ebitda_eur, cur.ltm_ebitda_eur / cur.ltm_revenue_eur ltm_ebitda_margin,
       ytd.ytd_ebitda / ytd.ytd_bud_ebitda - 1 ebitda_vs_budget, ytd.ytd_ebitda / ytd.ytd_py_ebitda - 1 ebitda_vs_py,
       cur.net_debt_local / cur.ltm_ebitda_local net_leverage, cov.min_headroom covenant_headroom,
       val.nav, val.moic, val.irr, date_format(l.m, 'MMM yyyy') latest_month,
       CASE WHEN cov.min_headroom < 0.05 OR ytd.ytd_ebitda / ytd.ytd_bud_ebitda < 0.85 THEN 'Red'
            WHEN cov.min_headroom < 0.15 OR ytd.ytd_ebitda / ytd.ytd_bud_ebitda < 0.95 THEN 'Amber' ELSE 'Green' END rag
FROM {C}.reference.dim_portco p JOIN last l USING (portco_id) JOIN cur USING (portco_id) JOIN ytd USING (portco_id)
LEFT JOIN cov USING (portco_id) LEFT JOIN val USING (portco_id)""",
    "pnl_monthly": f"""
SELECT f.portco_name, f.month, f.revenue_eur, f.budget_revenue_eur, f.py_revenue_eur, f.ebitda_eur, f.budget_ebitda_eur, f.py_ebitda_eur,
       f.ebitda_margin, f.gross_margin, f.net_debt_eur, f.cash_eur, f.capex_eur, f.ltm_ebitda_eur
FROM {C}.portfolio.fact_pnl_monthly f WHERE f.month >= '2024-01-01' AND (f.revenue_eur IS NOT NULL OR f.month <= '2026-12-01')""",
    "covenant_outlook": f"""
SELECT portco_name, test_date, kind, net_leverage, threshold, headroom_pct, breach FROM {C}.portfolio.fact_covenant_outlook WHERE test_date >= '2025-03-31'""",
    "covenant_latest": f"""
SELECT portco_name, covenant, test_date, actual, threshold, headroom_pct FROM {C}.portfolio.fact_covenant_tests
QUALIFY test_date = max(test_date) OVER (PARTITION BY portco_id)""",
    "kpis": f"""
SELECT p.name portco_name, k.month, k.kpi, k.value, k.unit FROM {C}.portfolio.fact_operating_kpis k JOIN {C}.reference.dim_portco p USING (portco_id)
WHERE k.month >= '2024-01-01'""",
    "vcp": f"""
SELECT p.name portco_name, i.initiative_id, i.lever, i.initiative, i.owner, i.status, i.due_date, i.target_run_rate_ebitda_eur_k, i.realised_run_rate_ebitda_eur_k,
       i.planned_progress_pct / 100 planned_progress, i.realised_progress_pct / 100 realised_progress
FROM {C}.reference.vcp_initiatives i JOIN {C}.reference.dim_portco p USING (portco_id)""",
    "vcp_tracking": f"""
SELECT p.name portco_name, t.month, sum(t.planned_run_rate_eur_k) planned_k, sum(t.realised_run_rate_eur_k) realised_k
FROM {C}.reference.vcp_tracking_monthly t JOIN {C}.reference.vcp_initiatives i USING (initiative_id) JOIN {C}.reference.dim_portco p USING (portco_id) GROUP BY ALL""",
    "value_bridge": f"""
WITH e AS (SELECT * FROM {C}.reference.valuation_quarterly WHERE is_entry),
n AS (SELECT * FROM {C}.reference.valuation_quarterly QUALIFY valuation_date = max(valuation_date) OVER (PARTITION BY portco_id))
SELECT p.name portco_name, d.driver, d.value_eur FROM e JOIN n USING (portco_id) JOIN {C}.reference.dim_portco p USING (portco_id)
LATERAL VIEW stack(3, '1 EBITDA growth', (n.ltm_ebitda_eur - e.ltm_ebitda_eur) * e.ev_multiple * e.ownership_pct,
                      '2 Multiple expansion', (n.ev_multiple - e.ev_multiple) * n.ltm_ebitda_eur * e.ownership_pct,
                      '3 Deleveraging', (e.net_debt_eur - n.net_debt_eur) * e.ownership_pct) d AS driver, value_eur
WHERE NOT n.is_entry""",
    "synergies": f"""
SELECT s.vendor_group, s.spend_category, p.name portco_name, s.ltm_spend_eur, s.indicative_saving_eur, s.portcos_using_vendor
FROM {C}.portfolio.fact_procurement_synergies s JOIN {C}.reference.dim_portco p USING (portco_id)""",
    "freshness": f"""
SELECT p.name portco_name, p.reporting_channel, s.source, date_format(max(s.month), 'MMM yyyy') latest_period, count(DISTINCT s.local_account) gl_accounts
FROM {C}.portfolio.silver_gl_local s JOIN {C}.reference.dim_portco p USING (portco_id) GROUP BY ALL""",
}


def ds(name: str, catalog: str) -> dict:
    return {"name": name, "displayName": name.replace("_", " "), "queryLines": [DATASETS[name].strip().replace(C, catalog)]}


_n = 0


def _id(prefix: str) -> str:
    global _n
    _n += 1
    return f"{prefix}_{_n}"


def fields(*cols: str) -> list[dict]:
    out = []
    for c in cols:
        if "=" in c:
            name, expr = c.split("=", 1)
        else:
            name, expr = c, f"`{c}`"
        out.append({"name": name, "expression": expr})
    return out


def text(md: str, x, y, w, h):
    return {"widget": {"name": _id("text"), "multilineTextboxSpec": {"lines": [line + "\n" for line in md.split("\n")]}}, "position": pos(x, y, w, h)}


def pos(x, y, w, h):
    return {"x": x, "y": y, "width": w, "height": h}


def query(dataset, cols, disaggregated=True):
    return [{"name": "main_query", "query": {"datasetName": dataset, "fields": fields(*cols), "disaggregated": disaggregated}}]


def counter(title, dataset, col, x, y, w=1, h=2, fmt=None):
    enc = {"fieldName": col, "displayName": title}
    if fmt:
        enc["format"] = fmt
    return {"widget": {"name": _id("counter"), "queries": query(dataset, [col]),
                       "spec": {"version": 2, "widgetType": "counter", "encodings": {"value": enc},
                                "frame": {"showTitle": True, "title": title}}}, "position": pos(x, y, w, h)}


def chart(kind, title, dataset, x_col, y_cols, x, y, w=3, h=6, color=None, x_type="categorical", y_fmt=None, stacked=False, desc=None):
    cols = [x_col] + list(y_cols) + ([color] if color else [])
    enc = {"x": {"fieldName": x_col, "scale": {"type": x_type}, "displayName": x_col.replace("_", " ")}}
    if len(y_cols) == 1:
        enc["y"] = {"fieldName": y_cols[0], "scale": {"type": "quantitative"}, "displayName": y_cols[0].replace("_", " ")}
        if y_fmt:
            enc["y"]["format"] = y_fmt
    else:
        enc["y"] = {"scale": {"type": "quantitative"}, "fields": [{"fieldName": c, "displayName": c.replace("_", " ")} for c in y_cols]}
    if color:
        enc["color"] = {"fieldName": color, "scale": {"type": "categorical"}, "displayName": color.replace("_", " ")}
    frame = {"showTitle": True, "title": title}
    if desc:
        frame.update(showDescription=True, description=desc)
    spec = {"version": 3, "widgetType": kind, "encodings": enc, "frame": frame}
    if kind == "bar" and not stacked and color:
        spec["mark"] = {"layout": "group"}
    return {"widget": {"name": _id(kind), "queries": query(dataset, cols), "spec": spec}, "position": pos(x, y, w, h)}


def table(title, dataset, cols, x, y, w=6, h=6, formats=None):
    formats = formats or {}
    columns = []
    for i, c in enumerate(cols):
        num = c in formats
        col = {"fieldName": c, "displayName": c.replace("_", " "), "title": c.replace("_", " "), "order": 100000 + i,
               "type": "float" if num else "string", "displayAs": "number" if num else "string",
               "alignContent": "right" if num else "left", "visible": True, "allowSearch": False, "allowHTML": False,
               "highlightLinks": False, "useMonospaceFont": False, "preserveWhitespace": False,
               "booleanValues": ["false", "true"], "dateTimeFormat": "YYYY-MM-DD",
               "imageUrlTemplate": "{{ @ }}", "imageTitleTemplate": "{{ @ }}", "imageWidth": "", "imageHeight": "",
               "linkUrlTemplate": "{{ @ }}", "linkTextTemplate": "{{ @ }}", "linkTitleTemplate": "{{ @ }}", "linkOpenInNewTab": True}
        if num:
            col["numberFormat"] = formats[c]
        columns.append(col)
    # v1 tables do not scale "%" formats, so percentages are scaled in the widget query
    pct = [c for c in cols if formats.get(c, "").endswith("%")]
    qcols = [f"{c}=`{c}` * 100" if c in pct else c for c in cols]
    for col in columns:
        if col["fieldName"] in pct:
            col["numberFormat"] = col["numberFormat"][:-1] + '"%"'
    return {"widget": {"name": _id("table"), "queries": query(dataset, qcols),
                       "spec": {"version": 1, "widgetType": "table", "encodings": {"columns": columns},
                                "frame": {"showTitle": True, "title": title}, "allowHTMLByDefault": False,
                                "itemsPerPage": 25, "paginationSize": "default", "invisibleColumns": [],
                                "condensed": True, "withRowNumber": False}},
            "position": pos(x, y, w, h)}


def select_filter(title, field, datasets, x, y, w=2, h=1, multi=False):
    qs, fl = [], []
    for d in datasets:
        qn = f"f_{d}_{field}"
        qs.append({"name": qn, "query": {"datasetName": d, "fields": [{"name": field, "expression": f"`{field}`"},
                                                                       {"name": f"{field}_associativity", "expression": "COUNT_IF(`associative_filter_predicate_group`)"}],
                                         "disaggregated": False}})
        fl.append({"fieldName": field, "displayName": title, "queryName": qn})
    return {"widget": {"name": _id("filter"), "queries": qs,
                       "spec": {"version": 2, "widgetType": "filter-multi-select" if multi else "filter-single-select",
                                "encodings": {"fields": fl}, "frame": {"showTitle": True, "title": title}}},
            "position": pos(x, y, w, h)}


EUR_M = {"type": "number-currency", "currencyCode": "EUR", "abbreviation": "compact", "decimalPlaces": {"type": "max", "places": 1}}
PCT = {"type": "number-percent", "decimalPlaces": {"type": "max", "places": 1}}
X = {"type": "number-plain", "decimalPlaces": {"type": "exact", "places": 2}}


def page(name, title, layout):
    return {"name": name, "displayName": title, "pageType": "PAGE_TYPE_CANVAS", "layout": layout}


def portfolio_dashboard(catalog: str) -> dict:
    pages = [
        page("fund", "Fund overview", [
            text("## Isar Capital Partners Fund III\npowered by **Cosmos OS** | EUR 850m, vintage 2023 | Munich | 4 portfolio companies in Switzerland and Poland | gross figures, synthetic data", 0, 0, 6, 2),
            counter("Gross NAV", "fund_latest", "nav_eur", 0, 2, fmt=EUR_M),
            counter("Paid-in capital", "fund_latest", "paid_in_eur", 1, 2, fmt=EUR_M),
            counter("Distributions", "fund_latest", "distributions_eur", 2, 2, fmt=EUR_M),
            counter("Gross TVPI", "fund_latest", "tvpi", 3, 2, fmt=X),
            counter("DPI", "fund_latest", "dpi", 4, 2, fmt=X),
            counter("Gross IRR", "fund_latest", "gross_irr", 5, 2, fmt=PCT),
            chart("bar", "NAV by portfolio company", "nav_by_portco", "valuation_date", ["fund_nav_eur"], 0, 4, 3, 6, color="portco_name", x_type="temporal", y_fmt=EUR_M, stacked=True),
            chart("bar", "Value creation since entry (fund share)", "value_bridge", "portco_name", ["value_eur"], 3, 4, 3, 6, color="driver", y_fmt=EUR_M,
                  desc="EBITDA growth at entry multiple, multiple change, and net-debt reduction"),
            table("Portfolio at a glance", "portfolio_summary",
                  ["rag", "portco_name", "country", "sector", "latest_month", "ltm_revenue_eur", "ltm_ebitda_eur", "ltm_ebitda_margin", "ebitda_vs_budget",
                   "ebitda_vs_py", "net_leverage", "covenant_headroom", "nav", "moic", "irr", "reporting_channel"], 0, 10, 6, 5,
                  formats={"ltm_revenue_eur": "€0.0,,\"m\"", "ltm_ebitda_eur": "€0.0,,\"m\"", "nav": "€0.0,,\"m\"", "ltm_ebitda_margin": "0.0%",
                           "ebitda_vs_budget": "+0.0%;-0.0%", "ebitda_vs_py": "+0.0%;-0.0%", "covenant_headroom": "0.0%", "net_leverage": "0.00\"x\"",
                           "moic": "0.00\"x\"", "irr": "0.0%"}),
        ]),
        page("monitoring", "Portfolio monitoring", [
            select_filter("Portfolio company", "portco_name", ["pnl_monthly", "covenant_outlook", "covenant_latest"], 0, 0, 2, 1),
            chart("line", "Revenue: actual vs budget vs prior year (EUR)", "pnl_monthly", "month", ["revenue_eur", "budget_revenue_eur", "py_revenue_eur"], 0, 1, 3, 6, x_type="temporal"),
            chart("line", "EBITDA: actual vs budget vs prior year (EUR)", "pnl_monthly", "month", ["ebitda_eur", "budget_ebitda_eur", "py_ebitda_eur"], 3, 1, 3, 6, x_type="temporal"),
            chart("line", "Net leverage covenant: actual and AI forecast", "covenant_outlook", "test_date", ["net_leverage", "threshold"], 0, 7, 3, 6, x_type="temporal",
                  desc="ai_forecast projection of LTM EBITDA and net debt against the facility's step-down schedule"),
            table("Latest covenant tests", "covenant_latest", ["portco_name", "covenant", "test_date", "actual", "threshold", "headroom_pct"], 3, 7, 3, 6,
                  formats={"actual": "0.00", "headroom_pct": "0.0%"}),
            table("Data freshness by source", "freshness", ["portco_name", "reporting_channel", "source", "latest_period", "gl_accounts"], 0, 13, 6, 4),
        ]),
        page("deepdive", "PortCo deep dive", [
            select_filter("Portfolio company", "portco_name", ["kpis", "pnl_monthly"], 0, 0, 2, 1),
            select_filter("KPI", "kpi", ["kpis"], 2, 0, 2, 1),
            chart("line", "Operating KPI trend", "kpis", "month", ["value"], 0, 1, 6, 6, color="kpi", x_type="temporal"),
            chart("line", "EBITDA margin and gross margin", "pnl_monthly", "month", ["ebitda_margin", "gross_margin"], 0, 7, 3, 6, x_type="temporal", y_fmt=PCT),
            chart("bar", "Net debt and cash (EUR)", "pnl_monthly", "month", ["net_debt_eur", "cash_eur"], 3, 7, 3, 6, x_type="temporal", y_fmt=EUR_M),
        ]),
        page("vcp", "Value creation plan", [
            select_filter("Portfolio company", "portco_name", ["vcp", "vcp_tracking"], 0, 0, 2, 1),
            chart("line", "VCP run-rate EBITDA: plan vs realised (EUR k)", "vcp_tracking", "month", ["planned_k", "realised_k"], 0, 1, 3, 6, x_type="temporal"),
            chart("bar", "Target vs realised run-rate EBITDA by initiative (EUR k)", "vcp", "initiative_id", ["target_run_rate_ebitda_eur_k", "realised_run_rate_ebitda_eur_k"], 3, 1, 3, 6),
            table("Initiatives", "vcp", ["status", "portco_name", "initiative_id", "lever", "initiative", "owner", "due_date", "planned_progress", "realised_progress",
                                         "target_run_rate_ebitda_eur_k", "realised_run_rate_ebitda_eur_k"], 0, 7, 6, 7,
                  formats={"planned_progress": "0%", "realised_progress": "0%"}),
        ]),
        page("synergies", "Portfolio synergies", [
            text("### Shared vendors across PortCos\nVendor names from four ERPs resolved to parent groups with `ai_query`; indicative saving assumes 6% from group purchasing.", 0, 0, 6, 1),
            chart("bar", "LTM spend with shared vendor groups (EUR)", "synergies", "vendor_group", ["ltm_spend_eur"], 0, 1, 3, 6, color="portco_name", y_fmt=EUR_M, stacked=True),
            chart("bar", "Indicative procurement saving (EUR)", "synergies", "vendor_group", ["indicative_saving_eur"], 3, 1, 3, 6, color="portco_name", y_fmt=EUR_M, stacked=True),
            table("Vendor spend detail", "synergies", ["vendor_group", "spend_category", "portco_name", "ltm_spend_eur", "indicative_saving_eur", "portcos_using_vendor"], 0, 7, 6, 6,
                  formats={"ltm_spend_eur": "€#,##0", "indicative_saving_eur": "€#,##0"}),
        ]),
    ]
    used = sorted({q["query"]["datasetName"] for p in pages for l in p["layout"] for q in l["widget"].get("queries", [])})
    return {"datasets": [ds(n, catalog) for n in used], "pages": pages}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--catalog", default="isar_hub")
    a = ap.parse_args()
    path = os.path.join(HERE, "portfolio_command_center.lvdash.json")
    with open(path, "w") as f:
        json.dump(portfolio_dashboard(a.catalog), f, indent=1)
    print("wrote", path)


if __name__ == "__main__":
    main()
