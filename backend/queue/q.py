import os
from redis import Redis
from rq import Queue


redis_connection = Redis(
    host=os.getenv("REDIS_HOST", "localhost"),
    port=int(os.getenv("REDIS_PORT", "6379")),
    password=os.getenv("REDIS_PASSWORD"),
    decode_responses=False,
)

QUEUE_NAME = os.getenv("RQ_QUEUE_NAME", "pdf_ingest")
DEFAULT_TIMEOUT = int(os.getenv("RQ_DEFAULT_TIMEOUT", "900"))

q = Queue(name=QUEUE_NAME, connection=redis_connection, default_timeout=DEFAULT_TIMEOUT)
