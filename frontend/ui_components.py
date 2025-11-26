import streamlit as st

from backend_api import fetch_upload_status, upload_document_to_backend


def display_header():
    st.set_page_config(page_title="AI Agent Chatbot", layout="wide")
    st.title("🤖 AI Agent Chatbot")
    st.markdown("Ask me anything! Upload PDFs to teach the agent and let it decide when to reach out to the web.")
    st.markdown("---")


def render_document_upload_section(fastapi_base_url: str):
    st.header("Upload Document to Knowledge Base")
    with st.expander("Upload New Document (PDF Only)"):
        uploaded_file = st.file_uploader("Choose a PDF file", type="pdf", key="pdf_uploader")

        col_upload, col_refresh = st.columns([1, 1])
        with col_upload:
            if st.button("Upload PDF", key="upload_pdf_button"):
                if uploaded_file is not None:
                    with st.spinner(f"Uploading {uploaded_file.name}..."):
                        try:
                            upload_data = upload_document_to_backend(fastapi_base_url, uploaded_file)
                            st.success(
                                f"Queued '{upload_data.get('filename')}' for processing. Job ID: {upload_data.get('job_id')}"
                            )
                            st.session_state.upload_jobs.append(
                                {
                                    "file_id": upload_data.get("file_id"),
                                    "name": upload_data.get("filename"),
                                    "status": upload_data.get("status"),
                                    "job_id": upload_data.get("job_id"),
                                }
                            )
                        except Exception as e:  # pragma: no cover - UI feedback only
                            st.error(f"An error occurred during upload: {e}")
                else:
                    st.warning("Please upload a PDF file before clicking 'Upload PDF'.")
        with col_refresh:
            if st.button("Refresh Statuses", key="refresh_upload_status"):
                _refresh_upload_statuses(fastapi_base_url)

        if st.session_state.upload_jobs:
            st.markdown("### Active Uploads")
            for job in st.session_state.upload_jobs:
                status = job.get("status", "queued").upper()
                status_badge = _format_status_badge(status)
                with st.container():
                    st.write(f"📄 **{job.get('name', 'Untitled')}** — {status_badge}")
                    st.caption(f"File ID: {job.get('file_id')} | Job ID: {job.get('job_id', 'n/a')}")
                    if job.get("result"):
                        st.info(job["result"])
                    if job.get("error"):
                        st.error(job["error"])
    st.markdown("---")


def _refresh_upload_statuses(fastapi_base_url: str) -> None:
    updated_jobs = []
    for job in st.session_state.upload_jobs:
        file_id = job.get("file_id")
        if not file_id:
            updated_jobs.append(job)
            continue
        try:
            payload = fetch_upload_status(fastapi_base_url, file_id)
            updated_jobs.append({**job, **payload, "status": payload.get("status", job.get("status"))})
        except Exception as exc:  # pragma: no cover - UI feedback only
            st.warning(f"Could not refresh status for {job.get('name', file_id)}: {exc}")
            updated_jobs.append(job)
    st.session_state.upload_jobs = updated_jobs


def _format_status_badge(status: str) -> str:
    status = status.lower()
    if status in {"processed", "embedding"}:
        return f"✅ {status.title()}"
    if status in {"failed"}:
        return f"❌ {status.title()}"
    if status in {"processing", "queued", "analyzing", "converting_to_images"}:
        return f"⏳ {status.replace('_', ' ').title()}"
    return status.title()


def render_agent_settings_section():
    st.header("Agent Settings")
    st.session_state.web_search_enabled = st.checkbox(
        "Enable Web Search (🌐)",
        value=st.session_state.web_search_enabled,
        help="Allow the agent to call web search when the knowledge base is insufficient.",
    )
    st.markdown("---")


def display_chat_history():
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])


def display_trace_events(trace_events: list):
    if trace_events:
        with st.expander("🔬 Agent Workflow Trace"):
            for event in trace_events:
                icon_map = {
                    "router": "➡️",
                    "rag_lookup": "📚",
                    "web_search": "🌐",
                    "answer": "💡",
                    "__end__": "✅",
                }
                icon = icon_map.get(event["node_name"], "⚙️")

                st.subheader(f"{icon} Step {event['step']}: {event['node_name']}")
                st.write(f"**Description:** {event['description']}")

                if event["node_name"] == "rag_lookup" and "sufficiency_verdict" in event["details"]:
                    verdict = event["details"]["sufficiency_verdict"]
                    if verdict == "Sufficient":
                        st.success(f"**RAG Verdict:** {verdict} - Relevant info found in Knowledge Base.")
                    else:
                        st.warning(
                            f"**RAG Verdict:** {verdict} - No sufficient info in Knowledge Base. Diverting to Web Search."
                        )

                    if "retrieved_content_summary" in event["details"]:
                        st.markdown(
                            f"**Retrieved Content Summary:** `{event['details']['retrieved_content_summary']}`"
                        )
                elif event["node_name"] == "web_search" and "retrieved_content_summary" in event["details"]:
                    st.markdown(f"**Web Search Content Summary:** `{event['details']['retrieved_content_summary']}`")
                elif event["details"]:
                    st.json(event["details"])

                st.markdown("---")
