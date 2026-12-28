"""End-to-end Store timing, including durable commit. No HTTP/network client time."""

import argparse, concurrent.futures, tempfile, time, math
from verdict.store import Store
from verdict.sample import generate
from verdict.policy import DEFAULT

p = argparse.ArgumentParser()
p.add_argument("-n", type=int, default=500)
p.add_argument("-j", type=int, default=4)
args = p.parse_args()
if not (1 <= args.n <= 10000 and 1 <= args.j <= 32):
    p.error("n 1..10000, j 1..32")
with tempfile.TemporaryDirectory() as tmp:
    s = Store(tmp + "/test.sqlite")
    jobs = list(generate(args.n, seed=7, prefix="bench"))

    def run(t):
        start = time.perf_counter()
        s.decide(t)
        return (time.perf_counter() - start) * 1000

    start = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(args.j) as pool:
        ms = sorted(pool.map(run, jobs))
    elapsed = time.perf_counter() - start
    report = s.replay(DEFAULT, limit=args.n)
    assert report["evaluated"] == args.n and report["changed"] == 0
    print(
        f"SQLite · {args.n} decisions · {args.j} clients · {args.n/elapsed:.1f}/s · p50 {ms[math.ceil(.50*args.n)-1]:.2f} ms · p99 {ms[math.ceil(.99*args.n)-1]:.2f} ms · replay mismatches 0"
    )
