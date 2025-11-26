import asyncio
import base64
import os
from pathlib import Path
from typing import Optional

from bson import ObjectId
from langchain_community.document_loaders import PyPDFLoader
from openai import OpenAI
from pdf2image import convert_from_path

from ..db.collections.files import files_collection
from ..vectorstore import add_document_to_vectorstore

OPENAI_PROMPT = os.getenv(
    "UPLOAD_ANALYSIS_PROMPT",
    "Generate a concise summary and highlight risky gaps you notice in this document.",
)
OPENAI_MODEL = os.getenv("UPLOAD_ANALYSIS_MODEL", "gpt-4.1-mini")
IMAGES_DIR = Path(os.getenv("UPLOAD_IMAGES_DIR", "/tmp/connectf/uploads/images"))


def _encode_image(image_path: Path) -> str:
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode("utf-8")


async def _update_status(file_id: str, **kwargs) -> None:
    await files_collection.update_one({"_id": ObjectId(file_id)}, {"$set": kwargs})


async def _process_async(file_id: str, file_path: str) -> None:
    await _update_status(file_id, status="processing")

    loader = PyPDFLoader(file_path)
    documents = loader.load()
    if not documents:
        raise ValueError("Uploaded PDF did not contain any extractable text.")

    full_text = "\n\n".join(doc.page_content for doc in documents)

    await _update_status(file_id, status="embedding")
    add_document_to_vectorstore(full_text)

    await _update_status(file_id, status="converting_to_images")
    pages = convert_from_path(file_path)
    images: list[Path] = []
    for i, page in enumerate(pages):
        image_path = IMAGES_DIR / file_id / f"page-{i}.jpg"
        image_path.parent.mkdir(parents=True, exist_ok=True)
        page.save(image_path, "JPEG")
        images.append(image_path)

    await _update_status(file_id, status="analyzing")
    analysis = await _run_openai_analysis(images)

    await _update_status(file_id, status="processed", result=analysis)


async def _run_openai_analysis(images: list[Path]) -> Optional[str]:
    if not images:
        return None

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None

    client = OpenAI(api_key=api_key)
    encoded = _encode_image(images[0])
    response = await asyncio.to_thread(
        client.responses.create,
        model=OPENAI_MODEL,
        input=[
            {
                "role": "user",
                "content": [
                    {"type": "input_text", "text": OPENAI_PROMPT},
                    {"type": "input_image", "image_url": f"data:image/jpeg;base64,{encoded}"},
                ],
            }
        ],
    )
    return getattr(response, "output_text", None)


def process_file(file_id: str, file_path: str) -> None:
    try:
        asyncio.run(_process_async(file_id, file_path))
    except Exception as exc:
        asyncio.run(
            _update_status(
                file_id,
                status="failed",
                error=str(exc),
            )
        )
        raise
