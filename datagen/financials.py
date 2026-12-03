"""Monthly standard-line financials per PortCo (local currency), with planted storylines."""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from model import FIRST_MONTH, LAST_ACTUAL_MONTH, PORTCO_BY_ID, cocoa_price, months, rng_for

FORECAST_END = date(2027, 12, 1)


def _t(m: date) -> int:
    return (m.year - 2023) * 12 + m.month - 1


def _lerp(m: date, pts: list[tuple[date, float]]) -> float:
    t = _t(m)
    pts = [(_t(d), v) for d, v in pts]
    if t <= pts[0][0]:
        return pts[0][1]
    for (a, va), (b, vb) in zip(pts, pts[1:]):
        if a <= t <= b:
            return va + (vb - va) * (t - a) / (b - a)
    return pts[-1][1]


# ---------------------------------------------------------------- Alpen Logistik (CHF): steady outperformer

def alpen_month(m: date, r) -> dict:
    t = _t(m)
    season = {1: .9, 2: .92, 3: 1.0, 4: .98, 5: 1.0, 6: 1.0, 7: .95, 8: .96, 9: 1.02, 10: 1.05, 11: 1.12, 12: 1.1}[m.month]
    rev = 14.2e6 * (1.0062 ** t) * season * (1 + r.normal(0, .012))
    cogs_pct = _lerp(m, [(date(2023, 1, 1), .515), (date(2024, 6, 1), .505), (date(2026, 11, 1), .482)])
    pers_pct = _lerp(m, [(date(2023, 1, 1), .285), (date(2026, 11, 1), .272)])
    return {
        "REV": rev, "COGS": rev * cogs_pct * (1 + r.normal(0, .01)), "PERS": rev * pers_pct * (1 + r.normal(0, .006)),
        "RENT": 0.72e6 * (1.002 ** t), "SGA": rev * .046 * (1 + r.normal(0, .03)),
        "DA": 0.62e6 + 2500 * t, "FIN": 0.0, "TAX": 0.0, "CAPEX": 0.55e6 * (1 + r.normal(0, .25)),
        "_dso": 48 + r.normal(0, 1.5), "_dio": 6, "_dpo": 38 + r.normal(0, 1.5),
    }


def alpen_ops(m: date, rev: float, r) -> dict:
    shipments = rev / (12.9 * (1.002 ** _t(m)))
    otif = _lerp(m, [(date(2023, 1, 1), .935), (date(2025, 1, 1), .952), (date(2026, 11, 1), .968)]) + r.normal(0, .004)
    return {"shipments": round(shipments), "on_time_in_full_pct": round(min(otif, .995) * 100, 2),
            "cost_per_shipment_chf": round(rev * .82 / shipments, 2),
            "warehouse_utilisation_pct": round(_lerp(m, [(date(2023, 1, 1), 78), (date(2026, 11, 1), 88)]) + r.normal(0, 1.2), 1),
            "fleet_km_k": round(shipments * 0.0185, 1)}


# ---------------------------------------------------------------- Wisla Dental (PLN): leverage creep, covenant risk

WISLA_CLINIC_STEPS = [(date(2023, 1, 1), 28), (date(2023, 12, 1), 31), (date(2024, 4, 1), 34), (date(2024, 9, 1), 37),
                      (date(2025, 2, 1), 40), (date(2025, 7, 1), 42), (date(2025, 12, 1), 44), (date(2026, 5, 1), 46)]


def wisla_clinics(m: date) -> tuple[int, float]:
    """(number of clinics, ramp-weighted effective clinics)."""
    n, eff = 0, 0.0
    prev = 0
    for d, c in WISLA_CLINIC_STEPS:
        if d <= m:
            added = c - prev
            age = _t(m) - _t(d)
            ramp = 1.0 if prev == 0 else min(1.0, 0.62 + 0.38 * age / 18)  # slower ramp than the 12-month plan
            eff += added * ramp
            n = c
            prev = c
    return n, eff


def wisla_month(m: date, r) -> dict:
    t = _t(m)
    n, eff = wisla_clinics(m)
    season = {1: .93, 2: .97, 3: 1.04, 4: 1.0, 5: 1.02, 6: .99, 7: .86, 8: .84, 9: 1.04, 10: 1.07, 11: 1.06, 12: .94}[m.month]
    rev = eff * 0.615e6 * (1.004 ** t) * season * (1 + r.normal(0, .012))
    pers_pct = _lerp(m, [(date(2023, 1, 1), .395), (date(2024, 6, 1), .41), (date(2025, 6, 1), .432), (date(2026, 11, 1), .452)])
    return {
        "REV": rev, "COGS": rev * .182 * (1 + r.normal(0, .015)), "PERS": rev * pers_pct * (1 + r.normal(0, .006)),
        "RENT": n * 41000 * (1.003 ** t), "SGA": rev * .088 * (1 + r.normal(0, .03)),
        "DA": n * 52000, "FIN": 0.0, "TAX": 0.0, "CAPEX": n * 24000 * (1 + r.normal(0, .3)),
        "_dso": 22 + r.normal(0, 1.2), "_dio": 18, "_dpo": 34 + r.normal(0, 1.5), "_clinics": n,
    }


