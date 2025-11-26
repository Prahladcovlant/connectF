import os
from .client import mongo_client


def get_database_name() -> str:
    return os.getenv("MONGO_DB_NAME", "connectf")


database = mongo_client[get_database_name()]
