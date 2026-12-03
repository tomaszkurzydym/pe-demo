"""Generate the full synthetic dataset into datagen/out/.

    python datagen/generate.py            # writes CSV, XLSX and PDF files

Layout of datagen/out/:
  portco/alpen/*, portco/wisla/*   -> loaded into the PortCo environment (Env B) catalogs
  landing/matterhorn/**            -> CSV exports picked up by Auto Loader in the hub
  landing/mazury/**                -> Day-1 Excel workbook + PDF board packs
  landing/boardpacks/*.pdf         -> quarterly board packs (Copilot knowledge base)
  reference/*.csv                  -> fund / deal reference data owned by the PE hub
"""
from __future__ import annotations

import os
import shutil
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from faker import Faker

import boardpacks
import financials as fin
from model import (ALPEN_COA, DEMO_TODAY, FUND, LAST_ACTUAL_MONTH, MATTERHORN_COA, MAZURY_LINES, PORTCO_BY_ID, PORTCOS,
                   WISLA_COA, fx_table, months, rng_for, std_coa_df)

OUT = Path(__file__).parent / "out"


def _w(df: pd.DataFrame, rel: str) -> None:
    p = OUT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(p, index=False)


def split_local(std: pd.DataFrame, det: pd.DataFrame, pid: str, coa: list) -> pd.DataFrame:
    r = rng_for(f"split:{pid}")
    rows = []
    det_i = det[det.portco_id == pid].set_index("month")
    s = std[std.portco_id == pid]
    for (m, acct), amt in s.set_index(["month", "std_account"])["amount_local"].items():
        lines = [c for c in coa if c[2] == acct]
        if pid == "MATTERHORN" and acct == "REV":
            vals = [det_i.loc[m, "_rev_sub"], det_i.loc[m, "_rev_ps"]]
        else:
            shares = np.array([c[3] for c in lines], dtype=float)
            if len(lines) > 1:
                shares = shares * (1 + r.normal(0, .03, len(shares)))
                shares = shares / shares.sum()
            vals = list(shares * amt)
        for c, v in zip(lines, vals):
            rows.append({"account_no": c[0], "account_name": c[1], "period": m.strftime("%Y-%m"), "amount": round(float(v), 2)})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- vendors (AP spend) with cross-PortCo overlap

VENDORS = {
    "ALPEN": [("DHL Express (Schweiz) AG", "DHL Group", "Freight & parcel", "COGS", .16),
              ("Planzer Transport AG", "Planzer", "Freight & parcel", "COGS", .22),
              ("Shell (Switzerland) AG", "Shell", "Fuel & energy", "COGS", .14),
              ("Smurfit Westrock Schweiz AG", "Smurfit Westrock", "Packaging", "COGS", .05),
              ("Adecco Human Resources AG", "Adecco Group", "Temporary staffing", "PERS", .07),
              ("Allianz Suisse Versicherungs-Gesellschaft AG", "Allianz", "Insurance", "SGA", .18),
              ("Microsoft Schweiz GmbH", "Microsoft", "Software & cloud", "SGA", .08),
              ("SAP (Schweiz) AG", "SAP", "Software & cloud", "SGA", .10),
              ("Swisscom (Schweiz) AG", "Swisscom", "Telecom", "SGA", .05)],
    "WISLA": [("Dentsply Sirona Polska Sp. z o.o.", "Dentsply Sirona", "Clinical consumables", "COGS", .22),
              ("Henry Schein Polska Sp. z o.o.", "Henry Schein", "Clinical consumables", "COGS", .16),
              ("Laboratorium Protetyczne Lux-Dent", "Lux-Dent", "Dental lab", "COGS", .30),
              ("TU Allianz Polska S.A.", "Allianz", "Insurance", "SGA", .09),
              ("Microsoft Ireland Operations Ltd", "Microsoft", "Software & cloud", "SGA", .05),
              ("Adecco Poland Sp. z o.o.", "Adecco Group", "Temporary staffing", "PERS", .03),
              ("Orange Polska S.A.", "Orange", "Telecom", "SGA", .04),
              ("Amazon Web Services EMEA SARL", "Amazon Web Services", "Software & cloud", "SGA", .04)],
    "MATTERHORN": [("Amazon Web Services EMEA SARL", "Amazon Web Services", "Software & cloud", "COGS", .62),
                   ("Microsoft Ireland Operations Ltd", "Microsoft", "Software & cloud", "SGA", .09),
                   ("Salesforce.com Germany GmbH", "Salesforce", "Software & cloud", "SGA", .12),
                   ("Allianz Suisse Versicherungs-Gesellschaft AG", "Allianz", "Insurance", "SGA", .04),
                   ("Swisscom (Schweiz) AG", "Swisscom", "Telecom", "SGA", .02),
                   ("DHL Express (Schweiz) AG", "DHL Group", "Freight & parcel", "SGA", .01)],
    "MAZURY": [("Barry Callebaut Polska Sp. z o.o.", "Barry Callebaut", "Cocoa & ingredients", "COGS", .14),
               ("Krajowa Spółka Cukrowa S.A.", "KSC", "Cocoa & ingredients", "COGS", .12),
               ("Smurfit Westrock Polska Sp. z o.o.", "Smurfit Westrock", "Packaging", "COGS", .09),
               ("DHL Parcel Polska Sp. z o.o.", "DHL Group", "Freight & parcel", "SGA", .10),
               ("Raben Logistics Polska Sp. z o.o.", "Raben", "Freight & parcel", "SGA", .14),
               ("ORLEN S.A.", "Orlen", "Fuel & energy", "COGS", .05),
               ("TU Allianz Polska S.A.", "Allianz", "Insurance", "SGA", .03),
               ("SAP Polska Sp. z o.o.", "SAP", "Software & cloud", "SGA", .03),
               ("Adecco Poland Sp. z o.o.", "Adecco Group", "Temporary staffing", "PERS", .06),
               ("Microsoft Ireland Operations Ltd", "Microsoft", "Software & cloud", "SGA", .01)],
}


