"""VERA - Vendor Evidence & Risk Analyst. Streamlit entry point.

Run:  streamlit run app.py
"""
from __future__ import annotations

import datetime as dt
import json
import logging

import pandas as pd
import plotly.express as px
import streamlit as st

from providers import build_narrator, DEMO_LABEL
from config.settings import get_settings
from database.repository import CRITICALITIES, Repository
from frameworks.controls import list_controls
from modules.contradiction_detection.detector import KIND_CONFIRMED
from modules.document_intelligence.extractor import DocumentError
from modules.fourth_party_risk.analysis import build_dependency_figure
from modules.monitoring.monitor import run_checks
from modules.reporting.bundle import controls_csv, generate_pdf
from modules.risk_engine.calculator import DEFAULT_CONFIG
from modules.vendor_management.service import ingest_document, run_assessment
from sample_data.generate_samples import seed_sample_dataset

logging.basicConfig(level=logging.INFO)
st.set_page_config(page_title="VERA | Vendor Evidence & Risk Analyst", layout="wide", page_icon=":shield:")
SETTINGS = get_settings()

NAVY = "#1F2A44"
GREEN = "#2E9E6A"
BLUE = "#2E86C1"

st.markdown(f"""
<style>
[data-testid="stSidebar"] {{ background:{NAVY}; }}
[data-testid="stSidebar"] * {{ color:#E8EEF5; }}
div[data-testid="stMetric"] {{ background:white; border:1px solid #E3E8EF; border-radius:10px; padding:12px 16px; box-shadow:0 1px 2px rgba(0,0,0,.04); }}
h1,h2,h3 {{ color:{NAVY}; }}
.vera-badge {{ display:inline-block; padding:2px 10px; border-radius:12px; background:#FDF2E9; color:#9A4A00; font-size:12px; }}
.vera-badge-ok {{ background:#E8F6EF; color:#1E7A4F; }}
</style>
""", unsafe_allow_html=True)


@st.cache_resource
def get_repo() -> Repository:
    return Repository(SETTINGS.db_path)


repo = get_repo()
SECTIONS = ["Overview", "Vendor Registry", "Vendor Assessment", "Evidence Intelligence", "Contradiction Analysis",
            "Fourth-Party Risk", "Risk Analytics", "Questionnaires", "Reports", "Settings"]


def vendor_picker(label: str, key: str):
    vendors = repo.list_vendors()
    if not vendors:
        st.info("No vendors yet. Add one in Vendor Registry or load the synthetic dataset in Settings.")
        return None
    names = {v.name: v.id for v in vendors}
    chosen = st.selectbox(label, list(names.keys()), key=key)
    return repo.get_vendor(names[chosen])


def latest_result(vendor_id: int):
    a = repo.latest_assessment(vendor_id)
    if a is None:
        return None, None, None
    return a, json.loads(a.results_json), json.loads(a.breakdown_json)


def badge(text: str, ok: bool = False) -> str:
    return f'<span class="vera-badge {"vera-badge-ok" if ok else ""}">{text}</span>'


# ---------- on-load monitoring (scheduled checks run each time the app loads) ----------
if "monitor_ran" not in st.session_state:
    st.session_state.monitor_ran = True
    st.session_state.alerts = run_checks(repo.list_vendors(), repo, dt.date.today())

st.sidebar.markdown("### VERA")
st.sidebar.caption("Vendor Evidence & Risk Analyst")
section = st.sidebar.radio("Navigate", SECTIONS, label_visibility="collapsed")
st.sidebar.markdown("---")
_narrator = build_narrator(SETTINGS)
st.sidebar.caption(f"AI engine: {getattr(_narrator, 'label', DEMO_LABEL)}")
st.sidebar.caption("All sample data is fictional.")


