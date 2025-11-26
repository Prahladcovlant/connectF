# 📄 PDF Connect

Unified platform that blends a LangGraph-powered chat agent, Retrieval-Augmented Generation (RAG), and a scalable PDF ingestion pipeline backed by Redis queues, MongoDB, Pinecone, and optional OpenAI vision analysis.

## ✨ Highlights
- **Dual Brain** – Streamlit chat UI talks to a FastAPI backend running a LangGraph agent that routes between Pinecone RAG and Tavily web search with Groq Llama 3.
- **Queued Ingestion** – PDF uploads are saved to disk, logged in MongoDB, and processed asynchronously through Redis/RQ workers for reliable scale.
- **Vector + Vision Processing** – Workers extract text for Pinecone embeddings and optionally convert pages to images for OpenAI-based insight generation.
- **Transparent Ops** – Frontend surfaces live upload statuses, job IDs, and agent trace events per conversation thread.
- **Cloud Ready** – Drop-in environment variables for Pinecone, Redis, Mongo, Tavily, Groq, and OpenAI. Docker/compose friendly.

## 🗂️ Repository Layout
```
connectF/
├── backend/
│   ├── main.py              # FastAPI app (chat + uploads + status)
│   ├── agent.py             # LangGraph workflow
│   ├── vectorstore.py       # Pinecone + HuggingFace embeddings
│   ├── queue/               # Redis queue + worker job
│   ├── db/                  # Motor (Mongo) helpers
│   └── utils/               # Async file helpers
├── frontend/
│   ├── app.py               # Streamlit UI
│   ├── backend_api.py       # REST helpers
│   └── ui_components.py     # Upload + chat components
├── requirements.txt
└── .env.example
```

## 🚀 Getting Started
1. **Clone & install**
   ```bash
   git clone https://github.com/Prahladcovlant/connectF.git
   cd connectF
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Environment**
   - Copy `.env.example` to `.env` and fill in keys for Groq, Tavily, Pinecone, Mongo, Redis, etc.
   - Ensure Poppler is installed for `pdf2image` (e.g., `brew install poppler`).

3. **Infra services**
   - Start MongoDB and Redis locally or point the env vars to managed services.
   - Create a Pinecone serverless index matching `.env` values.

4. **Run backend**
   ```bash
   cd backend
   uvicorn main:app --host 0.0.0.0 --port 8000 --reload
   ```

5. **Run worker** (new shell, same env)
   ```bash
   cd backend
   rq worker pdf_ingest
   ```

6. **Run frontend**
   ```bash
   streamlit run frontend/app.py
   ```

## 📤 Upload Pipeline
1. User uploads a PDF from the Streamlit UI.
2. FastAPI stores metadata in Mongo, writes the file to `UPLOAD_ROOT`, and enqueues work on Redis/RQ.
3. Worker converts the PDF to text for Pinecone embeddings, optionally generates image-based analysis with OpenAI, and updates Mongo with status/result/error.
4. UI polls `/upload-document/{file_id}` to render live statuses and insights.

## 💬 Chat Flow
- Each chat session is keyed by a UUID so multiple users can converse simultaneously.
- Router decides between Pinecone RAG and Tavily based on the query + UI toggle.
- Agent trace is streamed back so users see every LangGraph node execution.

## 🧪 Testing Endpoints
```bash
# Health
curl http://localhost:8000/health

# Upload (multipart)
curl -F "file=@sample.pdf" http://localhost:8000/upload-document/

# Poll status
curl http://localhost:8000/upload-document/<file_id>

# Chat
curl -X POST http://localhost:8000/chat/ \
     -H "Content-Type: application/json" \
     -d '{"session_id": "demo", "query": "What is diabetes?", "enable_web_search": true}'
```

## 🧱 Tech Stack
- **Frontend:** Streamlit
- **Backend:** FastAPI, LangGraph, LangChain, Groq Llama 3, Tavily
- **Data:** Pinecone, MongoDB (Motor), Redis + RQ, pdf2image, HuggingFace embeddings
- **Workers:** Async Mongo updates, OpenAI optional analysis

## 📌 Roadmap Ideas
- Auth + tenant-aware namespaces per upload
- Structured streaming responses for chat
- Additional worker triggers (notifications, summaries)
- Docker Compose for one-click local orchestration

Built with ❤️ to connect PDFs, queues, and chat intelligence.