def wisla_ops(m: date, rev: float, clinics: int, r) -> dict:
    chairs = clinics * 6
    visits = rev / (318 * (1.005 ** _t(m)))
    return {"clinics": clinics, "dental_chairs": chairs, "dentist_fte": round(clinics * 7.4 + r.normal(0, 3), 1),
            "patient_visits": round(visits), "new_patients": round(visits * (0.16 + r.normal(0, .01))),
            "revenue_per_chair_pln": round(rev / chairs), "chair_utilisation_pct": round(min(96, visits / (chairs * 22 * 9.5) * 100), 1)}


# ---------------------------------------------------------------- Matterhorn Software (CHF): churn in SMB, NRR falling

SEGMENTS = {"Enterprise": (70, 165000), "Mid-market": (260, 46000), "SMB": (620, 9800)}


def matterhorn_subscriptions() -> pd.DataFrame:
    """Customer-level MRR (CHF) per month."""
    r = rng_for("matterhorn_subs")
    rows = []
    cust_id = 1000
    active = []  # dicts
    for seg, (n, arr) in SEGMENTS.items():
        for _ in range(n):
            cust_id += 1
            active.append({"customer_id": f"MH-{cust_id}", "segment": seg, "mrr": max(300.0, r.lognormal(np.log(arr / 12), .45)),
                           "start": FIRST_MONTH})
    for m in months():
        new = []
        for c in active:
            seg = c["segment"]
            churn_m = {"Enterprise": .002, "Mid-market": .005,
                       "SMB": _lerp(m, [(date(2023, 1, 1), .011), (date(2025, 3, 1), .014), (date(2025, 10, 1), .026), (date(2026, 11, 1), .034)])}[seg]
            exp_m = {"Enterprise": _lerp(m, [(date(2023, 1, 1), .012), (date(2026, 11, 1), .0085)]),
                     "Mid-market": _lerp(m, [(date(2023, 1, 1), .010), (date(2026, 11, 1), .006)]),
                     "SMB": _lerp(m, [(date(2023, 1, 1), .006), (date(2026, 11, 1), .002)])}[seg]
            if c["mrr"] <= 0:
                continue
            if r.random() < churn_m:
                c["mrr"] = 0.0
                c["churn_month"] = m
            else:
                c["mrr"] *= (1 + max(-.02, r.normal(exp_m, .01)))
            rows.append({"customer_id": c["customer_id"], "segment": seg, "month": m, "mrr_chf": round(c["mrr"], 2)})
        # new logos
        for seg, (n, arr) in SEGMENTS.items():
            lam = {"Enterprise": 1.1, "Mid-market": 4.2, "SMB": _lerp(m, [(date(2023, 1, 1), 11), (date(2026, 11, 1), 8)])}[seg]
            for _ in range(r.poisson(lam)):
                cust_id += 1
                c = {"customer_id": f"MH-{cust_id}", "segment": seg, "mrr": max(300.0, r.lognormal(np.log(arr / 12 * .8), .45)), "start": m}
                new.append(c)
                rows.append({"customer_id": c["customer_id"], "segment": seg, "month": m, "mrr_chf": round(c["mrr"], 2)})
        active = [c for c in active if c["mrr"] > 0] + new
    return pd.DataFrame(rows)


def matterhorn_month(m: date, subs_rev: float, r) -> dict:
    t = _t(m)
    ps = subs_rev * .085 * (1 + r.normal(0, .08))
    rev = subs_rev + ps
    return {
        "REV": rev, "_rev_sub": subs_rev, "_rev_ps": ps, "COGS": rev * .205 * (1 + r.normal(0, .02)),
        "PERS": rev * _lerp(m, [(date(2023, 1, 1), .46), (date(2026, 11, 1), .455)]) * (1 + r.normal(0, .01)),
        "RENT": 0.16e6, "SGA": rev * .13 * (1 + r.normal(0, .04)), "DA": 0.21e6 + 3000 * t, "FIN": 0.0, "TAX": 0.0,
        "CAPEX": 0.24e6 * (1 + r.normal(0, .2)), "_dso": 41 + r.normal(0, 2), "_dio": 0, "_dpo": 28 + r.normal(0, 2),
    }


# ---------------------------------------------------------------- Mazury Foods (PLN): cocoa squeeze