def ap_spend(std: pd.DataFrame, pid: str) -> pd.DataFrame:
    r = rng_for(f"ap:{pid}")
    s = std[std.portco_id == pid].set_index(["month", "std_account"])["amount_local"]
    rows = []
    for m in sorted(std[std.portco_id == pid].month.unique()):
        for name, _grp, cat, line, share in VENDORS[pid]:
            amt = s.get((m, line), 0.0) * share * (1 + r.normal(0, .08))
            n_inv = max(1, int(r.poisson(6)))
            rows.append({"vendor_name": name, "spend_category": cat, "period": m.strftime("%Y-%m"),
                         "invoice_count": n_inv, "amount": round(amt, 2)})
    return pd.DataFrame(rows)


def vendor_master() -> pd.DataFrame:
    rows = []
    for pid, vs in VENDORS.items():
        for name, grp, cat, _l, _s in vs:
            rows.append({"portco_id": pid, "vendor_name": name, "vendor_group_truth": grp, "spend_category": cat})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- customers (Clean Room overlap)

SWISS_RETAIL = [("Coop Genossenschaft", "CHE-116.320.010", "Basel"), ("Migros-Genossenschafts-Bund", "CHE-105.829.940", "Zurich"),
                ("Aldi Suisse AG", "CHE-113.481.640", "Schwarzenbach"), ("Lidl Schweiz DL AG", "CHE-112.413.660", "Weinfelden"),
                ("Denner AG", "CHE-101.459.020", "Zurich"), ("Volg Konsumwaren AG", "CHE-105.940.110", "Winterthur"),
                ("Manor AG", "CHE-102.383.880", "Basel"), ("Spar Handels AG", "CHE-107.802.330", "St. Gallen"),
                ("Valora Schweiz AG", "CHE-105.811.250", "Muttenz"), ("Globus AG", "CHE-109.765.120", "Zurich"),
                ("Landi Schweiz AG", "CHE-102.916.420", "Dotzigen")]


