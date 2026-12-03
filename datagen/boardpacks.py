"""Quarterly board packs (PDF) with management commentary that matches the synthetic numbers."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from model import PORTCO_BY_ID

QUARTERS = [(2025, 4), (2026, 1), (2026, 2), (2026, 3)]
_FONT = "Helvetica"
for cand in ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]:
    if Path(cand).exists():
        pdfmetrics.registerFont(TTFont("DejaVu", cand))
        pdfmetrics.registerFont(TTFont("DejaVu-Bold", cand.replace("DejaVuSans.ttf", "DejaVuSans-Bold.ttf")))
        _FONT = "DejaVu"

SS = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=SS["Heading1"], fontName=_FONT + ("-Bold" if _FONT == "DejaVu" else "-Bold"), fontSize=17, textColor=colors.HexColor("#0B2545"))
H2 = ParagraphStyle("h2", parent=SS["Heading2"], fontName=_FONT + "-Bold", fontSize=12.5, textColor=colors.HexColor("#13315C"), spaceBefore=8)
BODY = ParagraphStyle("b", parent=SS["BodyText"], fontName=_FONT, fontSize=9.6, leading=13)
SMALL = ParagraphStyle("s", parent=BODY, fontSize=7.8, textColor=colors.grey)


def _qmonths(y: int, q: int) -> list[date]:
    return [date(y, 3 * (q - 1) + k, 1) for k in (1, 2, 3)]


def _fmt(v: float, unit: str = "m") -> str:
    return f"{v / 1e6:,.1f}{unit}"


def _pl(std, pid):
    w = std[std.portco_id == pid].pivot_table(index="month", columns="std_account", values="amount_local")
    w["EBITDA"] = w.REV - w.COGS - w.PERS - w.RENT - w.SGA
    w["LTM_EBITDA"] = w.EBITDA.rolling(12, min_periods=12).sum()
    w["LEV"] = (w.DEBT - w.CASH) / w.LTM_EBITDA
    return w


def _table(data, widths=None):
    t = Table(data, colWidths=widths, hAlign="LEFT")
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), _FONT, 8.6), ("FONT", (0, 0), (-1, 0), _FONT + "-Bold", 8.6),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DDEBF7")), ("GRID", (0, 0), (-1, -1), .3, colors.HexColor("#9DB4CF")),
                           ("ALIGN", (1, 0), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    return t


def _commentary(pid: str, y: int, q: int, k: dict) -> list[tuple[str, str]]:
    qn = f"Q{q} {y}"
    if pid == "ALPEN":
        return [
            ("Highlights", f"{qn} revenue of CHF {k['rev']} ({k['rev_vs_bud']} vs budget) and EBITDA of CHF {k['ebitda']} at a {k['margin']} margin. "
             f"On-time-in-full reached {k['otif']}%, supported by the AI route optimisation roll-out in Basel and Zurich-Airport. "
             "Subcontractor rate card re-tender is fully delivered and visible in the cost of sales line."),
            ("Trading", "Retail & FMCG volumes were robust, with peak-season preparation for the Swiss retailers starting in September. "
             "Pharma cold-chain pipeline grew to 14 qualified opportunities; two sites are GDP-certified. Warehouse utilisation is "
             f"{k['util']}%, which leaves limited headroom at Pratteln for the 2027 peak."),
            ("Risks", "Driver availability remains tight in the Basel region; temporary staffing via Adecco covers ~7% of personnel cost. "
             "Fuel cost exposure is partly passed through via surcharges. No covenant concerns: net leverage is "
             f"{k['lev']}x against a {k['cov']}x maximum."),
            ("Outlook & asks", "Management expects to exceed the FY budget. Board approval requested for a CHF 6m warehouse extension in Pratteln. "
             "Open to handling Swiss import distribution for other Isar portfolio companies (consumer goods) from Q1 2027."),
        ]
    if pid == "WISLA":
        late = (y, q) >= (2026, 2)
        return [
            ("Highlights", f"{qn} revenue of PLN {k['rev']} ({k['rev_vs_bud']} vs budget) from {k['clinics']} clinics; EBITDA PLN {k['ebitda']} at {k['margin']} margin "
             f"(budget margin {k['bud_margin']}). Patient visits grew, but newly acquired clinics are ramping more slowly than the 12-month plan."),
            ("Trading", "Dentist remuneration continues to rise faster than tariffs: personnel costs reached "
             f"{k['pers_pct']} of revenue. Chair utilisation in acquired clinics is ~10 points below the mature estate. "
             "Implant and aligner price harmonisation is largely complete; the scheduling programme is behind plan."),
            ("Financing & covenants", f"Net leverage is {k['lev']}x against the current {k['cov']}x maximum. "
             + ("The facility steps down to 5.25x from 31 March 2027. On the current trajectory headroom at the March 2027 test date would be negative; "
                "management proposes to pause further add-on acquisitions and to discuss a covenant reset or equity cure with lenders." if late else
                "Headroom is narrowing as add-ons are debt-funded; management continues the buy-and-build programme as planned.")),
            ("Risks", "Wage inflation for dentists in Warsaw and Krakow; integration of practice-management systems (three different systems in the estate); "
             "NFZ contract renewals for 6 clinics in 2027. Patient data is held in the group platform with PESEL and contact data masked for non-clinical users."),
            ("Outlook & asks", "FY EBITDA expected below budget. " + ("Board asked to approve: (1) pause on M&A, (2) lender engagement on covenant step-down, "
             "(3) scheduling and chair-utilisation programme with Isar operating partner support." if late else "No board approvals requested this quarter.")),
        ]
    if pid == "MATTERHORN":
        late = (y, q) >= (2026, 1)
        return [
            ("Highlights", f"ARR reached CHF {k['arr']} at quarter end. {qn} revenue CHF {k['rev']} ({k['rev_vs_bud']} vs budget), EBITDA CHF {k['ebitda']} ({k['margin']}). "
             f"Net revenue retention (LTM) is {k['nrr']}%" + (", down from 109% a year ago." if late else ".")),
            ("Customers & retention", "Enterprise and Mid-market retention remain healthy, with gross churn below 6% annualised. "
             + ("Churn is concentrated in the SMB segment: logo churn has more than doubled since mid-2025, driven by customers that never completed onboarding "
                "and by a low-cost competitor. The SMB retention programme (onboarding + health scores) has only just started." if late else
                "SMB churn ticked up slightly; customer success is monitoring onboarding completion.")),
            ("Go-to-market", "Enterprise pipeline is CHF 9.8m (weighted CHF 3.1m). Partner channel signed two SI partners in DACH. "
             "Usage-based pricing tier is in design."),
            ("Risks", "SMB churn and slower new-logo growth put FY ARR growth below the 18% budget. Hosting costs on AWS rose with data volumes; "
             "a commitment-based discount is being negotiated."),
            ("Outlook & asks", "Management proposes reallocating two SDR roles to customer success and launching an annual-prepay offer for SMB. "
             "Board asked to review the FY2027 plan with a lower growth assumption."),
        ]
    if pid == "MAZURY":
        return [
            ("Highlights", f"{qn} revenue PLN {k['rev']}, EBITDA PLN {k['ebitda']} ({k['margin']}). Gross margin recovered to {k['gm']}% as the hedge book rolled "
             "into lower cocoa prices, after the 2024-25 cocoa price spike compressed margins by ~6 points."),
            ("Trading", "Christmas season orders are in line with plan. Export share grew to ~27%, led by Switzerland (Coop, Lidl Schweiz, Aldi Suisse). "
             "Swiss deliveries are handled by three different 3PLs; delivery performance into Swiss DCs is a recurring complaint."),
            ("Procurement", "Cocoa is bought via Barry Callebaut and spot purchases without a formal hedging policy. Packaging (Smurfit Westrock) and freight "
             "(Raben, DHL) contracts renew in Q1 2027."),
            ("Outlook", "Management expects a stronger FY2027 margin if cocoa stays below EUR 6,000/t. Priorities after closing: hedging policy, "
             "Swiss logistics consolidation, OEE programme in Olsztyn."),
        ]
    return []


def _pack(path: Path, pid: str, y: int, q: int, std, ops, subs, bud, val) -> None:
    p = PORTCO_BY_ID[pid]
    w = _pl(std, pid)
    qm = _qmonths(y, q)
    if any(m not in w.index for m in qm):
        return
    qq = w.loc[qm]
    b = bud[(bud.portco_id == pid)]
    bq = b[b.month.isin(qm)].groupby("std_account").budget_local.sum()
    rev, ebitda = qq.REV.sum(), qq.EBITDA.sum()
    brev = bq.get("REV", float("nan"))
    bebitda = brev - sum(bq.get(k, 0) for k in ["COGS", "PERS", "RENT", "SGA"])
    from financials import COVENANTS
    cov = ([lev for d, lev in COVENANTS[pid][0] if d <= qm[-1]] or [COVENANTS[pid][0][0][1]])[-1]
    o = ops[(ops.portco_id == pid) & (ops.month.isin(qm))]
    k = {"rev": _fmt(rev), "ebitda": _fmt(ebitda), "margin": f"{ebitda / rev * 100:.1f}%",
         "rev_vs_bud": f"{(rev / brev - 1) * 100:+.1f}%" if brev == brev else "n/a",
         "bud_margin": f"{bebitda / brev * 100:.1f}%" if brev == brev else "n/a",
         "lev": f"{w.loc[qm[-1], 'LEV']:.2f}", "cov": f"{cov:.2f}", "pers_pct": f"{qq.PERS.sum() / rev * 100:.1f}%"}
    if pid == "ALPEN":
        k.update(otif=f"{o.on_time_in_full_pct.mean():.1f}", util=f"{o.warehouse_utilisation_pct.mean():.0f}")
    if pid == "WISLA":
        k.update(clinics=int(o.clinics.iloc[-1]))
    if pid == "MAZURY":
        k.update(gm=f"{(1 - qq.COGS.sum() / rev) * 100:.1f}")
    if pid == "MATTERHORN":
        s = subs.copy()
        s["m"] = pd.to_datetime(s.period + "-01").dt.date
        cur = s[s.m == qm[-1]]
        prev = s[s.m == date(qm[-1].year - 1, qm[-1].month, 1)]
        base = prev[prev.mrr_chf > 0]
        nrr = cur[cur.customer_id.isin(base.customer_id)].mrr_chf.sum() / base.mrr_chf.sum() * 100
        k.update(arr=_fmt(cur.mrr_chf.sum() * 12), nrr=f"{nrr:.0f}")
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"{p.legal_name} board pack Q{q} {y}", author=p.cfo_name)
    el = [Paragraph(f"{p.legal_name}", H1), Paragraph(f"Board pack - Q{q} {y} | Prepared by {p.cfo_name}, CFO | Confidential", BODY),
          Paragraph("SYNTHETIC DEMO DATA - fictitious company", SMALL), Spacer(1, 6)]
    cur = p.currency
    rows = [["Metric", f"Q{q} {y} actual", "Q budget", "vs budget"],
            [f"Revenue ({cur} m)", f"{rev / 1e6:,.1f}", f"{brev / 1e6:,.1f}" if brev == brev else "-", k["rev_vs_bud"]],
            [f"EBITDA ({cur} m)", f"{ebitda / 1e6:,.1f}", f"{bebitda / 1e6:,.1f}" if brev == brev else "-",
             f"{(ebitda / bebitda - 1) * 100:+.1f}%" if brev == brev else "-"],
            ["EBITDA margin", k["margin"], k["bud_margin"], ""],
            [f"LTM EBITDA ({cur} m)", f"{w.loc[qm[-1], 'LTM_EBITDA'] / 1e6:,.1f}", "", ""],
            [f"Net debt ({cur} m)", f"{(w.loc[qm[-1], 'DEBT'] - w.loc[qm[-1], 'CASH']) / 1e6:,.1f}", "", ""],
            ["Net leverage (x)", k["lev"], f"max {k['cov']}", ""]]
    el += [Paragraph("1. Financial summary", H2), _table(rows, [62 * mm, 34 * mm, 34 * mm, 30 * mm])]
    if not o.empty:
        cols = [c for c in o.columns if c not in ("portco_id", "month")]
        tab = [["KPI"] + [m.strftime("%b %Y") for m in qm]]
        for c in cols:
            tab.append([c.replace("_", " ")] + [f"{v:,.1f}" if isinstance(v, float) else f"{v:,}" for v in o[c].tolist()])
        el += [Paragraph("2. Operating KPIs", H2), _table(tab, [62 * mm, 32 * mm, 32 * mm, 32 * mm])]
    el.append(Paragraph("3. Management commentary", H2))
    for title, txt in _commentary(pid, y, q, k):
        el += [Paragraph(f"<b>{title}</b>", BODY), Paragraph(txt, BODY), Spacer(1, 4)]
    doc.build(el)


MAZURY_PL = """Raport Zarządu Mazury Foods S.A. - październik 2026

