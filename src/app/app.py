"""Isar Capital - PortCo CFO reporting portal and Portfolio Copilot (Databricks App, Streamlit)."""
from __future__ import annotations

import base64
import io
import os
import time

import pandas as pd
import streamlit as st
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import ChatMessage, ChatMessageRole

HUB = os.getenv("HUB_CATALOG", "isar_hub")
WH = os.getenv("DATABRICKS_WAREHOUSE_ID")
LLM = os.getenv("LLM_ENDPOINT", "databricks-meta-llama-3-3-70b-instruct")
GENIE = os.getenv("GENIE_SPACE_ID")
ONBOARDING_JOB = os.getenv("ONBOARDING_JOB_ID")
REFRESH_JOB = os.getenv("REFRESH_JOB_ID")
STATIC = os.path.join(os.path.dirname(__file__), "static")
LOGO = os.path.join(STATIC, "isar-capital-logo.svg")
ICON = os.path.join(STATIC, "isar-capital-icon.svg")
with open(os.path.join(STATIC, "cosmos-thrace-logo.svg"), "rb") as _f:
    COSMOS_IMG = "data:image/svg+xml;base64," + base64.b64encode(_f.read()).decode()
STD = ["REV", "COGS", "PERS", "RENT", "SGA", "DA", "FIN", "TAX", "CASH", "AR", "INV", "AP", "DEBT", "CAPEX", "NONE"]

st.set_page_config(page_title="Isar Capital | Cosmos OS", page_icon=ICON, layout="wide")
w = WorkspaceClient()


def sql(q: str, params: list | None = None) -> pd.DataFrame:
    r = w.statement_execution.execute_statement(statement=q, warehouse_id=WH, wait_timeout="50s", parameters=params)
    while r.status.state.value in ("PENDING", "RUNNING"):
        time.sleep(1)
        r = w.statement_execution.get_statement(r.statement_id)
    if r.status.state.value != "SUCCEEDED":
        raise RuntimeError(r.status.error.message)
    cols = [c.name for c in r.manifest.schema.columns]
    return pd.DataFrame(r.result.data_array or [], columns=cols)


def p(name, value):
    from databricks.sdk.service.sql import StatementParameterListItem
    return StatementParameterListItem(name=name, value=None if value is None else str(value))


def user_email() -> str:
    return st.context.headers.get("X-Forwarded-Email", "cfo@portco.example")


def run_job(job_id: str, label: str):
    run = w.jobs.run_now(int(job_id))
    with st.status(f"{label} running on serverless...", expanded=False) as s:
        while True:
            r = w.jobs.get_run(run.run_id)
            if r.state.life_cycle_state.value in ("TERMINATED", "SKIPPED", "INTERNAL_ERROR"):
                break
            time.sleep(4)
        ok = r.state.result_state and r.state.result_state.value == "SUCCESS"
        s.update(label=f"{label}: {'done' if ok else 'failed - ' + (r.state.state_message or '')}", state="complete" if ok else "error")
    return ok


# ------------------------------------------------------------------ CFO portal

@st.cache_data(ttl=3600)
def cfos() -> dict[str, str]:
    d = sql(f"SELECT portco_id, name, cfo_name FROM {HUB}.reference.dim_portco ORDER BY entry_date DESC")
    return {f"{r.name} - {r.cfo_name} (CFO)": r.portco_id for r in d.itertuples()}