def customers() -> tuple[pd.DataFrame, pd.DataFrame]:
    r = rng_for("customers")
    fk = Faker("de_CH")
    fk.seed_instance(7)
    alpen = []
    for name, uid, city in SWISS_RETAIL[:9]:
        alpen.append({"customer_name": name, "company_reg_id": uid, "country": "CH", "city": city, "segment": "Retail & FMCG",
                      "ltm_revenue_chf": round(r.uniform(2.5e6, 14e6), -3)})
    for i in range(110):
        nm = fk.company()
        alpen.append({"customer_name": nm, "company_reg_id": f"CHE-{r.integers(100, 999)}.{r.integers(100, 999)}.{r.integers(100, 999)}",
                      "country": "CH", "city": fk.city(), "segment": r.choice(["Industrial", "Pharma & Life Sciences", "E-commerce", "Retail & FMCG"]),
                      "ltm_revenue_chf": round(r.lognormal(np.log(6e5), .9), -3)})
    fp = Faker("pl_PL")
    fp.seed_instance(8)
    mazury = []
    for name, uid, city in SWISS_RETAIL[2:11]:
        mazury.append({"customer_name": name.upper().replace(" AG", "").replace("-GENOSSENSCHAFTS-BUND", " SCHWEIZ"),
                       "company_reg_id": uid, "country": "CH", "channel": "Export - Switzerland",
                       "ltm_revenue_pln": round(r.uniform(3e6, 18e6), -3), "current_3pl": r.choice(["Raben", "DHL Freight", "Planzer"])})
    for name in ["Jeronimo Martins Polska S.A. (Biedronka)", "Lidl Polska Sklepy Spożywcze Sp. z o.o.", "Carrefour Polska Sp. z o.o.",
                 "Dino Polska S.A.", "Żabka Polska Sp. z o.o.", "Auchan Polska Sp. z o.o.", "Kaufland Polska Markety Sp. z o.o."]:
        mazury.append({"customer_name": name, "company_reg_id": f"PL{r.integers(1000000000, 9999999999)}", "country": "PL",
                       "channel": "Modern trade PL", "ltm_revenue_pln": round(r.uniform(15e6, 70e6), -3), "current_3pl": "Raben"})
    for i in range(60):
        mazury.append({"customer_name": fp.company(), "company_reg_id": f"PL{r.integers(1000000000, 9999999999)}",
                       "country": r.choice(["PL", "PL", "PL", "DE", "CZ", "SK", "LT"]), "channel": r.choice(["Wholesale", "Traditional trade", "Export - EU"]),
                       "ltm_revenue_pln": round(r.lognormal(np.log(1.2e6), .8), -3), "current_3pl": r.choice(["Raben", "DHL Freight", "own fleet"])})
    return pd.DataFrame(alpen), pd.DataFrame(mazury)


# ---------------------------------------------------------------- Alpen daily shipments

def alpen_shipments(ops: pd.DataFrame) -> pd.DataFrame:
    r = rng_for("alpen_daily")
    rows = []
    a = ops[ops.portco_id == "ALPEN"].set_index("month")
    last = a.iloc[-1]
    for m in list(a.index) + [date(2026, 12, 1)]:
        row = a.loc[m] if m in a.index else last
        nxt = (pd.Timestamp(m) + pd.offsets.MonthBegin(1)).date()
        days = [m + timedelta(d) for d in range((nxt - m).days)]
        if m == date(2026, 12, 1):
            days = [d for d in days if d < DEMO_TODAY]
        wts = np.array([0.35 if d.weekday() == 6 else 0.6 if d.weekday() == 5 else 1.0 for d in [m + timedelta(k) for k in range((nxt - m).days)]])
        per = row["shipments"] / wts.sum()
        for d in days:
            wt = 0.35 if d.weekday() == 6 else 0.6 if d.weekday() == 5 else 1.0
            n = int(per * wt * (1 + r.normal(0, .04)))
            otif = min(.995, row["on_time_in_full_pct"] / 100 + r.normal(0, .006))
            on = int(n * otif)
            rows.append({"ship_date": d, "site": r.choice(["Basel", "Pratteln", "Zurich-Airport", "Lausanne"], p=[.4, .25, .2, .15]),
                         "shipments": n, "on_time_in_full": on, "late_or_incomplete": n - on,
                         "revenue_chf": round(n * row["cost_per_shipment_chf"] / .82, 2)})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- Wisla patients (PII, for masking demo)

def wisla_patients(n: int = 6000) -> pd.DataFrame:
    fp = Faker("pl_PL")
    fp.seed_instance(11)
    r = rng_for("patients")
    rows = []
    for i in range(n):
        sex = r.choice(["F", "M"])
        first = fp.first_name_female() if sex == "F" else fp.first_name_male()
        last = fp.last_name_female() if sex == "F" else fp.last_name_male()
        rows.append({"patient_id": f"WP-{100000 + i}", "first_name": first, "last_name": last, "pesel": fp.pesel(),
                     "phone": fp.phone_number(), "email": f"{first}.{last}{i % 97}@example.pl".lower().replace("ł", "l").replace("ś", "s").replace("ż", "z").replace("ó", "o").replace("ą", "a").replace("ę", "e").replace("ć", "c").replace("ń", "n").replace("ź", "z"),
                     "home_clinic": f"WDG-{r.integers(1, 47):02d}", "first_visit": fp.date_between(date(2018, 1, 1), date(2026, 10, 1)),
                     "lifetime_value_pln": round(r.lognormal(np.log(2400), .9), 2), "treatment_plan_open": bool(r.random() < .22)})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- reference: covenants, VCP, valuations

