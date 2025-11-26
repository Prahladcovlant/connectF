import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import FastAPI, File, HTTPException, Path as FastAPIPath, UploadFile, status
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel, Field

from agent import rag_agent
from db.collections.files import files_collection
from queue.q import q
from queue.workers import process_file
from utils.file import save_to_disk

# Initialize FastAPI app
app = FastAPI(
    title="PDF Connect",
    description="Unified RAG agent with queued PDF ingestion pipeline.",
    version="1.0.0",
)

UPLOAD_ROOT = Path(os.getenv("UPLOAD_ROOT", "/tmp/connectf/uploads"))
UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)

# --- Pydantic Models for API ---
class TraceEvent(BaseModel):
    step: int
    node_name: str
    description: str
    details: Dict[str, Any] = Field(default_factory=dict)
    event_type: str


class QueryRequest(BaseModel):
    session_id: str
    query: str
    enable_web_search: bool = True


class AgentResponse(BaseModel):
    response: str
    trace_events: List[TraceEvent] = Field(default_factory=list)


class DocumentUploadResponse(BaseModel):
    file_id: str
    filename: str
    status: str
    job_id: Optional[str] = None


class UploadStatusResponse(BaseModel):
    file_id: str
    name: str
    status: str
    result: Optional[str] = None
    error: Optional[str] = None


# --- Document Upload Endpoint ---
@app.post("/upload-document/", response_model=DocumentUploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files are supported.",
        )

    insert_result = await files_collection.insert_one({"name": file.filename, "status": "saving"})
    file_id = str(insert_result.inserted_id)

    destination_dir = UPLOAD_ROOT / file_id
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination_path = destination_dir / file.filename

    try:
        contents = await file.read()
        await save_to_disk(contents, str(destination_path))
        await files_collection.update_one({"_id": insert_result.inserted_id}, {"$set": {"status": "queued"}})

        job = q.enqueue(process_file, file_id, str(destination_path))
        return DocumentUploadResponse(file_id=file_id, filename=file.filename, status="queued", job_id=job.id)
    except Exception as exc:
        await files_collection.update_one(
            {"_id": insert_result.inserted_id},
            {"$set": {"status": "failed", "error": str(exc)}},
        )
        raise HTTPException(status_code=500, detail=f"Failed to enqueue PDF: {exc}")


# --- Upload Status Endpoint ---
@app.get("/upload-document/{file_id}", response_model=UploadStatusResponse)
async def get_upload_status(file_id: str = FastAPIPath(..., description="Mongo document id")):
    try:
        object_id = ObjectId(file_id)
    except InvalidId as exc:
        raise HTTPException(status_code=400, detail="Invalid file id") from exc

    db_file = await files_collection.find_one({"_id": object_id})
    if not db_file:
        raise HTTPException(status_code=404, detail="File not found")

    return UploadStatusResponse(
        file_id=file_id,
        name=db_file.get("name", ""),
        status=db_file.get("status", "unknown"),
        result=db_file.get("result"),
        error=db_file.get("error"),
    )


# --- Chat Endpoint ---
@app.post("/chat/", response_model=AgentResponse)
async def chat_with_agent(request: QueryRequest):
    trace_events_for_frontend: List[TraceEvent] = []

    try:
        config = {
            "configurable": {
                "thread_id": request.session_id,
                "web_search_enabled": request.enable_web_search,
            }
        }
        inputs = {"messages": [HumanMessage(content=request.query)]}

        final_message = ""

        for i, s in enumerate(rag_agent.stream(inputs, config=config)):
            current_node_name = None
            node_output_state = None

            if "__end__" in s:
                current_node_name = "__end__"
                node_output_state = s["__end__"]
            else:
                current_node_name = list(s.keys())[0]
                node_output_state = s[current_node_name]

            event_description = f"Executing node: {current_node_name}"
            event_details: Dict[str, Any] = {}
            event_type = "generic_node_execution"

            if current_node_name == "router":
                route_decision = node_output_state.get("route")
                initial_decision = node_output_state.get("initial_router_decision", route_decision)
                override_reason = node_output_state.get("router_override_reason")

                if override_reason:
                    event_description = (
                        f"Router initially decided: '{initial_decision}'. "
                        f"Overridden to: '{route_decision}' because {override_reason}."
                    )
                    event_details = {
                        "initial_decision": initial_decision,
                        "final_decision": route_decision,
                        "override_reason": override_reason,
                    }
                else:
                    event_description = f"Router decided: '{route_decision}'"
                    event_details = {"decision": route_decision, "reason": "Based on initial query analysis."}
                event_type = "router_decision"
            elif current_node_name == "rag_lookup":
                rag_content_summary = node_output_state.get("rag", "")[:200] + "..."
                rag_sufficient = node_output_state.get("route") == "answer"

                if rag_sufficient:
                    event_description = "RAG lookup performed. Content deemed sufficient."
                    event_details = {
                        "retrieved_content_summary": rag_content_summary,
                        "sufficiency_verdict": "Sufficient",
                    }
                else:
                    event_description = "RAG lookup performed. Content not sufficient. Switching to web search."
                    event_details = {
                        "retrieved_content_summary": rag_content_summary,
                        "sufficiency_verdict": "Not Sufficient",
                    }

                event_type = "rag_action"
            elif current_node_name == "web_search":
                web_content_summary = node_output_state.get("web", "")[:200] + "..."
                event_description = "Web search performed. Results retrieved."
                event_details = {"retrieved_content_summary": web_content_summary}
                event_type = "web_action"
            elif current_node_name == "answer":
                event_description = "Generating final answer using gathered context."
                event_type = "answer_generation"
            elif current_node_name == "__end__":
                event_description = "Agent process completed."
                event_type = "process_end"

            trace_events_for_frontend.append(
                TraceEvent(
                    step=i + 1,
                    node_name=current_node_name,
                    description=event_description,
                    details=event_details,
                    event_type=event_type,
                )
            )

        final_actual_state_dict: Optional[Dict[str, Any]] = None
        if s:
            if "__end__" in s:
                final_actual_state_dict = s["__end__"]
            else:
                if list(s.keys()):
                    final_actual_state_dict = s[list(s.keys())[0]]

        if final_actual_state_dict and "messages" in final_actual_state_dict:
            for msg in reversed(final_actual_state_dict["messages"]):
                if isinstance(msg, AIMessage):
                    final_message = msg.content
                    break

        if not final_message:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Agent did not return a valid response (final AI message not found).",
            )

        return AgentResponse(response=final_message, trace_events=trace_events_for_frontend)

    except Exception as e:  # pragma: no cover - propagated to client
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Internal Server Error: {e}")


@app.get("/health")
async def health_check():
    return {"status": "ok"}