def cfo_portal():
    who = st.sidebar.selectbox("Signed in as", list(cfos()))
    pid = cfos()[who]
    co = sql(f"SELECT * FROM {HUB}.reference.dim_portco WHERE portco_id = :p", [p("p", pid)]).iloc[0]
    st.title(f"{co['name']} - monthly reporting to Isar Capital")
    st.caption(f"{co['legal_name']} | {co['city']}, {co['country']} | reporting currency {co['currency']} | channel: {co['reporting_channel']}")
    last = sql(f"SELECT date_format(max(month), 'MMMM yyyy') m FROM {HUB}.portfolio.silver_gl_local WHERE portco_id = :p", [p("p", pid)]).m[0]
    c1, c2, c3 = st.columns(3)
    c1.metric("Reporting period", "November 2026")
    c2.metric("Latest data received", last or "nothing yet")
    c3.metric("Deadline", "10 December 2026 (WD 6)")

    t1, t2, t3, t4 = st.tabs(["1. Upload", "2. Review AI mapping", "3. Validation checks", "4. Sign-off"])
    with t1:
        st.write("Upload the monthly management accounts (Excel) and the board report (PDF). Files land in Isar's governed "
                 "Unity Catalog volume; the AI onboarding job extracts and maps every line.")
        f = st.file_uploader("Management accounts / board report", type=["xlsx", "pdf"], accept_multiple_files=True)
        if f and st.button("Submit files and run AI extraction", type="primary"):
            for up in f:
                sub = "excel" if up.name.endswith(".xlsx") else "pdf"
                w.files.upload(f"/Volumes/{HUB}/landing/files/{pid.lower()}/{sub}/{up.name}", io.BytesIO(up.getvalue()), overwrite=True)
                st.success(f"Uploaded {up.name}")
            if pid == "MAZURY" and ONBOARDING_JOB:
                run_job(ONBOARDING_JOB, "AI extraction and chart-of-accounts mapping")
        if pid == "MAZURY" and ONBOARDING_JOB and st.button("Re-run AI extraction on files already received"):
            run_job(ONBOARDING_JOB, "AI extraction and chart-of-accounts mapping")
        files = sql(f"""SELECT _metadata.file_name file, _metadata.file_modification_time received
                        FROM read_files('/Volumes/{HUB}/landing/files/{pid.lower()}/', format => 'binaryFile', recursiveFileLookup => true)""") \
            if pid in ("MAZURY", "MATTERHORN") else pd.DataFrame()
        if not files.empty:
            st.dataframe(files.sort_values("received", ascending=False).head(10), hide_index=True, width="stretch")

    with t2:
        m = sql(f"""SELECT local_account_name, std_account, round(confidence, 2) confidence, status, rationale FROM {HUB}.ai.coa_mapping_proposed
                    WHERE portco_id = :p ORDER BY status DESC, std_account""", [p("p", pid)])
        if m.empty:
            st.info("No AI-proposed mappings for this company. Its chart of accounts was mapped and approved at onboarding.")
        else:
            pend = m[m.status == "PENDING_REVIEW"]
            a, b, c = st.columns(3)
            a.metric("Lines mapped by AI", len(m))
            b.metric("Auto-approved (memory match / high confidence)", int((m.status == "AUTO_APPROVED").sum()))
            c.metric("Waiting for your review", len(pend))
            edited = st.data_editor(pend, hide_index=True, width="stretch", disabled=["local_account_name", "confidence", "status", "rationale"],
                                    column_config={"std_account": st.column_config.SelectboxColumn("Isar standard account", options=STD)},
                                    key=f"map_{pid}")
            if len(pend) and st.button(f"Approve {len(pend)} mappings and refresh portfolio", type="primary"):
                for r in edited.itertuples():
                    sql(f"""UPDATE {HUB}.ai.coa_mapping_proposed SET std_account = :s, status = 'APPROVED', approved_by = :u
                            WHERE portco_id = :p AND local_account_name = :l""", [p("s", r.std_account), p("u", user_email()), p("p", pid), p("l", r.local_account_name)])
                st.success("Mappings approved and written to Unity Catalog (audited).")
                if REFRESH_JOB:
                    run_job(REFRESH_JOB, "Portfolio model refresh")
                st.rerun()
            with st.expander("All mappings"):
                st.dataframe(m, hide_index=True, width="stretch")

    with t3:
        checks = sql(f"""
WITH f AS (SELECT * FROM {HUB}.portfolio.fact_pnl_monthly WHERE portco_id = :p AND revenue_eur IS NOT NULL),
l AS (SELECT * FROM f ORDER BY month DESC LIMIT 1),
gl AS (SELECT count(*) n FROM {HUB}.portfolio.silver_gl_local g LEFT ANTI JOIN {HUB}.portfolio.map_chart_of_accounts m USING (portco_id, local_account) WHERE g.portco_id = :p),
cov AS (SELECT min(headroom_pct) h FROM {HUB}.portfolio.fact_covenant_outlook WHERE portco_id = :p AND kind = 'Forecast' AND test_date <= '2027-12-31')
SELECT 'All GL lines mapped to the Isar chart of accounts' check, CASE WHEN gl.n = 0 THEN 'Pass' ELSE 'Fail' END result, concat(gl.n, ' unmapped lines') detail FROM gl
UNION ALL SELECT 'Latest month EBITDA within 15% of budget', CASE WHEN abs(l.ebitda_eur / l.budget_ebitda_eur - 1) <= 0.15 THEN 'Pass' ELSE 'Explain' END,
  concat('Actual EUR ', format_number(l.ebitda_eur / 1e6, 2), 'm vs budget EUR ', format_number(l.budget_ebitda_eur / 1e6, 2), 'm') FROM l
UNION ALL SELECT 'Balance sheet present (cash and debt reported)', CASE WHEN l.cash_eur IS NOT NULL AND l.debt_eur IS NOT NULL THEN 'Pass' ELSE 'Fail' END,
  concat('Net debt EUR ', format_number(l.net_debt_eur / 1e6, 1), 'm') FROM l
UNION ALL SELECT 'Forecast covenant headroom above 10% (next 4 quarters)', CASE WHEN cov.h IS NULL THEN 'n/a' WHEN cov.h >= 0.10 THEN 'Pass' WHEN cov.h >= 0 THEN 'Explain' ELSE 'Escalate' END,
  concat('Lowest forecast headroom ', format_number(cov.h * 100, 1), '%') FROM cov
UNION ALL SELECT 'Months reported in 2026', CASE WHEN count(*) >= 11 THEN 'Pass' ELSE 'Fail' END, concat(count(*), ' of 11') FROM f WHERE year(month) = 2026""",
                     [p("p", pid)])
        st.dataframe(checks, hide_index=True, width="stretch")
        trend = sql(f"""SELECT month, ebitda_eur / 1e6 ebitda_m_eur, budget_ebitda_eur / 1e6 budget_m_eur FROM {HUB}.portfolio.fact_pnl_monthly
                        WHERE portco_id = :p AND month BETWEEN '2025-01-01' AND '2026-11-01' ORDER BY month""", [p("p", pid)])
        if not trend.empty:
            st.line_chart(trend.set_index("month").astype(float))

    with t4:
        comment = st.text_area("Management commentary for the November report", placeholder="e.g. EBITDA ahead of budget due to cocoa hedge...")
        if st.button("Sign off and submit to Isar Capital", type="primary"):
            sql(f"""INSERT INTO {HUB}.governance.reporting_submissions VALUES (:p, DATE'2026-11-01', :u, current_timestamp(), :c, 'SUBMITTED')""",
                [p("p", pid), p("u", user_email()), p("c", comment)])
            st.success("Submitted. Your operating partner has been notified.")
        st.dataframe(sql(f"SELECT * FROM {HUB}.governance.reporting_submissions WHERE portco_id = :p ORDER BY submitted_at DESC", [p("p", pid)]),
                     hide_index=True, width="stretch")