def covenant_table() -> pd.DataFrame:
    rows = []
    for pid, (steps, icr) in fin.COVENANTS.items():
        for i, (d, lev) in enumerate(steps):
            to = steps[i + 1][0] - timedelta(days=1) if i + 1 < len(steps) else date(2030, 12, 31)
            rows.append({"portco_id": pid, "covenant": "Max net leverage (Net debt / LTM EBITDA)", "metric": "net_leverage",
                         "threshold": lev, "direction": "max", "effective_from": d, "effective_to": to, "test_frequency": "Quarterly"})
        rows.append({"portco_id": pid, "covenant": "Min interest cover (LTM EBITDA / LTM interest)", "metric": "interest_cover",
                     "threshold": icr, "direction": "min", "effective_from": steps[0][0], "effective_to": date(2030, 12, 31), "test_frequency": "Quarterly"})
    return pd.DataFrame(rows)


VCP = [
    ("ALPEN", "VCP-A1", "Procurement", "Subcontractor rate card re-tender (road freight)", "Reto Keller", 1800, date(2024, 1, 1), date(2025, 6, 30), 1.05),
    ("ALPEN", "VCP-A2", "Digital & AI", "AI route optimisation across Basel & Zurich hubs", "Markus Weber", 2400, date(2024, 6, 1), date(2026, 6, 30), .92),
    ("ALPEN", "VCP-A3", "Commercial", "Pharma cold-chain offering", "Reto Keller", 1500, date(2025, 1, 1), date(2026, 12, 31), .64),
    ("WISLA", "VCP-W1", "Buy-and-build", "Add-on clinic acquisitions (18 clinics)", "Piotr Nowak", 9500, date(2023, 12, 1), date(2026, 12, 31), .71),
    ("WISLA", "VCP-W2", "Pricing", "Implant & aligner price harmonisation", "Piotr Nowak", 1600, date(2024, 9, 1), date(2025, 12, 31), .88),
    ("WISLA", "VCP-W3", "Operations", "Dentist scheduling & chair utilisation", "Dr. Anna Lewandowska", 2100, date(2025, 3, 1), date(2026, 9, 30), .38),
    ("WISLA", "VCP-W4", "Procurement", "Group purchasing for clinical consumables", "Dr. Anna Lewandowska", 900, date(2025, 6, 1), date(2026, 12, 31), .55),
    ("MATTERHORN", "VCP-M1", "Commercial", "Enterprise sales motion & partner channel", "Sabine Meier", 2600, date(2024, 6, 1), date(2026, 12, 31), .72),
    ("MATTERHORN", "VCP-M2", "Customer success", "SMB retention programme (onboarding + health scores)", "Sabine Meier", 1400, date(2025, 6, 1), date(2026, 6, 30), .12),
    ("MATTERHORN", "VCP-M3", "Pricing", "Usage-based pricing tier", "Markus Weber", 1100, date(2025, 9, 1), date(2027, 3, 31), .20),
    ("MAZURY", "VCP-Z1", "Procurement", "Cocoa hedging policy & forward buying", "Magdalena Zielinska", 3200, date(2026, 11, 1), date(2027, 12, 31), 0.0),
    ("MAZURY", "VCP-Z2", "Commercial", "Swiss export expansion via Alpen Logistik", "Dr. Anna Lewandowska", 1900, date(2026, 11, 1), date(2027, 12, 31), 0.0),
    ("MAZURY", "VCP-Z3", "Operations", "OEE programme Olsztyn plant", "Magdalena Zielinska", 1500, date(2026, 11, 1), date(2027, 9, 30), 0.0),
    ("ALPEN", "VCP-X1", "Portfolio synergy", "Portfolio-wide insurance & software procurement", "Markus Weber", 1200, date(2026, 11, 1), date(2027, 6, 30), 0.0),
]