# ================= Overview =================
if section == "Overview":
    st.title("Overview")
    vendors = repo.list_vendors()
    if not vendors:
        st.info("The portfolio is empty. Go to Settings and load the synthetic sample dataset to explore VERA.")
    latest_rows = []
    for v in vendors:
        a = repo.latest_assessment(v.id)
        if a:
            latest_rows.append({"vendor": v.name, "criticality": v.criticality, "residual": a.residual_score,
                                "residual_category": a.residual_category, "reliability": a.evidence_reliability_label})
    open_findings = [f for f in repo.list_findings() if f.status == "Open"]
    pending = sum(1 for v in vendors for q in repo.list_questionnaire(v.id) if q.status != "Resolved")
    horizon = dt.date.today() + dt.timedelta(days=90)
    expiries = [{"vendor": v.name, "document": d.filename, "expires": d.expiry_date}
                for v in vendors for d in repo.list_documents(v.id) if d.expiry_date and d.expiry_date <= horizon]
    reassess = [a for a in st.session_state.alerts if a.category == "reassessment"]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total vendors", len(vendors))
    c2.metric("Requiring reassessment", len({a.vendor for a in reassess}))
    c3.metric("High / Critical residual", sum(1 for r in latest_rows if r["residual_category"] in ("High", "Critical")))
    c4.metric("Open findings", len(open_findings))
    c5, c6, c7 = st.columns(3)
    c5.metric("Pending or open questionnaire items", pending)
    c6.metric("Documents expiring within 90 days or expired", len(expiries))
    c7.metric("Monitoring alerts", len(st.session_state.alerts))

    left, right = st.columns(2)
    with left:
        st.subheader("Vendors by criticality")
        if vendors:
            df = pd.DataFrame([{"criticality": c, "count": sum(1 for v in vendors if v.criticality == c)} for c in CRITICALITIES])
            st.plotly_chart(px.bar(df, x="criticality", y="count", color="criticality",
                                   color_discrete_sequence=[NAVY, BLUE, GREEN, "#95A5A6"]).update_layout(showlegend=False, height=320),
                            use_container_width=True)
    with right:
        st.subheader("Evidence reliability distribution")
        if latest_rows:
            df = pd.DataFrame(latest_rows).groupby("reliability").size().reset_index(name="vendors")
            st.plotly_chart(px.pie(df, names="reliability", values="vendors", hole=0.45,
                                   color_discrete_sequence=[GREEN, BLUE, "#E67E22"]).update_layout(height=320),
                            use_container_width=True)
        else:
            st.caption("Run an assessment to see reliability.")

    st.subheader("Upcoming document expirations")
    if expiries:
        st.dataframe(pd.DataFrame(expiries), use_container_width=True, hide_index=True)
    else:
        st.caption("No documents expire within 90 days.")

    st.subheader("Monitoring alerts")
    if st.session_state.alerts:
        st.dataframe(pd.DataFrame([{"severity": a.severity, "category": a.category, "vendor": a.vendor, "message": a.message}
                                   for a in st.session_state.alerts]), use_container_width=True, hide_index=True)
    else:
        st.caption("No alerts.")
    if st.button("Refresh checks"):
        st.session_state.alerts = run_checks(repo.list_vendors(), repo, dt.date.today())
        st.rerun()


