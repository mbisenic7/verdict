# Verdict | Payment risk simulator

A transaction simulator for testing risk rules. Submit a payment, inspect the rule that decided it and replay a draft policy against recorded decisions. Every record keeps the input, velocity count, policy version and reason used at decision time.

![Verdict console with synthetic transactions](docs/dashboard.png)

## Quick start

Use Python 3.12, Node.js 22.12+ and npm. From the repository root, run the script below. It creates a Python virtual environment, builds the React console on first use and starts the API with a local SQLite database.

```sh
bash demo.sh
```

Open [the console](http://127.0.0.1:8000). The [interactive API](http://127.0.0.1:8000/docs) and [Prometheus metrics](http://127.0.0.1:8000/metrics) run on the same port. Use Ctrl+C to stop.

### Two-minute demo

1. Click **Generate sample data**. Click any row for its rule, stored inputs and original policy version.
2. Submit an international $245 transaction with a new account. Under the initial policy, the `unusual` rule sends it for review.
3. Open **Policy lab**. Change the international review threshold from `20000` to `30000` cents. Click **Replay draft** to compare historical outcomes. The $245 payment would now be approved.
4. Click **Publish version**, then enter another $245 payment on a fresh account. Compare the two rows. The first decision still references v1.
5. Start and stop the simulated stream. Seven submissions on one account within five minutes trigger the burst rule. To roll back, load an older policy, replay and publish it as a new version.

![Draft policy comparison](docs/replay.png)

## Streaming stack

With Docker Compose v2, run the following from the project root. Stop the small demo first to free port 8000.

```sh
docker compose build api
docker compose up -d --wait
docker compose exec api python -m verdict.stream send -n 250
docker compose logs -f consumer
```

Open the same console. Ctrl+C exits the log viewer. `docker compose down` stops the services and keeps the PostgreSQL volume. The demo broker is ephemeral. The optional integration check below requires a running consumer and dedicated demo services.

```sh
docker compose run --rm -v "$PWD/tests:/app/tests:ro" -e PYTHONPATH=/app api python tests/stream_check.py
```

```mermaid
flowchart LR
    Generator --> Kafka --> Consumer
    Consumer --> Engine[Policy evaluator]
    Consumer --> Invalid[Invalid events topic]
    Console[React console] --> API[FastAPI]
    API --> Engine
    Engine --> Audit[(Decision log)]
    Audit --> Replay[Read-only replay]
    Replay --> API
    API --> Cache[(Redis summary cache)]
```

Both HTTP and Kafka use the same decision path. The UI simulator submits directly over HTTP. The Kafka producer keys events by account. The consumer commits offsets after the database transaction or an acknowledged write to the invalid-event topic. A crash between commit and acknowledgement can redeliver a message. Reusing the same ID and payload returns the original decision. Changed data under an existing ID causes an HTTP 409 or routes the Kafka record to the invalid-event topic.

## Rule language

```text
decline burst when prior_5m >= 6
decline ceiling when cents >= 200000
review unusual when foreign == true and cents >= 20000
review high_value when cents >= 80000
approve otherwise
```

The first matching line wins. `otherwise` must be last. Use unique rule names, one or more conditions joined by `and`, and whole-line comments starting with `#`. The parser only accepts the following typed fields.

| Field | Values | Operators |
| --- | --- | --- |
| `cents` | Integer USD cents | `== != < <= > >=` |
| `prior_5m` | Previous unique attempts in the last five minutes, before the new attempt | `== != < <= > >=` |
| `foreign` | `true` or `false` | `== !=` |
| `channel` | `mobile`, `web` or `store` | `== !=` |

[policy.py](verdict/policy.py) compiles a bounded rule set without evaluating arbitrary code. [store.py](verdict/store.py) serializes writes with SQLite's immediate transaction or two transaction-scoped PostgreSQL advisory locks. PostgreSQL takes the transaction ID lock before the account lock. This keeps duplicate submissions and account velocity consistent across workers. Policy publication checks the base version while holding a write lock. The Redis cache only serves totals and expires after a second.

Replay uses the stored processing-time facts. It compares a draft with the original outcome for each row. The UI uses the most recent 1,000 events and shows eight example changes. This answers how many outcomes would change. Measuring fraud accuracy would require independently labeled data.

## Development and verification

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-stream.txt
python -m unittest discover -s tests -v
python bench.py -n 500 -j 4
(cd frontend && npm ci && npm run build)
```

Set `VERDICT_TEST_PG` to an empty disposable PostgreSQL database to enable the multiwriter test. For the browser test, use a fresh local database, run `python -m uvicorn verdict.api:app` in another terminal, then run `pip install playwright && python -m playwright install chromium && python tests/ui.py`. The browser test publishes a policy and generates example transactions. A fresh install uses the default `verdict.db` file. Set `VERDICT_DB` to change the path or point it to PostgreSQL.

The [local test record](docs/test-run.txt) includes the service, browser, streaming and benchmark checks. The SQLite run completed 500 synthetic decisions at 2,365.6 per second with four client threads, p50 of 0.20 ms and p99 of 22.20 ms. All 500 outcomes matched on replay. The measurement includes connection setup and local commit, excludes HTTP and Kafka, and uses temporary storage. The dashboard p99 uses the latest 200 records and measures processing before the insert and commit. These measurements have different boundaries.

## Scope

This is a local development system for synthetic inputs. It has no user authentication, uses development credentials and exposes policy publication to any client that can reach the API. Keep it local. There is no connection to a bank, card network or employer system. Kafka, Redis and PostgreSQL were exercised as local processes. The Compose recipe and hosted CI workflow still need a run in their target environments.