def vcp_tables() -> tuple[pd.DataFrame, pd.DataFrame]:
    r = rng_for("vcp")
    init, track = [], []
    asof = LAST_ACTUAL_MONTH
    for pid, iid, lever, name, owner, target_k, start, due, completion in VCP:
        dur = max(1, (due.year - start.year) * 12 + due.month - start.month)
        elapsed = max(0, (asof.year - start.year) * 12 + asof.month - start.month)
        planned = min(1.0, elapsed / dur)
        status = ("Not started" if completion == 0 else "Delivered" if completion >= 1 else
                  "At risk" if completion < planned - .25 else "Behind" if completion < planned - .1 else "On track")
        init.append({"initiative_id": iid, "portco_id": pid, "lever": lever, "initiative": name, "owner": owner,
                     "target_run_rate_ebitda_eur_k": target_k, "start_date": start, "due_date": due, "status": status,
                     "planned_progress_pct": round(planned * 100), "realised_progress_pct": round(completion * 100),
                     "realised_run_rate_ebitda_eur_k": round(target_k * completion)})
        for m in months(start, asof):
            e = (m.year - start.year) * 12 + m.month - start.month
            frac_p = min(1.0, e / dur)
            frac_a = min(completion, completion * e / max(1, elapsed)) if elapsed else 0
            track.append({"initiative_id": iid, "month": m, "planned_run_rate_eur_k": round(target_k * frac_p),
                          "realised_run_rate_eur_k": round(target_k * frac_a * (1 + r.normal(0, .03)))})
    return pd.DataFrame(init), pd.DataFrame(track)


def xirr(cfs: list[tuple[date, float]]) -> float | None:
    if not cfs or all(v >= 0 for _, v in cfs) or all(v <= 0 for _, v in cfs):
        return None
    t0 = cfs[0][0]

    def npv(rate):
        return sum(v / (1 + rate) ** ((d - t0).days / 365.0) for d, v in cfs)
    lo, hi = -0.95, 10.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if npv(mid) > 0:
            lo = mid
        else:
            hi = mid
    return round(mid, 4)


MULT_PATH = {"ALPEN": (10.0, 11.2), "WISLA": (13.5, 12.6), "MATTERHORN": (22.0, 17.5), "MAZURY": (8.5, 8.5)}