# ------------------------------------------------------------------ Portfolio Copilot

PORTCO_WORDS = {"ALPEN": ["alpen", "logistik", "logistics"], "WISLA": ["wisla", "dental"], "MATTERHORN": ["matterhorn", "saas", "software"],
                "MAZURY": ["mazury", "foods", "cocoa", "confection"]}


def genie_answer(question: str, conv: str | None):
    path = f"/api/2.0/genie/spaces/{GENIE}"
    r = w.api_client.do("POST", f"{path}/conversations/{conv}/messages", body={"content": question}) if conv else \
        w.api_client.do("POST", f"{path}/start-conversation", body={"content": question})
    conv = r.get("conversation_id", conv)
    mid = r.get("message_id") or r.get("id")
    for _ in range(60):
        m = w.api_client.do("GET", f"{path}/conversations/{conv}/messages/{mid}")
        if m["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
            break
        time.sleep(2)
    text, sql_q, table = "", None, None
    for a in m.get("attachments") or []:
        if "text" in a:
            text += a["text"].get("content", "")
        if "query" in a:
            sql_q = a["query"].get("query")
            res = w.api_client.do("GET", f"{path}/conversations/{conv}/messages/{mid}/attachments/{a['attachment_id']}/query-result")
            sr = res.get("statement_response", {})
            cols = [c["name"] for c in sr.get("manifest", {}).get("schema", {}).get("columns", [])]
            table = pd.DataFrame(sr.get("result", {}).get("data_array", []) or [], columns=cols)
    return conv, text, sql_q, table


def board_pack_context(question: str) -> pd.DataFrame:
    ql = question.lower()
    ids = [k for k, v in PORTCO_WORDS.items() if any(x in ql for x in v)] or list(PORTCO_WORDS)
    return sql(f"""SELECT chunk_id, portco_id, file_name, page, period, content FROM {HUB}.ai.document_chunks
                   WHERE portco_id IN ({','.join("'" + i + "'" for i in ids)}) AND element_type IN ('text', 'table')
                   QUALIFY dense_rank() OVER (PARTITION BY portco_id ORDER BY period_month DESC, file_name) <= 2""")


def copilot():
    st.title("Portfolio Copilot")
    st.caption("Numbers from Genie on governed portfolio metrics + management commentary from board packs, with citations.")
    st.session_state.setdefault("chat", [])
    st.session_state.setdefault("conv", None)
    examples = ["Why is Wisla's covenant headroom shrinking and what does management say about it?",
                "Is Matterhorn's churn problem getting worse? What is management doing?",
                "What should the operating partners focus on this quarter across the portfolio?"]
    cols = st.columns(len(examples))
    pick = next((e for c, e in zip(cols, examples) if c.button(e, width="stretch")), None)
    for msg in st.session_state.chat:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
    q = st.chat_input("Ask about the portfolio") or pick
    if not q:
        return
    st.session_state.chat.append({"role": "user", "content": q})
    with st.chat_message("user"):
        st.markdown(q)
    with st.chat_message("assistant"):
        with st.spinner("Querying portfolio metrics (Genie)..."):
            st.session_state.conv, gtext, gsql, gtable = genie_answer(
                "Answer only the quantitative part with a query over the governed metrics; management commentary is handled separately. "
                f"Question: {q}", st.session_state.conv)
        with st.spinner("Reading board packs..."):
            docs = board_pack_context(q)
        ctx = "\n\n".join(f"[{r.portco_id.title()} {r.file_name} p.{r.page}]\n{r.content[:1500]}" for r in docs.itertuples())
        data = gtable.head(30).to_csv(index=False) if gtable is not None else "(no table)"
        prompt = (f"You are the Portfolio Copilot for Isar Capital Partners, a Munich PE firm. Answer the partner's question in at most 180 words, "
                  f"in English, for an operating/managing partner. Use the numbers from the governed data first, then explain with management commentary. "
                  f"Cite governed numbers as [Genie]. Cite board-pack facts with the exact company, file name and page from the excerpt label, e.g. [Wisla wisla_board_pack_2026_Q3.pdf p.2]; never write a placeholder like [file p.N]. End with 1-3 concrete recommended actions. Do not invent numbers.\n\n"
                  f"QUESTION: {q}\n\nGOVERNED DATA (Genie): {gtext}\n{data}\n\nBOARD PACK EXCERPTS:\n{ctx}")
        with st.spinner("Writing answer..."):
            out = w.serving_endpoints.query(LLM, messages=[ChatMessage(role=ChatMessageRole.USER, content=prompt)], max_tokens=600)
        ans = out.choices[0].message.content
        st.markdown(ans)
        if gtable is not None and not gtable.empty:
            with st.expander("Data from Genie"):
                st.dataframe(gtable, hide_index=True, width="stretch")
                st.code(gsql or "", language="sql")
        with st.expander(f"Sources ({docs.file_name.nunique()} board packs)"):
            st.dataframe(docs[["portco_id", "file_name", "page", "content"]], hide_index=True, width="stretch")
        st.session_state.chat.append({"role": "assistant", "content": ans})


st.sidebar.image(LOGO, width=230)
st.sidebar.markdown(
    f'Fund III portfolio portal<br>powered by <b>Cosmos OS</b> <a href="https://cosmosthrace.com" target="_blank">'
    f'<img src="{COSMOS_IMG}" height="18" style="vertical-align:middle" alt="Cosmos Thrace"></a>',
    unsafe_allow_html=True)
mode = st.sidebar.radio("Workspace", ["PortCo CFO reporting", "Portfolio Copilot (partners)"])
if mode.startswith("PortCo"):
    cfo_portal()
else:
    copilot()
