"""Deterministic synthetic portfolio for Isar Capital Partners Fund III.

All companies, people and numbers are fictitious. Amounts are in local currency
unless a column says otherwise.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd

SEED = 20261203
FIRST_MONTH = date(2023, 1, 1)
LAST_ACTUAL_MONTH = date(2026, 11, 1)
DEMO_TODAY = date(2026, 12, 3)

FUND = {
    "fund_id": "ICP-III",
    "fund_name": "Isar Capital Partners Fund III",
    "gp_name": "Isar Capital Partners GmbH",
    "hq": "Munich, Germany",
    "currency": "EUR",
    "vintage": 2023,
    "commitments_eur_m": 850.0,
}


def months(start: date = FIRST_MONTH, end: date = LAST_ACTUAL_MONTH) -> list[date]:
    return [d.date() for d in pd.date_range(start, end, freq="MS")]


def rng_for(name: str) -> np.random.Generator:
    h = int(hashlib.sha256(f"{SEED}:{name}".encode()).hexdigest()[:12], 16)
    return np.random.default_rng(h)


@dataclass
class PortCo:
    portco_id: str
    name: str
    legal_name: str
    country: str
    city: str
    currency: str
    sector: str
    sub_sector: str
    entry_date: date
    entry_ev_multiple: float
    ownership_pct: float
    deal_lead: str
    deal_team: str
    operating_partner: str
    cfo_name: str
    cfo_email: str
    data_platform: str
    reporting_channel: str
    data_since: date = FIRST_MONTH
    extra: dict = field(default_factory=dict)


PORTCOS = [
    PortCo("ALPEN", "Alpen Logistik", "Alpen Logistik AG", "Switzerland", "Basel", "CHF",
           "Transport & Logistics", "Contract logistics / 3PL", date(2023, 6, 30), 10.0, 0.80,
           "Katharina Brandt", "Team Industrials", "Markus Weber", "Reto Keller", "reto.keller@alpen-logistik.example",
           "Databricks on Azure (own workspace)", "Delta Sharing (Databricks-to-Databricks)"),
    PortCo("WISLA", "Wisla Dental Group", "Wisla Dental Group sp. z o.o.", "Poland", "Warsaw", "PLN",
           "Healthcare", "Dental clinic buy-and-build", date(2023, 11, 30), 13.5, 0.75,
           "Jonas Hoffmann", "Team Healthcare", "Dr. Anna Lewandowska", "Piotr Nowak", "piotr.nowak@wisladental.example",
           "Practice-management DBs per clinic group, consolidated on Databricks (Azure)",
           "Delta Sharing (Databricks-to-Databricks)"),
    PortCo("MATTERHORN", "Matterhorn Software", "Matterhorn Software AG", "Switzerland", "Zurich", "CHF",
           "Technology", "B2B SaaS (supply-chain planning)", date(2024, 3, 31), 22.0, 0.65,
           "Katharina Brandt", "Team Technology", "Markus Weber", "Sabine Meier", "sabine.meier@matterhorn-software.example",
           "Abacus ERP + Stripe/Salesforce exports (no data platform)", "CSV exports into Isar hub (Auto Loader)"),
    PortCo("MAZURY", "Mazury Foods", "Mazury Foods S.A.", "Poland", "Olsztyn", "PLN",
           "Consumer", "Confectionery manufacturing", date(2026, 10, 31), 8.5, 0.90,
           "Jonas Hoffmann", "Team Consumer", "Dr. Anna Lewandowska", "Magdalena Zielinska", "magdalena.zielinska@mazuryfoods.example",
           "Excel management accounts + PDF board packs (newly acquired)", "Day-1 onboarding: Excel/PDF to hub",
           data_since=date(2024, 1, 1)),
]
PORTCO_BY_ID = {p.portco_id: p for p in PORTCOS}

# ---------------------------------------------------------------- FX (EUR per 1 unit local)

def fx_table() -> pd.DataFrame:
    r = rng_for("fx")
    rows = []
    chf, pln = 1.02, 0.218
    for i, m in enumerate(months(FIRST_MONTH, date(2027, 12, 1))):
        chf = chf * (1 + r.normal(0.0012, 0.006))
        pln = pln * (1 + r.normal(0.0009, 0.007))
        rows += [
            {"month": m, "currency": "CHF", "eur_per_unit_avg": round(chf, 5),
             "eur_per_unit_eom": round(chf * (1 + r.normal(0, 0.002)), 5)},
            {"month": m, "currency": "PLN", "eur_per_unit_avg": round(pln, 5),
             "eur_per_unit_eom": round(pln * (1 + r.normal(0, 0.002)), 5)},
            {"month": m, "currency": "EUR", "eur_per_unit_avg": 1.0, "eur_per_unit_eom": 1.0},
        ]
    return pd.DataFrame(rows)

# ---------------------------------------------------------------- standard chart of accounts

STD_COA = [
    # code, name, statement, ebitda_sign, sort
    ("REV", "Revenue", "PL", 1, 10),
    ("COGS", "Cost of sales", "PL", -1, 20),
    ("PERS", "Personnel costs", "PL", -1, 30),
    ("RENT", "Occupancy costs", "PL", -1, 40),
    ("SGA", "Other operating expenses", "PL", -1, 50),
    ("DA", "Depreciation & amortisation", "PL", 0, 60),
    ("FIN", "Net finance costs", "PL", 0, 70),
    ("TAX", "Income tax", "PL", 0, 80),
    ("CASH", "Cash & equivalents", "BS", 0, 110),
    ("AR", "Trade receivables", "BS", 0, 120),
    ("INV", "Inventories", "BS", 0, 130),
    ("AP", "Trade payables", "BS", 0, 140),
    ("DEBT", "Senior debt", "BS", 0, 150),
    ("CAPEX", "Capital expenditure", "CF", 0, 210),
]


def std_coa_df() -> pd.DataFrame:
    return pd.DataFrame(STD_COA, columns=["std_account", "std_account_name", "statement", "ebitda_sign", "sort_order"])

# ---------------------------------------------------------------- local charts of accounts

# Each entry: local account code, local name, std_account, share of the std line (P&L), language
ALPEN_COA = [
    ("3200", "Erlöse Kontraktlogistik", "REV", 0.62),
    ("3400", "Erlöse Transportdienstleistungen", "REV", 0.40),
    ("3800", "Erlösminderungen (Rabatte, Skonti)", "REV", -0.02),
    ("4200", "Materialaufwand Verpackung", "COGS", 0.05),
    ("4400", "Aufwand für bezogene Transportleistungen", "COGS", 0.73),
    ("6200", "Fahrzeug- und Treibstoffaufwand", "COGS", 0.22),
    ("5000", "Lohnaufwand", "PERS", 0.87),
    ("5700", "Sozialversicherungsaufwand", "PERS", 0.13),
    ("6000", "Raumaufwand Lagerhallen", "RENT", 1.0),
    ("6500", "Verwaltungsaufwand", "SGA", 0.55),
    ("6570", "Informatikaufwand", "SGA", 0.33),
    ("6600", "Werbeaufwand", "SGA", 0.12),
    ("6800", "Abschreibungen", "DA", 1.0),
    ("6900", "Finanzaufwand", "FIN", 1.0),
    ("8900", "Direkte Steuern", "TAX", 1.0),
    ("1020", "Bankguthaben", "CASH", 1.0),
    ("1100", "Forderungen aus Lieferungen und Leistungen", "AR", 1.0),
    ("1200", "Vorräte Verpackungsmaterial", "INV", 1.0),
    ("2000", "Verbindlichkeiten aus Lieferungen und Leistungen", "AP", 1.0),
    ("2450", "Bankdarlehen (Senior Facility)", "DEBT", 1.0),
    ("1500", "Investitionen Sachanlagen (Zugänge)", "CAPEX", 1.0),
]

WISLA_COA = [
    ("701", "Przychody ze sprzedaży usług stomatologicznych", "REV", 0.93),
    ("702", "Przychody ze sprzedaży towarów (higiena)", "REV", 0.07),
    ("402", "Zużycie materiałów stomatologicznych", "COGS", 0.36),
    ("403", "Usługi obce - pracownie protetyczne", "COGS", 0.64),
    ("405", "Wynagrodzenia (lekarze i personel)", "PERS", 0.89),
    ("406", "Ubezpieczenia społeczne i inne świadczenia", "PERS", 0.11),
    ("4031", "Najem lokali klinik", "RENT", 1.0),
    ("409", "Pozostałe koszty rodzajowe", "SGA", 0.70),
    ("4032", "Marketing i pozyskanie pacjentów", "SGA", 0.30),
    ("401", "Amortyzacja", "DA", 1.0),
    ("755", "Koszty finansowe (odsetki)", "FIN", 1.0),
    ("870", "Podatek dochodowy", "TAX", 1.0),
    ("130", "Rachunek bankowy", "CASH", 1.0),
    ("200", "Rozrachunki z odbiorcami (NFZ, pacjenci)", "AR", 1.0),
    ("310", "Materiały w magazynie", "INV", 1.0),
    ("210", "Rozrachunki z dostawcami", "AP", 1.0),
    ("134", "Kredyty bankowe (Senior)", "DEBT", 1.0),
    ("080", "Środki trwałe w budowie / nakłady", "CAPEX", 1.0),
]

MATTERHORN_COA = [
    ("40100", "Subscription revenue", "REV", None),
    ("40200", "Professional services revenue", "REV", None),
    ("50100", "Cloud hosting (AWS)", "COGS", 0.70),
    ("50200", "Customer support salaries", "COGS", 0.30),
    ("60100", "R&D salaries", "PERS", 0.52),
    ("60200", "Sales & marketing salaries", "PERS", 0.36),
    ("60300", "G&A salaries", "PERS", 0.12),
    ("61000", "Office rent Zurich", "RENT", 1.0),
    ("62000", "Software & tools", "SGA", 0.35),
    ("62100", "Marketing programs", "SGA", 0.45),
    ("62200", "Legal, audit & advisory", "SGA", 0.20),
    ("68000", "Depreciation & amortisation (capitalised dev)", "DA", 1.0),
    ("69000", "Interest expense", "FIN", 1.0),
    ("89000", "Income taxes", "TAX", 1.0),
    ("10200", "Cash at bank", "CASH", 1.0),
    ("11000", "Accounts receivable", "AR", 1.0),
    ("20000", "Accounts payable", "AP", 1.0),
    ("24500", "Term loan", "DEBT", 1.0),
    ("15000", "Capitalised development (additions)", "CAPEX", 1.0),
]

# Mazury management accounts use line labels (no account codes) in Polish
MAZURY_LINES = [
    ("Przychody netto ze sprzedaży produktów", "REV", 0.96),
    ("Przychody ze sprzedaży towarów i materiałów", "REV", 0.04),
    ("Koszt surowców - kakao i półprodukty kakaowe", "COGS", None),
    ("Koszt surowców - cukier, mleko w proszku, pozostałe", "COGS", None),
    ("Opakowania", "COGS", None),
    ("Energia i media produkcyjne", "COGS", None),
    ("Wynagrodzenia z narzutami", "PERS", 1.0),
    ("Czynsze i dzierżawy", "RENT", 1.0),
    ("Koszty sprzedaży i marketingu", "SGA", 0.55),
    ("Transport i logistyka dystrybucji", "SGA", 0.30),
    ("Koszty ogólnego zarządu", "SGA", 0.15),
    ("Amortyzacja", "DA", 1.0),
    ("Koszty finansowe netto", "FIN", 1.0),
    ("Podatek dochodowy", "TAX", 1.0),
    ("Środki pieniężne", "CASH", 1.0),
    ("Należności z tytułu dostaw i usług", "AR", 1.0),
    ("Zapasy", "INV", 1.0),
    ("Zobowiązania z tytułu dostaw i usług", "AP", 1.0),
    ("Kredyty i pożyczki", "DEBT", 1.0),
    ("Nakłady inwestycyjne (CAPEX)", "CAPEX", 1.0),
]


def cocoa_price(m: date) -> float:
    """EUR per tonne, loosely shaped like the 2024 cocoa spike (synthetic)."""
    t = (m.year - 2023) * 12 + m.month - 1
    pts = [(0, 2400), (10, 3800), (15, 8200), (18, 7600), (23, 10100), (27, 8200), (33, 6800), (40, 6100), (47, 5600), (59, 5200)]
    for (a, va), (b, vb) in zip(pts, pts[1:]):
        if a <= t <= b:
            return va + (vb - va) * (t - a) / (b - a)
    return pts[-1][1]