# ================= Vendor Registry =================
elif section == "Vendor Registry":
    st.title("Vendor Registry")
    vendors = repo.list_vendors()
    if vendors:
        st.dataframe(pd.DataFrame([{
            "Vendor": v.name, "Industry": v.industry, "Criticality": v.criticality, "Data access": v.data_access_level,
            "Personal": v.processes_personal_data, "Financial": v.processes_financial_data,
            "Confidential": v.processes_confidential_data, "Country": v.country, "Cloud": v.cloud_provider,
            "Owner": v.business_owner,
        } for v in vendors]), use_container_width=True, hide_index=True)

    fields_tpl = dict(industry="", service_description="", criticality="Medium", data_access_level="None",
                      processes_personal_data=False, processes_financial_data=False, processes_confidential_data=False,
                      contact_name="", contact_email="", country="", cloud_provider="", business_owner="")
    with st.expander("Add a vendor", expanded=not vendors):
        with st.form("add_vendor"):
            name = st.text_input("Vendor name *")
            c1, c2 = st.columns(2)
            industry = c1.text_input("Industry")
            criticality = c2.selectbox("Criticality", CRITICALITIES, index=2)
            service = st.text_area("Service description")
            c3, c4, c5 = st.columns(3)
            access = c3.selectbox("Data access level", ["None", "Read-only", "Limited", "Standard", "Privileged", "Admin"], index=2)
            country = c4.text_input("Country")
            cloud = c5.text_input("Cloud provider")
            c6, c7, c8 = st.columns(3)
            personal = c6.checkbox("Processes personal data")
            financial = c7.checkbox("Processes financial data")
            conf = c8.checkbox("Processes confidential information")
            c9, c10 = st.columns(2)
            contact = c9.text_input("Contact name")
            email = c10.text_input("Contact email")
            owner = st.text_input("Business owner")
            if st.form_submit_button("Create vendor"):
                try:
                    repo.create_vendor(name=name, industry=industry, service_description=service, criticality=criticality,
                                       data_access_level=access, processes_personal_data=personal, processes_financial_data=financial,
                                       processes_confidential_data=conf, contact_name=contact, contact_email=email,
                                       country=country, cloud_provider=cloud, business_owner=owner)
                    st.success("Vendor created.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

    if vendors:
        with st.expander("Edit or delete a vendor"):
            v = vendor_picker("Vendor", "edit_pick")
            if v:
                with st.form("edit_vendor"):
                    e1, e2 = st.columns(2)
                    new_ind = e1.text_input("Industry", v.industry)
                    new_crit = e2.selectbox("Criticality", CRITICALITIES, index=CRITICALITIES.index(v.criticality))
                    new_svc = st.text_area("Service description", v.service_description)
                    e3, e4, e5 = st.columns(3)
                    new_country = e3.text_input("Country", v.country)
                    new_cloud = e4.text_input("Cloud provider", v.cloud_provider)
                    new_owner = e5.text_input("Business owner", v.business_owner)
                    if st.form_submit_button("Save changes"):
                        repo.update_vendor(v.id, industry=new_ind, criticality=new_crit, service_description=new_svc,
                                           country=new_country, cloud_provider=new_cloud, business_owner=new_owner)
                        st.success("Saved.")
                        st.rerun()
                confirm = st.checkbox(f"I understand that deleting {v.name} also deletes its documents and assessments.")
                if st.button("Delete vendor", disabled=not confirm, type="secondary"):
                    repo.delete_vendor(v.id)
                    st.rerun()


# ================= Vendor Assessment =================
elif section == "Vendor Assessment":
    st.title("Vendor Assessment")
    v = vendor_picker("Vendor", "assess_pick")
    if v:
        st.markdown(f"**{v.name}** | {badge(v.criticality)} | {v.service_description}", unsafe_allow_html=True)
        st.subheader("1. Upload evidence")
        uploads = st.file_uploader("PDF, DOCX, TXT or CSV (multiple files allowed)", type=["pdf", "docx", "txt", "csv"],
                                   accept_multiple_files=True, key=f"up_{v.id}")
        if uploads and st.button("Process uploaded files"):
            for up in uploads:
                try:
                    info = ingest_document(repo, v.id, up.name, up.getvalue(), SETTINGS)
                    st.success(f"{up.name}: classified as {info['doc_type']}; {info['claims']} claim(s), "
                               f"{info['subprocessors']} subprocessor row(s).")
                    for w in info["warnings"]:
                        st.warning(f"{up.name}: {w}")
                except DocumentError as exc:
                    st.error(f"{up.name}: {exc}")
            st.info("Upload processed. The document list below is refreshed on your next interaction.")

        docs = repo.list_documents(v.id)
        if docs:
            st.dataframe(pd.DataFrame([{
                "Document": d.filename, "Type": d.doc_type, "Title": d.title, "Published": d.publication_date,
                "Expires": d.expiry_date, "Pages": d.page_count, "Uploaded": d.uploaded_at.strftime("%Y-%m-%d"),
            } for d in docs]), use_container_width=True, hide_index=True)
            with st.expander("Remove a document"):
                target = st.selectbox("Document", [d.filename for d in docs], key="del_doc")
                if st.button("Remove selected document"):
                    repo.delete_document(next(d.id for d in docs if d.filename == target))
                    st.rerun()
        else:
            st.caption("No documents uploaded yet.")

        st.subheader("2. Run assessment")
        if st.button("Run evidence and risk assessment", type="primary", disabled=not docs):
            with st.spinner("Scoring evidence and calculating risk..."):
                out = run_assessment(repo, v.id, SETTINGS, provider=build_narrator(SETTINGS))
            st.session_state.last_run = out["assessment"].id
            st.success("Assessment saved.")
            st.rerun()

        a, res, breakdown = latest_result(v.id)
        if a:
            st.subheader("Risk summary")
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Inherent risk", f"{a.inherent_score:.2f}", a.inherent_category)
            m2.metric("Control effectiveness", a.control_effectiveness)
            m3.metric("Residual risk", f"{a.residual_score:.2f}", a.residual_category)
            m4.metric("Evidence reliability", f"{a.evidence_reliability:.0f}/100", a.evidence_reliability_label)
            st.caption(f"Confidence in assessment: {a.confidence:.0%}. Reliability is reported separately and does not change residual risk.")

            st.subheader("Control assessment")
            st.dataframe(pd.DataFrame([{"Control": c["control_id"], "Name": c["control_name"], "Status": c["status"],
                                        "Quality": round(c["quality_score"]), "Confidence": c["confidence_label"]}
                                       for c in res["controls"]]), use_container_width=True, hide_index=True)

            st.subheader("AI-assisted observations")
            ai = res.get("ai", {})
            st.markdown(f'{badge("Generated by: " + ai.get("engine_label", "unknown"), ai.get("is_ai_generated", False))}',
                        unsafe_allow_html=True)
            if ai.get("note"):
                st.warning(ai["note"])
            st.write(ai.get("executive_summary", ""))
            for o in ai.get("key_observations", []):
                st.markdown(f"- {o}")

            with st.expander("How every score was calculated"):
                for step in breakdown.get("steps", []):
                    st.code(step, language=None)

            st.subheader("Human review")
            note = st.text_input("Assessor note")
            d1, d2 = st.columns(2)
            if d1.button("Approve assessment"):
                repo.log_action("assessor_approved", v.id, note or "approved without note")
                st.success("Recorded in audit log.")
            if d2.button("Reject assessment"):
                repo.log_action("assessor_rejected", v.id, note or "rejected without note")
                st.warning("Recorded in audit log.")


# ================= Evidence Intelligence =================
elif section == "Evidence Intelligence":
    st.title("Evidence Intelligence")
    v = vendor_picker("Vendor", "ev_pick")
    if v:
        a, res, _ = latest_result(v.id)
        if not res:
            st.info("Run an assessment for this vendor first.")
        else:
            statuses = sorted({c["status"] for c in res["controls"]})
            chosen = st.multiselect("Filter by status", statuses, default=statuses)
            rows = [c for c in res["controls"] if c["status"] in chosen]
            dims = pd.DataFrame([{"control": c["control_id"], **c["dimensions"]} for c in rows])
            if not dims.empty:
                st.plotly_chart(px.bar(dims.melt(id_vars="control", var_name="dimension", value_name="score"),
                                       x="control", y="score", color="dimension", barmode="group",
                                       color_discrete_sequence=[NAVY, BLUE, GREEN, "#E67E22", "#8E44AD"]).update_layout(height=380),
                                use_container_width=True)
            for c in rows:
                with st.expander(f"{c['control_id']} {c['control_name']}: {c['status']} (quality {c['quality_score']:.0f})"):
                    st.write(c["explanation"])
                    st.markdown("**Missing information**")
                    for m in c["missing_information"] or ["None recorded."]:
                        st.markdown(f"- {m}")
                    st.markdown("**Supporting references**")
                    for r in c["supporting_references"] or [{"document": "none", "reference": "", "type": ""}]:
                        st.markdown(f"- {r['document']} {r['reference']} ({r['type']})")
                    st.caption("Confidence: " + c["confidence_label"] + f" ({c['confidence']:.0%})")


# ================= Contradiction Analysis =================
elif section == "Contradiction Analysis":
    st.title("Contradiction Analysis")
    st.caption("Confirmed contradictions are opposing statements on the same scope. Potential inconsistencies overlap or differ in scope and need clarification. Different scopes alone are not treated as contradictions.")
    v = vendor_picker("Vendor", "ct_pick")
    if v:
        findings = [f for f in repo.list_findings(v.id) if not f.kind.startswith(("evidence_gap", "fourth_party"))]
        if not findings:
            st.success("No contradictions or inconsistencies detected across the submitted documents.")
        for f in findings:
            label = "Confirmed contradiction" if f.kind == KIND_CONFIRMED else "Potential inconsistency"
            with st.expander(f"[{f.severity}] {label}: {f.title} | {f.status}"):
                st.write(f.detail)
                st.markdown(f"**Source 1:** {f.source_a}")
                st.markdown(f"**Source 2:** {f.source_b}")
                st.markdown(f"**Suggested clarification question:** {f.clarification_question}")
                new_status = st.radio("Status", ["Open", "Resolved"], index=0 if f.status == "Open" else 1,
                                      horizontal=True, key=f"fs_{f.id}")
                if new_status != f.status and st.button("Update status", key=f"fb_{f.id}"):
                    repo.set_finding_status(f.id, new_status)
                    st.rerun()


# ================= Fourth-Party Risk =================
elif section == "Fourth-Party Risk":
    st.title("Fourth-Party Risk")
    v = vendor_picker("Vendor", "fp_pick")
    if v:
        subs = repo.list_subprocessors(v.id)
        rows = [{"Subprocessor": s.name, "Service": s.service_provided, "Data handled": s.data_handled,
                 "Hosting": s.hosting_country or "not disclosed", "Criticality": s.criticality,
                 "Parent": s.parent_vendor, "Security info": "Yes" if s.security_info_provided else "No",
                 "Source": s.source_ref or "manual entry"} for s in subs]
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            sub_dicts = [{"name": s.name, "service_provided": s.service_provided, "data_handled": s.data_handled,
                          "hosting_country": s.hosting_country, "criticality": s.criticality, "parent_vendor": s.parent_vendor,
                          "security_info_provided": s.security_info_provided, "disclosed_in_document": s.disclosed_in_document,
                          "source_ref": s.source_ref} for s in subs]
            st.plotly_chart(build_dependency_figure(v.name, sub_dicts), use_container_width=True)
            from modules.fourth_party_risk.analysis import analyse
            flags = analyse(v.name, v.cloud_provider, sub_dicts).flags
            st.subheader("Flags")
            if flags:
                st.dataframe(pd.DataFrame([{"Severity": f.severity, "Type": f.kind.replace("_", " "),
                                            "Subject": f.subject, "Detail": f.detail} for f in flags]),
                             use_container_width=True, hide_index=True)
            else:
                st.caption("No fourth-party flags.")
        else:
            st.info("No subprocessors recorded. Upload a subprocessor register, or add one below.")

        with st.expander("Add or correct a subprocessor (manual entry)"):
            with st.form("add_sub"):
                n = st.text_input("Name *")
                s1, s2 = st.columns(2)
                svc = s1.text_input("Service provided")
                data = s2.text_input("Data handled")
                s3, s4, s5 = st.columns(3)
                host = s3.text_input("Hosting country")
                crit = s4.selectbox("Criticality", ["Unknown", "Critical", "High", "Medium", "Low"])
                parent = s5.text_input("Parent vendor")
                secinfo = st.checkbox("Security assurance report available")
                if st.form_submit_button("Save subprocessor") and n.strip():
                    existing = [{k: getattr(s, k) for k in ("name", "service_provided", "data_handled", "hosting_country",
                                                             "criticality", "parent_vendor", "security_info_provided",
                                                             "disclosed_in_document", "source_ref")} for s in subs]
                    existing = [e for e in existing if e["name"].lower() != n.strip().lower()]
                    existing.append({"name": n.strip(), "service_provided": svc, "data_handled": data, "hosting_country": host,
                                     "criticality": crit, "parent_vendor": parent, "security_info_provided": secinfo,
                                     "disclosed_in_document": "manual entry", "source_ref": "manual entry"})
                    repo.replace_subprocessors(v.id, existing)
                    st.rerun()


# ================= Risk Analytics =================
elif section == "Risk Analytics":
    st.title("Risk Analytics")
    rows = []
    for v in repo.list_vendors():
        a = repo.latest_assessment(v.id)
        if a:
            rows.append({"Vendor": v.name, "Inherent": a.inherent_score, "Residual": a.residual_score,
                         "Residual category": a.residual_category, "Reliability": a.evidence_reliability,
                         "Effectiveness": a.control_effectiveness, "Confidence": a.confidence})
    if not rows:
        st.info("Run at least one assessment to see analytics.")
    else:
        df = pd.DataFrame(rows)
        st.plotly_chart(px.scatter(df, x="Inherent", y="Residual", color="Residual category", text="Vendor", size="Reliability",
                                   range_x=[1, 5], range_y=[1, 5],
                                   color_discrete_map={"Low": GREEN, "Medium": BLUE, "High": "#E67E22", "Critical": "#C0392B"})
                        .update_traces(textposition="top center").update_layout(height=460),
                        use_container_width=True)
        st.dataframe(df, use_container_width=True, hide_index=True)

    st.subheader("Scoring configuration")
    st.caption("Weights and thresholds are defined in modules/risk_engine/calculator.py (DEFAULT_CONFIG). Python computes every score.")
    st.dataframe(pd.DataFrame([{"Inherent factor": k, "Weight": w} for k, w in DEFAULT_CONFIG["inherent_weights"].items()]),
                 hide_index=True, use_container_width=True)
    st.dataframe(pd.DataFrame([{"Effectiveness": k, "Residual credit": w} for k, w in DEFAULT_CONFIG["control_credit"].items()]),
                 hide_index=True, use_container_width=True)


# ================= Questionnaires =================
elif section == "Questionnaires":
    st.title("Intelligent Vendor Questionnaire")
    v = vendor_picker("Vendor", "q_pick")
    if v:
        items = repo.list_questionnaire(v.id)
        if not items:
            st.info("No questionnaire items. Run an assessment to generate follow-up questions.")
        for it in items:
            with st.expander(f"[{it.priority}] {it.question}"):
                st.markdown(f"**Related control:** {it.related_control or 'n/a'}")
                st.markdown(f"**Reason for asking:** {it.reason}")
                st.markdown(f"**Expected evidence:** {it.expected_evidence}")
                choice = st.radio("Response status", ["Pending", "Received", "Resolved"],
                                  index=["Pending", "Received", "Resolved"].index(it.status), horizontal=True,
                                  key=f"qs_{it.id}")
                if choice != it.status and st.button("Save status", key=f"qb_{it.id}"):
                    repo.set_questionnaire_status(it.id, choice)
                    st.rerun()


# ================= Reports =================
elif section == "Reports":
    st.title("Reports and Audit Trail")
    v = vendor_picker("Vendor", "rp_pick")
    if v:
        a, _, _ = latest_result(v.id)
        if not a:
            st.info("Run an assessment before generating a report.")
        else:
            c1, c2 = st.columns(2)
            if c1.button("Generate PDF report"):
                path = generate_pdf(repo, v.id, SETTINGS)
                st.session_state.last_pdf = str(path)
            if st.session_state.get("last_pdf"):
                from pathlib import Path
                p = Path(st.session_state.last_pdf)
                if p.exists():
                    st.download_button("Download PDF", p.read_bytes(), file_name=p.name, mime="application/pdf")
            c2.download_button("Download control results (CSV)", controls_csv(repo, v.id),
                               file_name=f"VERA_{v.name[:30].replace(' ', '_')}_controls.csv", mime="text/csv")

    st.subheader("Audit log")
    logs = repo.list_audit(300)
    st.dataframe(pd.DataFrame([{"Time": l.timestamp.strftime("%Y-%m-%d %H:%M:%S"), "Action": l.action,
                                "Vendor ID": l.vendor_id, "Detail": l.detail} for l in logs]),
                 use_container_width=True, hide_index=True)


# ================= Settings =================
elif section == "Settings":
    st.title("Settings")
    st.subheader("AI engine")
    narrator = build_narrator(SETTINGS)
    st.write(f"Active provider: **{getattr(narrator, 'label', DEMO_LABEL)}**")
    st.caption("Set VERA_AI_PROVIDER and the matching API key in a .env file (see .env.example). Without a key the demo engine is used and is labelled as such.")
    st.subheader("Upload limits")
    st.write(f"Maximum file size: {SETTINGS.max_upload_bytes // (1024 * 1024)} MB. Allowed types: {', '.join(SETTINGS.allowed_extensions)}")
    st.subheader("Synthetic sample dataset")
    st.write("Adds three fictional vendors (cloud hosting, HR SaaS, payment processing) with synthetic documents. Safe to run repeatedly.")
    if st.button("Load synthetic sample dataset"):
        with st.spinner("Generating and ingesting sample documents..."):
            summary = seed_sample_dataset(repo, SETTINGS)
        st.success(f"Vendors created: {summary['vendors_created']}. Documents ingested: {summary['documents_ingested']}.")
        for err in summary["errors"]:
            st.error(err)
        st.rerun()
    st.subheader("Control library")
    st.dataframe(pd.DataFrame([{"ID": c.control_id, "Framework": c.framework, "Control": c.name,
                                "Risk category": c.risk_category} for c in list_controls()]),
                 use_container_width=True, hide_index=True)
    st.caption("Framework mappings are topical cross-references only. Frameworks are not treated as equivalent.")
