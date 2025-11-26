import os

from langchain_huggingface import HuggingFaceEmbeddings
from langchain_pinecone import PineconeVectorStore
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pinecone import Pinecone, ServerlessSpec

from config import EMBED_MODEL, PINECONE_API_KEY, PINECONE_ENVIRONMENT, PINECONE_INDEX_NAME

if not PINECONE_API_KEY:
    raise RuntimeError("PINECONE_API_KEY must be provided")

os.environ.setdefault("PINECONE_API_KEY", PINECONE_API_KEY)

pc = Pinecone(api_key=PINECONE_API_KEY)
embeddings = HuggingFaceEmbeddings(model_name=EMBED_MODEL)
INDEX_NAME = PINECONE_INDEX_NAME or "langgraph-rag-index"


def _ensure_index_exists() -> None:
    existing = pc.list_indexes().names()
    if INDEX_NAME in existing:
        return

    pc.create_index(
        name=INDEX_NAME,
        dimension=384,
        metric="cosine",
        spec=ServerlessSpec(cloud=os.getenv("PINECONE_CLOUD", "aws"), region=PINECONE_ENVIRONMENT),
    )


def get_retriever():
    _ensure_index_exists()
    vectorstore = PineconeVectorStore(index_name=INDEX_NAME, embedding=embeddings)
    return vectorstore.as_retriever()


def add_document_to_vectorstore(text_content: str):
    if not text_content:
        raise ValueError("Document content cannot be empty.")

    _ensure_index_exists()
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        add_start_index=True,
    )

    documents = text_splitter.create_documents([text_content])
    vectorstore = PineconeVectorStore(index_name=INDEX_NAME, embedding=embeddings)
    vectorstore.add_documents(documents)
