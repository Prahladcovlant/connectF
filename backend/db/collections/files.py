from typing import Optional, TypedDict
from pydantic import Field
from motor.motor_asyncio import AsyncIOMotorCollection

from ..db import database


class FileSchema(TypedDict, total=False):
    name: str = Field(..., description="Name of the file")
    status: str = Field(..., description="Status of the file")
    result: Optional[str] = Field(None, description="Processed artifact for the file")
    error: Optional[str] = Field(None, description="Failure reason if processing failed")


COLLECTION_NAME = "files"
files_collection: AsyncIOMotorCollection = database[COLLECTION_NAME]
