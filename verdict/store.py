"""SQLite for the quickstart, PostgreSQL for the multi-process profile."""

from contextlib import contextmanager
import time, sqlite3, json, os
from .policy import DEFAULT, evaluate, compile_policy


class Conflict(Exception):
    pass


class Store:
    def __init__(self, url=None, cache_url=None):
        self.url = url or os.getenv("VERDICT_DB", "verdict.db")
        self.pg = self.url.startswith(("postgresql://", "postgres://"))
        self.cache = None
        if cache_url:
            import redis

            self.cache = redis.Redis.from_url(
                cache_url,
                decode_responses=True,
                socket_timeout=0.25,
                socket_connect_timeout=0.25,
            )
        with self.session() as q:
            q(
                "CREATE TABLE IF NOT EXISTS policies(version INTEGER PRIMARY KEY,source TEXT NOT NULL,published BIGINT NOT NULL)"
            )
            q(
                "CREATE TABLE IF NOT EXISTS decisions(id TEXT PRIMARY KEY,account TEXT NOT NULL,ts BIGINT NOT NULL,payload TEXT NOT NULL,prior INTEGER NOT NULL,version INTEGER NOT NULL REFERENCES policies(version),outcome TEXT NOT NULL,reason TEXT NOT NULL,elapsed_us INTEGER NOT NULL)"
            )
            q("CREATE INDEX IF NOT EXISTS activity ON decisions(account,ts)")
            q("CREATE INDEX IF NOT EXISTS history ON decisions(ts DESC,id)")
            q(
                "INSERT INTO policies VALUES(1,?,?) ON CONFLICT DO NOTHING",
                (DEFAULT, time.time_ns() // 1000),
            )

    @contextmanager
    def session(self, write=False):
        if self.pg:
            import psycopg

            db = psycopg.connect(self.url, connect_timeout=4)
        else:
            db = sqlite3.connect(self.url, timeout=10)
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield lambda s, p=(): db.execute(s.replace("?", "%s") if self.pg else s, p)
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def policies(self):
        with self.session() as q:
            return [
                dict(version=v, source=s, published=t)
                for v, s, t in q(
                    "SELECT version,source,published FROM policies ORDER BY version DESC"
                )
            ]

    def publish(self, source, base):
        compile_policy(source)
        with self.session(True) as q:
            if self.pg:
                q("LOCK TABLE policies IN SHARE ROW EXCLUSIVE MODE")
            v = q("SELECT max(version) FROM policies").fetchone()[0]
            if v != base:
                raise Conflict("A newer version is live. Reload before publishing.")
            q(
                "INSERT INTO policies VALUES(?,?,?)",
                (v + 1, source, time.time_ns() // 1000),
            )
            return {"version": v + 1, "source": source}

    @staticmethod
    def unpack(row):
        payload, ts, prior, v, action, reason, elapsed = row
        return dict(
            **json.loads(payload),
            ts=ts,
            prior_5m=prior,
            version=v,
            outcome=action,
            reason=reason,
            elapsed_us=elapsed,
        )

    def decide(self, tx, now=None):
        start = time.perf_counter_ns()
        payload = tx.model_dump_json()
        with self.session(True) as q:
            if self.pg:
                # Lock by transaction first, then account. Separate namespaces avoid lock-order cycles.
                q("SELECT pg_advisory_xact_lock(1,hashtext(?))", (tx.id,))
                q("SELECT pg_advisory_xact_lock(2,hashtext(?))", (tx.account,))
            old = q(
                "SELECT payload,ts,prior,version,outcome,reason,elapsed_us FROM decisions WHERE id=?",
                (tx.id,),
            ).fetchone()
            if old:
                if old[0] != payload:
                    raise Conflict("ID already used for another transaction")
                return self.unpack(old)
            ts = now if now is not None else time.time_ns() // 1000
            prior = q(
                "SELECT count(*) FROM decisions WHERE account=? AND ts>? AND ts<=?",
                (tx.account, ts - 300_000_000, ts),
            ).fetchone()[0]
            v, source = q(
                "SELECT version,source FROM policies ORDER BY version DESC LIMIT 1"
            ).fetchone()
            action, reason = evaluate(source, dict(**tx.model_dump(), prior_5m=prior))
            elapsed = (time.perf_counter_ns() - start) // 1000
            q(
                "INSERT INTO decisions VALUES(?,?,?,?,?,?,?,?,?)",
                (tx.id, tx.account, ts, payload, prior, v, action, reason, elapsed),
            )
            return self.unpack((payload, ts, prior, v, action, reason, elapsed))

    def recent(self, limit=200):
        with self.session() as q:
            return [
                self.unpack(r)
                for r in q(
                    "SELECT payload,ts,prior,version,outcome,reason,elapsed_us FROM decisions ORDER BY ts DESC,id DESC LIMIT ?",
                    (limit,),
                )
            ]

    def replay(self, source, limit=1000):
        compile_policy(source)
        rows = self.recent(limit)
        summary = {"approve": 0, "review": 0, "decline": 0}
        differences = []
        for row in rows:
            outcome, reason = evaluate(source, row)
            summary[outcome] += 1
            if outcome != row["outcome"]:
                differences.append(
                    dict(
                        id=row["id"],
                        before=row["outcome"],
                        after=outcome,
                        reason=reason,
                    )
                )
        return dict(
            evaluated=len(rows),
            counts=summary,
            changed=len(differences),
            examples=differences[:8],
        )

    def stats(self):
        # Dashboard counts tolerate one second of staleness. The decision path never reads the cache.
        if self.cache:
            import redis

            try:
                value = self.cache.get("verdict:v1:stats")
                if value:
                    return json.loads(value)
            except redis.RedisError:
                pass
        with self.session() as q:
            counts = {
                a: n
                for a, n in q("SELECT outcome,count(*) FROM decisions GROUP BY outcome")
            }
        stats = {a: counts.get(a, 0) for a in ("approve", "review", "decline")}
        if self.cache:
            try:
                self.cache.setex("verdict:v1:stats", 1, json.dumps(stats))
            except redis.RedisError:
                pass
        return stats