def _shift(m: date, k: int) -> date:
    t = _t(m) + k
    return date(2023 + t // 12, t % 12 + 1, 1)


def mazury_month(m: date, r) -> dict:
    t = _t(m)
    season = {1: .78, 2: .86, 3: 1.12, 4: 1.08, 5: .9, 6: .86, 7: .84, 8: .9, 9: 1.0, 10: 1.08, 11: 1.22, 12: 1.36}[m.month]
    price_up = _lerp(m, [(date(2023, 1, 1), 1.0), (date(2024, 9, 1), 1.0), (date(2025, 3, 1), 1.07), (date(2026, 3, 1), 1.11)])
    rev = 44e6 * (1.0035 ** t) * season * price_up * (1 + r.normal(0, .015))
    volume_t = rev / (19500 * price_up * (1.002 ** t))
    cocoa_t = volume_t * .06
    hedged = sum(cocoa_price(_shift(m, -k)) for k in range(3, 12)) / 9
    cocoa_cost = cocoa_t * hedged / 0.229  # EUR -> PLN approx, 3-12 month hedge book
    other_raw = rev * .40
    pack = rev * .072
    energy = rev * _lerp(m, [(date(2023, 1, 1), .041), (date(2026, 11, 1), .036)])
    cogs = cocoa_cost + other_raw + pack + energy
    return {
        "REV": rev, "COGS": cogs, "_cocoa": cocoa_cost, "_other_raw": other_raw, "_pack": pack, "_energy": energy,
        "PERS": rev * .162 * (1 + r.normal(0, .01)), "RENT": 0.42e6, "SGA": rev * .125 * (1 + r.normal(0, .02)),
        "DA": 1.55e6 + 4000 * t, "FIN": 0.0, "TAX": 0.0, "CAPEX": 1.9e6 * (1 + r.normal(0, .3)),
        "_dso": 52 + r.normal(0, 2), "_dio": 64 + r.normal(0, 3), "_dpo": 45 + r.normal(0, 2),
        "_volume_t": volume_t, "_cocoa_t": cocoa_t,
    }


def mazury_ops(m: date, d: dict, r) -> dict:
    return {"volume_tonnes": round(d["_volume_t"], 1), "cocoa_price_eur_per_t": round(cocoa_price(m)),
            "oee_pct": round(_lerp(m, [(date(2023, 1, 1), 66), (date(2026, 11, 1), 69)]) + r.normal(0, 1.2), 1),
            "gross_margin_pct": round((d["REV"] - d["COGS"]) / d["REV"] * 100, 1),
            "export_share_pct": round(_lerp(m, [(date(2023, 1, 1), 21), (date(2026, 11, 1), 27)]) + r.normal(0, .8), 1),
            "active_skus": int(_lerp(m, [(date(2023, 1, 1), 310), (date(2026, 11, 1), 365)]))}


# ---------------------------------------------------------------- debt schedules (local)

DEBT = {
    # opening debt at FIRST_MONTH, monthly amortisation, interest rate, add-on draws (date, amount)
    "ALPEN": (78e6, 0.45e6, .052, []),
    "WISLA": (205e6, 0.20e6, .094, [(date(2023, 12, 1), 34e6), (date(2024, 4, 1), 38e6), (date(2024, 9, 1), 42e6),
                                    (date(2025, 2, 1), 46e6), (date(2025, 7, 1), 38e6), (date(2025, 12, 1), 40e6),
                                    (date(2026, 5, 1), 38e6)]),
    "MATTERHORN": (52e6, 0.0, .068, []),
    "MAZURY": (290e6, 1.2e6, .088, [(date(2026, 10, 1), 55e6)]),  # acquisition refinancing at entry
}

COVENANTS = {
    # portco: list of (effective_from, max net leverage), min interest cover
    "ALPEN": ([(date(2023, 6, 30), 4.5), (date(2025, 6, 30), 4.0)], 3.0),
    "WISLA": ([(date(2023, 11, 30), 5.75), (date(2027, 3, 31), 5.25), (date(2027, 12, 31), 4.75)], 1.75),
    "MATTERHORN": ([(date(2024, 3, 31), 6.0)], 2.0),
    "MAZURY": ([(date(2026, 10, 31), 4.25)], 2.5),
}

# EBITDA-impact add-backs agreed with lenders are ignored for simplicity.


def build() -> dict[str, pd.DataFrame]:
    subs = matterhorn_subscriptions()
    subs_by_m = subs.groupby("month")["mrr_chf"].sum()
    std_rows, ops_rows, bs_rows, detail_rows = [], [], [], []
    for pid in ["ALPEN", "WISLA", "MATTERHORN", "MAZURY"]:
        p = PORTCO_BY_ID[pid]
        r = rng_for(f"fin:{pid}")
        debt, amort, rate, draws = DEBT[pid]
        cash = {"ALPEN": 9e6, "WISLA": 18e6, "MATTERHORN": 14e6, "MAZURY": 21e6}[pid]
        for m in months(FIRST_MONTH, LAST_ACTUAL_MONTH):
            if pid == "ALPEN":
                d = alpen_month(m, r)
                ops = alpen_ops(m, d["REV"], r)
            elif pid == "WISLA":
                d = wisla_month(m, r)
                ops = wisla_ops(m, d["REV"], d["_clinics"], r)
            elif pid == "MATTERHORN":
                d = matterhorn_month(m, float(subs_by_m.get(m, 0.0)), r)
                ops = {}
            else:
                d = mazury_month(m, r)
                ops = mazury_ops(m, d, r)
            for dd, amt in draws:
                if dd == m:
                    debt += amt
                    cash += amt * (0.06 if pid == "WISLA" else 0.02)  # most of the draw funds the add-on purchase price
            debt = max(0.0, debt - amort)
            d["FIN"] = debt * rate / 12
            ebitda = d["REV"] - d["COGS"] - d["PERS"] - d["RENT"] - d["SGA"]
            d["TAX"] = max(0.0, (ebitda - d["DA"] - d["FIN"]) * (.19 if p.country == "Poland" else .18))
            fcf = ebitda - d["CAPEX"] - d["FIN"] - d["TAX"] - amort + r.normal(0, abs(ebitda) * .15)
            if pid == "WISLA":
                fcf -= d["REV"] * 0.07  # earn-outs and clinic fit-outs paid from cash
            cash = max(2e6, cash + fcf * 0.85)
            rev = d["REV"]
            bs = {"CASH": cash, "AR": rev * 12 / 365 * d["_dso"], "INV": (d["COGS"]) * 12 / 365 * d["_dio"],
                  "AP": (d["COGS"] + d["SGA"]) * 12 / 365 * d["_dpo"], "DEBT": debt}
            if m < p.data_since:
                continue
            for k in ["REV", "COGS", "PERS", "RENT", "SGA", "DA", "FIN", "TAX", "CAPEX"]:
                std_rows.append({"portco_id": pid, "month": m, "std_account": k, "amount_local": d[k]})
            for k, v in bs.items():
                std_rows.append({"portco_id": pid, "month": m, "std_account": k, "amount_local": v})
            detail_rows.append({"portco_id": pid, "month": m, **{k: v for k, v in d.items() if k.startswith("_")}})
            if ops:
                ops_rows.append({"portco_id": pid, "month": m, **ops})
    std = pd.DataFrame(std_rows)
    det = pd.DataFrame(detail_rows)
    ops = pd.DataFrame(ops_rows)
    return {"std": std, "detail": det, "ops": ops, "subs": subs}


def budgets(std: pd.DataFrame) -> pd.DataFrame:
    """Budgets for FY2025 and FY2026 at std-line level, set from prior-year actuals plus planned growth."""
    plan = {  # revenue growth, EBITDA margin target
        "ALPEN": {2025: (.07, .125), 2026: (.07, .13)},
        "WISLA": {2025: (.24, .225), 2026: (.18, .23)},
        "MATTERHORN": {2025: (.17, .19), 2026: (.18, .205)},
        "MAZURY": {2025: (.06, .085), 2026: (.07, .095)},
    }
    rows = []
    pl = std[std.std_account.isin(["REV", "COGS", "PERS", "RENT", "SGA"])].copy()
    pl["year"] = pd.to_datetime(pl.month).dt.year
    pl["mon"] = pd.to_datetime(pl.month).dt.month
    for pid, yrs in plan.items():
        for yr, (g, margin) in yrs.items():
            prev = pl[(pl.portco_id == pid) & (pl.year == yr - 1)]
            if prev.empty:
                continue
            rev_prev = prev[prev.std_account == "REV"].set_index("mon")["amount_local"]
            cost_prev = prev[prev.std_account != "REV"].pivot_table(index="mon", columns="std_account", values="amount_local")
            for mon in range(1, 13):
                rv = rev_prev.get(mon, rev_prev.mean()) * (1 + g)
                costs = cost_prev.loc[mon] if mon in cost_prev.index else cost_prev.mean()
                tot = costs.sum()
                target_cost = rv * (1 - margin)
                rows.append({"portco_id": pid, "month": date(yr, mon, 1), "std_account": "REV", "budget_local": rv})
                for k in ["COGS", "PERS", "RENT", "SGA"]:
                    rows.append({"portco_id": pid, "month": date(yr, mon, 1), "std_account": k, "budget_local": costs[k] / tot * target_cost})
    return pd.DataFrame(rows)