def valuations(std: pd.DataFrame, fx: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    w = std.pivot_table(index=["portco_id", "month"], columns="std_account", values="amount_local").reset_index()
    w["ebitda"] = w.REV - w.COGS - w.PERS - w.RENT - w.SGA
    fxa = fx.set_index(["month", "currency"])
    out, cash_flows = [], []
    for p in PORTCOS:
        x = w[w.portco_id == p.portco_id].sort_values("month").reset_index(drop=True)
        x["ltm_ebitda"] = x.ebitda.rolling(12, min_periods=1).sum() * 12 / x.ebitda.rolling(12, min_periods=1).count()
        qends = [d.date() for d in pd.date_range(p.entry_date, date(2026, 9, 30), freq="QE")]
        entry_m = date(p.entry_date.year, p.entry_date.month, 1)
        e = x[x.month == entry_m].iloc[0]
        rate_e = fxa.loc[(entry_m, p.currency), "eur_per_unit_eom"]
        ev0 = e.ltm_ebitda * p.entry_ev_multiple * rate_e
        nd0 = (e.DEBT - e.CASH) * rate_e
        eq0 = (ev0 - nd0) * p.ownership_pct
        flows = [(p.entry_date, -eq0)]
        cash_flows.append({"portco_id": p.portco_id, "flow_date": p.entry_date, "flow_type": "Capital call - initial investment", "amount_eur": round(-eq0, 2)})
        if p.portco_id == "WISLA":
            for dd, amt in fin.DEBT["WISLA"][3]:
                rate = fxa.loc[(dd, "PLN"), "eur_per_unit_eom"]
                inj = amt * .35 * rate * p.ownership_pct
                fd = dd + timedelta(days=14)
                flows.append((fd, -inj))
                cash_flows.append({"portco_id": "WISLA", "flow_date": fd, "flow_type": "Capital call - add-on equity", "amount_eur": round(-inj, 2)})
        if p.portco_id == "ALPEN":
            fd = date(2025, 12, 15)
            flows.append((fd, 14.0e6))
            cash_flows.append({"portco_id": "ALPEN", "flow_date": fd, "flow_type": "Distribution - dividend recap", "amount_eur": 14.0e6})
        m0, m1 = MULT_PATH[p.portco_id]
        rows_q = [(p.entry_date, None)] + [(q, q) for q in qends if q > p.entry_date]
        n = max(1, len(rows_q) - 1)
        for i, (q, _) in enumerate(rows_q):
            qm = date(q.year, q.month, 1)
            xr = x[x.month == qm].iloc[0]
            rate = fxa.loc[(qm, p.currency), "eur_per_unit_eom"]
            mult = p.entry_ev_multiple if i == 0 else m0 + (m1 - m0) * i / n
            ltm_eur = xr.ltm_ebitda * rate
            ev = ltm_eur * mult
            nd = (xr.DEBT - xr.CASH) * rate
            eq = max(0.0, ev - nd)
            nav = eq * p.ownership_pct
            invested = -sum(v for d, v in flows if d <= q and v < 0)
            dist = sum(v for d, v in flows if d <= q and v > 0)
            irr = xirr([(d, v) for d, v in flows if d <= q] + [(q, nav)]) if i > 0 else None
            out.append({"portco_id": p.portco_id, "valuation_date": q, "is_entry": i == 0, "ltm_ebitda_eur": round(ltm_eur, 2),
                        "ev_multiple": round(mult, 2), "enterprise_value_eur": round(ev, 2), "net_debt_eur": round(nd, 2),
                        "equity_value_100pct_eur": round(eq, 2), "ownership_pct": p.ownership_pct, "fund_nav_eur": round(nav, 2),
                        "invested_capital_eur": round(invested, 2), "realised_proceeds_eur": round(dist, 2),
                        "gross_moic": round((nav + dist) / invested, 3) if invested else None, "gross_irr": irr})
    return pd.DataFrame(out), pd.DataFrame(cash_flows)


def fund_performance(val: pd.DataFrame, cf: pd.DataFrame) -> pd.DataFrame:
    """Fund-level gross NAV, TVPI, DPI and IRR per quarter-end across all PortCos."""
    flows = [(r.flow_date, r.amount_eur) for r in cf.itertuples()]
    rows = []
    for q in sorted(val[~val.is_entry].valuation_date.unique()):
        v = val[val.valuation_date == q]
        nav = v.fund_nav_eur.sum()
        f = sorted((d, a) for d, a in flows if d <= q)
        paid_in = -sum(a for _, a in f if a < 0)
        dist = sum(a for _, a in f if a > 0)
        rows.append({"fund_id": FUND["fund_id"], "valuation_date": q, "portcos": len(v), "nav_eur": round(nav, 2),
                     "paid_in_eur": round(paid_in, 2), "distributions_eur": round(dist, 2),
                     "tvpi": round((nav + dist) / paid_in, 3), "dpi": round(dist / paid_in, 3),
                     "gross_irr": xirr(f + [(q, nav)])})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- Mazury Day-1 workbook (messy, Polish)

def mazury_workbook(std: pd.DataFrame, det: pd.DataFrame, bud: pd.DataFrame, ops: pd.DataFrame, ap: pd.DataFrame, cust: pd.DataFrame) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    r = rng_for("mazury_xlsx")
    s = std[std.portco_id == "MAZURY"].pivot_table(index="month", columns="std_account", values="amount_local")
    d = det[det.portco_id == "MAZURY"].set_index("month")
    ms = list(s.index)
    wb = Workbook()
    ws = wb.active
    ws.title = "RZiS i bilans"
    ws["A1"] = "Mazury Foods S.A. - Sprawozdanie zarządcze (dane miesięczne, tys. PLN)"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = "Przygotował: Dział Kontrolingu, Olsztyn. Dane niebadane. Wersja dla inwestora (data room)."
    ws["A3"] = "Uwaga: od 2025-03 zmiana prezentacji kosztów transportu (przeniesione z kosztów ogólnych)."
    ws.cell(5, 1, "Pozycja")
    for j, m in enumerate(ms):
        c = ws.cell(5, 2 + j, m.strftime("%b %Y"))
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDEBF7")
    lines = []
    for label, acct, share in MAZURY_LINES:
        vals = []
        for m in ms:
            if acct == "COGS":
                key = {"Koszt surowców - kakao i półprodukty kakaowe": "_cocoa", "Koszt surowców - cukier, mleko w proszku, pozostałe": "_other_raw",
                       "Opakowania": "_pack", "Energia i media produkcyjne": "_energy"}[label]
                v = d.loc[m, key]
            else:
                v = s.loc[m, acct] * share
            vals.append(v)
        lines.append((label, acct, vals))
    row = 6
    sections = {"REV": "A. PRZYCHODY", "COGS": "B. KOSZT WŁASNY SPRZEDAŻY", "PERS": "C. KOSZTY OPERACYJNE", "DA": "D. POZOSTAŁE",
                "CASH": "E. BILANS (stan na koniec miesiąca)", "CAPEX": "F. PRZEPŁYWY"}
    for label, acct, vals in lines:
        if acct in sections:
            ws.cell(row, 1, sections[acct]).font = Font(bold=True, italic=True)
            row += 1
        ws.cell(row, 1, "   " + label)
        for j, v in enumerate(vals):
            ws.cell(row, 2 + j, round(v / 1000, 1))
        row += 1
        if acct == "COGS" and label.startswith("Energia"):
            ws.cell(row, 1, "Zysk brutto na sprzedaży (formuła)").font = Font(bold=True)
            row += 1
    ws.column_dimensions["A"].width = 58
    ws2 = wb.create_sheet("Budżet 2026")
    ws2["A1"] = "Budżet 2026 zatwierdzony przez Zarząd (tys. PLN)"
    ws2["A1"].font = Font(bold=True)
    b = bud[(bud.portco_id == "MAZURY") & (pd.to_datetime(bud.month).dt.year == 2026)].pivot_table(index="std_account", columns="month", values="budget_local")
    labels = {"REV": "Przychody netto", "COGS": "Koszt własny sprzedaży", "PERS": "Wynagrodzenia z narzutami", "RENT": "Czynsze", "SGA": "Pozostałe koszty operacyjne"}
    for j, m in enumerate(b.columns):
        ws2.cell(3, 2 + j, pd.Timestamp(m).strftime("%m/%Y")).font = Font(bold=True)
    for i, k in enumerate(["REV", "COGS", "PERS", "RENT", "SGA"]):
        ws2.cell(4 + i, 1, labels[k])
        for j, m in enumerate(b.columns):
            ws2.cell(4 + i, 2 + j, round(b.loc[k, m] / 1000, 1))
    ws2.column_dimensions["A"].width = 32
    ws3 = wb.create_sheet("KPI operacyjne")
    o = ops[ops.portco_id == "MAZURY"]
    ws3.append(["Miesiąc", "Wolumen (t)", "Cena kakao (EUR/t, ICE)", "OEE %", "Marża brutto %", "Udział eksportu %", "Aktywne SKU"])
    for _, x in o.iterrows():
        ws3.append([x.month.strftime("%Y-%m"), x.volume_tonnes, x.cocoa_price_eur_per_t, x.oee_pct, x.gross_margin_pct, x.export_share_pct, x.active_skus])
    ws4 = wb.create_sheet("Dostawcy LTM")
    ws4.append(["Dostawca", "Kategoria", "Wydatki LTM (PLN)", "Liczba faktur"])
    ltm = ap[ap.period >= "2025-12"].groupby(["vendor_name", "spend_category"]).agg(amount=("amount", "sum"), n=("invoice_count", "sum")).reset_index()
    for _, x in ltm.iterrows():
        ws4.append([x.vendor_name, x.spend_category, round(x.amount, 2), int(x.n)])
    ws5 = wb.create_sheet("Odbiorcy")
    ws5.append(list(cust.columns))
    for _, x in cust.iterrows():
        ws5.append(list(x.values))
    for w_ in [ws4, ws5]:
        w_.column_dimensions["A"].width = 48
    p = OUT / "landing/mazury/excel/Mazury_Foods_sprawozdania_zarzadcze_2024-2026.xlsx"
    p.parent.mkdir(parents=True, exist_ok=True)
    wb.save(p)


# ---------------------------------------------------------------- main

def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    fx = fx_table()
    b = fin.build()
    std, det, ops, subs = b["std"], b["detail"], b["ops"], b["subs"]
    bud = fin.budgets(std)

    # ---- PortCo environment (Env B) source tables
    _w(split_local(std, det, "ALPEN", ALPEN_COA).assign(entity="Alpen Logistik AG", currency="CHF"), "portco/alpen/gl_monthly.csv")
    _w(bud[bud.portco_id == "ALPEN"].drop(columns="portco_id"), "portco/alpen/budget_monthly.csv")
    _w(alpen_shipments(ops), "portco/alpen/shipments_daily.csv")
    _w(ops[ops.portco_id == "ALPEN"].dropna(axis=1).drop(columns="portco_id"), "portco/alpen/kpi_monthly.csv")
    _w(ap_spend(std, "ALPEN"), "portco/alpen/ap_spend_monthly.csv")
    alpen_c, mazury_c = customers()
    _w(alpen_c, "portco/alpen/customers.csv")

    _w(split_local(std, det, "WISLA", WISLA_COA).assign(entity="Wisla Dental Group sp. z o.o.", currency="PLN"), "portco/wisla/gl_monthly.csv")
    _w(bud[bud.portco_id == "WISLA"].drop(columns="portco_id"), "portco/wisla/budget_monthly.csv")
    _w(ops[ops.portco_id == "WISLA"].dropna(axis=1).drop(columns="portco_id"), "portco/wisla/clinic_kpi_monthly.csv")
    _w(ap_spend(std, "WISLA"), "portco/wisla/ap_spend_monthly.csv")
    _w(wisla_patients(), "portco/wisla/patients.csv")

    # ---- Matterhorn CSV exports (hub landing)
    mh = split_local(std, det, "MATTERHORN", MATTERHORN_COA)
    for per, g in mh.groupby("period"):
        _w(g.rename(columns={"account_no": "Konto", "account_name": "Bezeichnung", "period": "Periode", "amount": "Saldo_CHF"}),
           f"landing/matterhorn/gl/abacus_gl_export_{per}.csv")
    subs = subs.assign(period=pd.to_datetime(subs.month).dt.strftime("%Y-%m")).drop(columns="month")
    for per, g in subs.groupby("period"):
        _w(g, f"landing/matterhorn/subscriptions/stripe_mrr_{per}.csv")
    _w(bud[bud.portco_id == "MATTERHORN"].drop(columns="portco_id"), "landing/matterhorn/budget/budget_fy2025_fy2026.csv")
    _w(ap_spend(std, "MATTERHORN"), "landing/matterhorn/ap/ap_spend_monthly.csv")

    # ---- Mazury Day-1
    mazury_workbook(std, det, bud, ops, ap_spend(std, "MAZURY"), mazury_c)

    # ---- reference data
    dim = pd.DataFrame([{k: v for k, v in p.__dict__.items() if k != "extra"} for p in PORTCOS])
    dim["fund_id"] = FUND["fund_id"]
    _w(dim, "reference/dim_portco.csv")
    _w(pd.DataFrame([FUND]), "reference/dim_fund.csv")
    _w(fx, "reference/fx_rates.csv")
    _w(std_coa_df(), "reference/std_coa.csv")
    seed = []
    for pid, coa in [("ALPEN", ALPEN_COA), ("WISLA", WISLA_COA), ("MATTERHORN", MATTERHORN_COA)]:
        for c in coa:
            seed.append({"portco_id": pid, "local_account": c[0], "local_account_name": c[1], "std_account": c[2], "confidence": 1.0,
                         "method": "Approved mapping (onboarding 2024)", "status": "APPROVED", "approved_by": "finance.ops@isar-capital.example"})
    _w(pd.DataFrame(seed), "reference/coa_mapping_approved.csv")
    _w(covenant_table(), "reference/covenants.csv")
    vi, vt = vcp_tables()
    _w(vi, "reference/vcp_initiatives.csv")
    _w(vt, "reference/vcp_tracking_monthly.csv")
    val, cf = valuations(std, fx)
    _w(val, "reference/valuation_quarterly.csv")
    _w(cf, "reference/fund_cash_flows.csv")
    _w(fund_performance(val, cf), "reference/fund_performance_quarterly.csv")
    _w(vendor_master(), "reference/vendor_truth_for_tests.csv")
    _w(pd.DataFrame([
        {"user_email": "partner@isar-capital.example", "persona": "Managing Partner", "portco_id": "*", "can_see_pii": False},
        {"user_email": "op.partner@isar-capital.example", "persona": "Operating Partner", "portco_id": "*", "can_see_pii": False},
        {"user_email": "healthcare.deal@isar-capital.example", "persona": "Deal team lead (Healthcare & Consumer)", "portco_id": "WISLA", "can_see_pii": False},
        {"user_email": "healthcare.deal@isar-capital.example", "persona": "Deal team lead (Healthcare & Consumer)", "portco_id": "MAZURY", "can_see_pii": False},
    ]), "reference/access_policy.csv")

    # ---- board packs (PDF)
    boardpacks.write_all(OUT, std, ops, subs, bud, fx, val)
    n = sum(1 for _ in OUT.rglob("*") if _.is_file())
    print(f"wrote {n} files to {OUT}")


if __name__ == "__main__":
    main()
