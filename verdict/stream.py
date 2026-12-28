"""Use a single-partition topic for deterministic replay of a synthetic stream."""

from kafka import KafkaProducer, KafkaConsumer
import argparse, os
from .policy import Transaction
from .sample import generate
from .store import Conflict, Store


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["send", "consume"])
    p.add_argument("-n", type=int, default=100)
    args = p.parse_args()
    topic = "verdict.tx.v1"
    config = dict(bootstrap_servers=os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092"))
    if args.mode == "send":
        producer = KafkaProducer(**config, acks="all")
        futures = [
            producer.send(
                topic, value=t.model_dump_json().encode(), key=t.account.encode()
            )
            for t in generate(args.n)
        ]
        for f in futures:
            f.get(timeout=30)
        producer.close()
        print(f"sent {len(futures)}")
    else:
        db = Store()
        consumer = KafkaConsumer(
            topic,
            **config,
            group_id="verdict-v1",
            enable_auto_commit=False,
            auto_offset_reset="earliest",
            max_poll_records=1,
        )
        dead = KafkaProducer(**config, acks="all")
        try:
            for m in consumer:
                try:
                    db.decide(Transaction.model_validate_json(m.value or b""))
                except (ValueError, Conflict):
                    dead.send(topic + ".invalid", value=m.value or b"").get(timeout=20)
                consumer.commit()
        finally:
            consumer.close()
            dead.close()


if __name__ == "__main__":
    main()
