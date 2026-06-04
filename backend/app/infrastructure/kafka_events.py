"""Apache Kafka — ingest & analysis event bus."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from app.config import get_settings

logger = logging.getLogger(__name__)
_producer = None


def kafka_connected() -> bool:
    """True when a Kafka producer can connect (not just use_kafka flag)."""
    return _producer_client() is not None


def _producer_client():
    global _producer
    if _producer is not None:
        return _producer
    settings = get_settings()
    if not settings.use_kafka:
        return None
    try:
        from kafka import KafkaProducer

        _producer = KafkaProducer(
            bootstrap_servers=settings.kafka_bootstrap.split(","),
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            acks="all",
            retries=3,
        )
        return _producer
    except Exception as e:
        logger.warning("Kafka unavailable: %s", e)
        return None


def publish_event(event_type: str, payload: dict[str, Any]) -> bool:
    settings = get_settings()
    if not settings.use_kafka:
        return False
    producer = _producer_client()
    if producer is None:
        return False
    message = {
        "type": event_type,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "payload": payload,
    }
    try:
        producer.send(settings.kafka_ingest_topic, message)
        producer.flush(timeout=5)
        return True
    except Exception as e:
        logger.warning("Kafka publish failed: %s", e)
        return False


def ingest_started(file_count: int) -> bool:
    return publish_event("cobol.ingest.started", {"file_count": file_count})


def ingest_file_parsed(filename: str, entities: int, relations: int, parser: str) -> bool:
    return publish_event(
        "cobol.ingest.file.parsed",
        {"filename": filename, "entities": entities, "relations": relations, "parser": parser},
    )


def ingest_completed(stats: dict) -> bool:
    return publish_event("cobol.ingest.completed", stats)


def semantic_indexed(count: int) -> bool:
    return publish_event("cobol.semantic.indexed", {"embedding_count": count})