Przychody netto ze sprzedaży w październiku wyniosły {rev} mln PLN, a EBITDA {ebitda} mln PLN (marża {margin}). Marża brutto wyniosła {gm}% i
odbudowuje się po rekordowych cenach kakao w latach 2024-2025, ponieważ kontrakty zabezpieczające wygasają i zastępujemy je tańszymi dostawami.

Sprzedaż eksportowa stanowi około 27% przychodów. Najważniejszy rynek eksportowy to Szwajcaria (Coop, Lidl Schweiz, Aldi Suisse, Denner).
Dostawy do Szwajcarii realizowane są przez trzech różnych operatorów logistycznych, co powoduje opóźnienia i wysokie koszty odpraw celnych.

Ryzyka: brak formalnej polityki zabezpieczeń cen kakao; odnowienie umów na opakowania (Smurfit Westrock) i transport (Raben, DHL) w I kwartale 2027;
wskaźnik OEE w zakładzie w Olsztynie na poziomie {oee}% wobec celu 75%.

Plan na pierwsze 100 dni po transakcji: (1) polityka hedgingu kakao, (2) konsolidacja logistyki eksportowej do Szwajcarii, (3) program poprawy OEE.
Dane finansowe są niebadane i przygotowane przez Dział Kontrolingu."""


def _mazury_pl(path: Path, std, ops) -> None:
    w = _pl(std, "MAZURY")
    m = date(2026, 10, 1)
    r = w.loc[m]
    o = ops[(ops.portco_id == "MAZURY") & (ops.month == m)].iloc[0]
    txt = MAZURY_PL.format(rev=f"{r.REV / 1e6:,.1f}".replace(".", ","), ebitda=f"{r.EBITDA / 1e6:,.1f}".replace(".", ","),
                           margin=f"{r.EBITDA / r.REV * 100:.1f}%".replace(".", ","), gm=f"{(1 - r.COGS / r.REV) * 100:.1f}".replace(".", ","),
                           oee=f"{o.oee_pct:.1f}".replace(".", ","))
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, title="Mazury Foods raport zarządu 2026-10")
    parts = txt.split("\n\n")
    el = [Paragraph(parts[0], H1), Paragraph("DANE SYNTETYCZNE - fikcyjna spółka", SMALL), Spacer(1, 6)]
    el += [Paragraph(p.replace("\n", " "), BODY) for p in parts[1:]]
    doc.build(el)


def write_all(out: Path, std, ops, subs, bud, fx, val) -> None:
    d = out / "landing/boardpacks"
    d.mkdir(parents=True, exist_ok=True)
    for pid in ["ALPEN", "WISLA", "MATTERHORN"]:
        for y, q in QUARTERS:
            _pack(d / f"{pid.lower()}_board_pack_{y}_Q{q}.pdf", pid, y, q, std, ops, subs, bud, val)
    md = out / "landing/mazury/pdf"
    md.mkdir(parents=True, exist_ok=True)
    _pack(md / "mazury_vendor_management_report_2026_Q3.pdf", "MAZURY", 2026, 3, std, ops, subs, bud, val)
    _mazury_pl(md / "mazury_raport_zarzadu_2026-10.pdf", std, ops)
