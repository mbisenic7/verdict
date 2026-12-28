"""Integration check for a running consumer with a dedicated Kafka topic and DB."""

import os, time
from uuid import uuid4
from kafka import KafkaProducer, KafkaConsumer
from verdict.sample import generate
from verdict.store import Store

broker = os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092")
db = Store(cache_url=os.environ["REDIS_URL"])
topic = "verdict.tx.v1"
sample = list(generate(25, seed=7))
ids = {t.id for t in sample}
bad = ("invalid-" + uuid4().hex).encode()
producer = KafkaProducer(bootstrap_servers=broker, acks="all")
for t in sample + sample[:5]:
    producer.send(topic, key=t.account.encode(), value=t.model_dump_json().encode())
producer.send(topic, value=bad)
producer.flush()
producer.close()
errors = KafkaConsumer(
    topic + ".invalid",
    bootstrap_servers=broker,
    auto_offset_reset="earliest",
    group_id=None,
    enable_auto_commit=False,
    consumer_timeout_ms=30000,
)
try:
    assert any(m.value == bad for m in errors), "invalid event missing"
finally:
    errors.close()
recent = [r for r in db.recent(1000) if r["id"] in ids]
assert len(recent) == 25 and {r["id"] for r in recent} == ids
time.sleep(1.1)
db.stats()
assert db.cache.get("verdict:v1:stats")
print("PASS 25 distinct transactions, 5 duplicates, 1 malformed event, dashboard cache")
