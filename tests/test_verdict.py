import unittest
import concurrent.futures
import tempfile
import os
from fastapi.testclient import TestClient
from verdict.api import app, store
from verdict.policy import Transaction, DEFAULT, evaluate, compile_policy
from verdict.store import Store, Conflict


def tx(i=1, **kw):
    return Transaction(
        **(
            dict(
                id=f"t{i}",
                account="a1",
                merchant="test",
                cents=100,
                foreign=False,
                channel="web",
            )
            | kw
        )
    )


class TestPolicy(unittest.TestCase):
    def test_precedence(self):
        f = tx(cents=200000, foreign=True).model_dump()
        self.assertEqual(evaluate(DEFAULT, dict(**f, prior_5m=6)), ("decline", "burst"))
        self.assertEqual(
            evaluate(DEFAULT, dict(**f, prior_5m=0)), ("decline", "ceiling")
        )

    def test_types(self):
        for rule in [
            "review a when foreign > 2",
            "approve a when cents > 1.5",
            "review a when channel == link",
            "approve a when cents == 2 and ",
            "decline when eval(x)",
            "approve a when x > 1",
            "approve a when foreign == TRUE",
            "approve a when cents < 1\nreview a when cents > 2",
        ]:
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                compile_policy(rule + "\napprove otherwise")

    def test_fallback_required(self):
        for source in (
            "",
            "decline d when cents > 1",
            "review otherwise\napprove otherwise",
        ):
            with self.assertRaises(ValueError):
                compile_policy(source)


class TestService(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.s = Store(tmp.name + "/v.sqlite")
        app.dependency_overrides.clear()
        from unittest.mock import patch

        mock = patch("verdict.api.store", return_value=self.s)
        mock.start()
        self.addCleanup(mock.stop)
        self.c = TestClient(app)
        self.addCleanup(self.c.close)

    def test_typed_validation(self):
        for attr in [
            dict(cents=1.5),
            dict(cents=0),
            dict(foreign="false"),
            dict(other="x"),
        ]:
            r = self.c.post("/api/decisions", json=tx().model_dump() | attr)
            self.assertEqual(r.status_code, 422)

    def test_idempotency(self):
        old = self.s.decide(tx())
        self.s.publish("review otherwise", 1)
        self.assertEqual(self.s.decide(tx()), old)
        self.assertEqual(
            self.c.post("/api/decisions", json=tx(cents=10).model_dump()).status_code,
            409,
        )
        self.assertEqual(self.s.stats()["approve"], 1)

    def test_window(self):
        for i in range(6):
            self.s.decide(tx(i), now=10)
        self.assertEqual(self.s.decide(tx(7), now=11)["reason"], "burst")
        self.assertEqual(self.s.decide(tx(8), now=300_000_010)["prior_5m"], 1)
        self.assertEqual(
            self.s.decide(tx(9, account="a2"), now=300_000_010)["prior_5m"], 0
        )

    def test_concurrent_duplicates(self):
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            results = list(pool.map(lambda _: self.s.decide(tx()), range(16)))
        self.assertEqual(len(self.s.recent()), 1)
        self.assertTrue(all(r == results[0] for r in results))

    def test_replay_is_read_only(self):
        self.s.decide(tx())
        self.s.decide(tx(2, cents=200000))
        before = self.s.recent()
        r = self.c.post("/api/replay", json={"source": "decline otherwise"}).json()
        self.assertEqual((r["changed"], r["evaluated"]), (1, 2))
        self.assertEqual(before, self.s.recent())
        self.assertEqual(self.s.replay(DEFAULT)["changed"], 0)

    def test_version_conflict(self):
        self.assertEqual(
            self.c.post("/api/policies", json=dict(source="nope", base=1)).status_code,
            422,
        )
        for status in [200, 409]:
            self.assertEqual(
                self.c.post(
                    "/api/policies", json=dict(source="review otherwise", base=1)
                ).status_code,
                status,
            )
        self.assertEqual(self.s.decide(tx())["version"], 2)

    def test_metrics(self):
        r = self.c.post("/api/simulate?n=20")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(sum(self.c.get("/api/stats").json().values()), 20)
        self.assertIn("verdict_decisions_total", self.c.get("/metrics").text)

    @unittest.skipUnless(os.getenv("VERDICT_TEST_PG"), "needs empty PostgreSQL")
    def test_multiwriter(self):
        s = Store(os.environ["VERDICT_TEST_PG"])
        with concurrent.futures.ThreadPoolExecutor(5) as pool:
            rows = list(pool.map(lambda i: s.decide(tx(i)), range(12)))
        self.assertEqual(sorted(r["prior_5m"] for r in rows), list(range(12)))
        with self.assertRaises(Conflict):
            s.decide(tx(1, cents=333))
        s.publish("decline otherwise", 1)
        self.assertEqual(s.replay(DEFAULT)["changed"], 0)
        self.assertEqual(s.decide(tx(14))["version"], 2)
