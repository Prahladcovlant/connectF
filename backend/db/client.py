import os
from motor.motor_asyncio import AsyncIOMotorClient


def _build_mongo_uri() -> str:
    uri = os.getenv("MONGO_URI")
    if uri:
        return uri

    host = os.getenv("MONGO_HOST", "localhost")
    port = os.getenv("MONGO_PORT", "27017")
    username = os.getenv("MONGO_USERNAME")
    password = os.getenv("MONGO_PASSWORD")

    if username and password:
        return f"mongodb://{username}:{password}@{host}:{port}"

    return f"mongodb://{host}:{port}"


mongo_client: AsyncIOMotorClient = AsyncIOMotorClient(_build_mongo_uri())
