# EventOps - operations console

A local event operations console for registration, duplicate-safe check-in, simulated media delivery, and incident investigation across eight activation stations. Built with FastAPI, SQLAlchemy, React, TypeScript and Vite.

## AI incident investigator

Open **AI investigator** to inspect a delivery incident using your local Ollama model, two scoped read-only tools, BM25 playbook retrieval and validated observed-pattern classification. Staff approve a permitted simulator recovery, and the app verifies a new attempt and receipt. Model errors use a visibly labelled evidence fallback. See [the demo and architecture guide](docs/INVESTIGATOR.md).

The live eight-case challenge set measured 5/8 correct model classifications, with all three mismatches rejected by evidence checks. Guarded report correctness is separate from model accuracy. Delivery remains simulated.

## Open the running application

http://127.0.0.1:8010

Demo accounts all use password **eventops-demo**:

| Account | Access |
| --- | --- |
| admin@eventops.test | Both demo events; registration, check-in and retry |
| ops@eventops.test | Summit event only; operational writes |
| viewer@eventops.test | Summit event only; reads and copilot |

All visitors are synthetic. Delivery is a local simulator: no email, WhatsApp, cloud media or other external messages are sent. Demo credentials are intentionally published here for localhost testing. Do not deploy this configuration on a public network.

## Start locally

From this folder in PowerShell:

```powershell
.\start.ps1
```

Or:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

For a fresh GitHub checkout, build the web client first using the commands in **Tests and web build** below (Node.js and pnpm are required). Then run `start.ps1`. On another computer, start.ps1 creates a virtual environment if needed and installs Python requirements. Python 3.11.9 was used here. SQLite is the local default at data/eventops.db. The schema and synthetic fixture are created at first startup; records persist on subsequent starts. Version 0.2 adds a fixture-update marker table and upgrades the Summit demo to eight activations once. Existing visitors, tokens, check-ins, jobs and sessions are retained. Added synthetic visits apply only to the original demo visitor IDs and emails.

## Try the full workflow

1. Sign in as admin and open Future Forward Summit.
2. Register a synthetic visitor. Open their QR pass from Visitors, then choose Use in check-in.
3. Record a booth check-in; submit the same token again to verify the count does not increase.
4. From Visitors, queue their simulated delivery. Watch it move from Queued to Delivered.
5. Open Needs attention in Deliveries. Review a failed job, supply a reason and confirm a retry. This simulates provider recovery and preserves previous attempts.
6. Ask the copilot which deliveries need attention. Inspect the selected tool, timestamp and supporting IDs.
7. Open Activations to inspect all eight stations, search by zone and open a station’s check-in. Ask about VR, compare participation or look up visitor demo-001. Try an unrelated question to see the workspace refusal.
8. Inspect Activity log, then sign in as viewer to verify write controls are unavailable. Operators cannot access the private event through the API.

## Eight activation stations

| Activation | Zone | Completion |
| --- | --- | --- |
| AI Portrait Studio | Creative A1 | Required |
| Motion Experience | Creative A2 | Required |
| Discovery Lab | Explore B1 | Required |
| Immersive VR Arena | Explore B2 | Required |
| Reaction Challenge | Play C1 | Required |
| Knowledge Quest | Play C2 | Required |
| Destination Photo Booth | Creative A3 | Required |
| Prize & Raffle Hub | Rewards D1 | Optional |

Each station supports duplicate-safe check-in, participation totals, visitor progress and assistant queries. Raffle eligibility requires the seven required stations; the optional hub does not block completion. These are operational experience records: media generation, capture hardware, VR gameplay, game scores, prize redemption and raffle draws are not connected.

## Workspace assistant

Supported questions run automatically without a tool-confirmation step. The assistant covers event totals and venue, activation descriptions/comparisons, visitor lookup and required progress, eligibility, delivery jobs and failures, recent staff actions, role permissions and how to use EventOps. Examples:

- Compare portrait and motion.
- Who has not visited VR?
- Show visitor progress for demo-001.
- Show delivery-018 status.
- How do I retry a failed delivery?
- What AI does EventOps use?

Answers are composed by Python from membership-scoped database records or fixed workspace documentation. Sources, timestamps and tool names remain inspectable. Unrelated topics, cross-event access, secrets and action commands receive a refusal. Missing measurements receive an explicit unavailable response; unclear workspace wording receives guidance to ask a more specific question. The API retains the old confirmed_tool field for compatibility but ignores it, so it cannot override scope checks.

Rules cover supported operational intents. Optional local Ollama (`llama3.2:3b`) can classify unfamiliar workspace wording, but its result is restricted to a help response and cannot trigger a guessed record query. Set EVENTOPS_AI_ENABLED=0 to disable model calls. This bounded design preserves the earlier poor model-routing results rather than claiming that expanded rules improved LLM accuracy. The assistant cannot generate SQL, change business records or send messages. Query audit logging is its only technical write.

## Delivery worker

The local server starts an embedded simulator worker. It uses database-backed jobs, compare-and-set claims, leases, exponential backoff, attempt records, a dead-letter state and a unique receipt per job. Successful simulated sending and acknowledgement share a transaction. This is NOT an exactly-once guarantee for remote providers. A real messaging adapter needs provider idempotency, reconciliation and secret management.

Set EVENTOPS_EMBEDDED_WORKER=0 to run the worker separately:

```powershell
.\.venv\Scripts\python.exe -m app.worker
```

## Tests and web build

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

To rebuild the React client, use Node.js and pnpm:

```powershell
cd web
pnpm install --frozen-lockfile
pnpm build
```

The client is served by FastAPI in normal local use. For development, pnpm dev proxies /api to port 8010. The included pnpm-workspace.yaml allows the esbuild dependency build, following [pnpm configuration](https://pnpm.io/settings).

## PostgreSQL option

compose.yaml defines PostgreSQL, the API and a separate worker, with only the API bound to localhost. Run `docker compose up --build` when Docker Desktop is installed. The PostgreSQL stack was verified locally with the registration and idempotency smoke check. The schema uses create_all plus an idempotent additive demo fixture upgrade, not a general versioned migration framework. Validate PostgreSQL behaviour and add migrations before evolving or deploying the schema.

## Evidence and next work

See evidence/VERIFICATION-v0.3.md for current checks, evidence/VERIFICATION-v0.2.md for the eight-station release, and evidence/VERIFICATION.md for preserved v0.1 results. Run `.\.venv\Scripts\python.exe evaluate_workspace.py` for the isolated v0.2 development regression set. Next milestones: versioned database migrations, configurable event/booth management, real media storage, one messaging-provider adapter, stronger authentication/deployment and independent AI routing evaluation. Measurements come from synthetic development scenarios.

## Automated PostgreSQL smoke check

The EventOps checks workflow builds the existing Compose stack on GitHub Actions. It signs in with the demo account, registers a synthetic visitor, repeats the request with the same idempotency key, and checks that exactly one visitor exists in the workspace. The runner removes its disposable database volume after the check.

To run the same check locally in PowerShell against a disposable demo stack:

```powershell
docker compose up --build --wait
Get-Content scripts/postgres_smoke.py -Raw | docker compose exec -T api python -
```

## Local monitoring and load test

Start the demo with the monitoring overlay, then run the read-only workspace benchmark.

```powershell
docker compose -f compose.yaml -f compose.monitoring.yaml up --build --wait
python scripts/benchmark_workspace.py
```

Open the [EventOps API dashboard](http://127.0.0.1:3000/d/eventops-api/eventops-api) for request rate, p95 latency and server errors. Prometheus scrapes the API every five seconds. Metrics use route templates and HTTP status codes. The benchmark uses demo data and reports client-side timings for 200 workspace reads with up to ten requests in flight. Dashboard latency measures server-side request handling.

### Verified demo results

On a local Windows Docker Desktop stack using PostgreSQL, 30 QR requests with up to 10 in flight returned one new check-in and 29 duplicate responses. The worker recovered from a configured simulated timeout and delivered on attempt two. These scenarios run in CI through scripts/workflow_smoke.py.

In a separate local run, 200 authenticated workspace reads with up to 10 in flight completed with zero errors, 47.72 successful requests per second, a 187.61 ms median and a 356.23 ms p95. These figures describe the seeded demo on one machine.

## Infrastructure demo

The infrastructure overlay adds an Nginx reverse proxy and a Redis-backed sign-in limit shared across API processes. PostgreSQL still stores registrations and delivery jobs. The Redis key expires 60 seconds after its first attempt, and the API rejects attempt 13 in that window. If configured Redis is unavailable, sign-in returns 503.

~~~powershell
docker compose -f compose.yaml -f compose.monitoring.yaml -f compose.infrastructure.yaml up -d --build --wait
docker compose -f compose.yaml -f compose.monitoring.yaml -f compose.infrastructure.yaml run --rm --no-deps k6
~~~

The proxied demo listens at http://127.0.0.1:8086/. k6 makes 200 authenticated workspace requests with 10 virtual users. It requires zero HTTP errors and p95 below one second. A local Docker Desktop run completed all 200 with zero failures and a p95 of 432 ms. This is a synthetic workspace-read workload.

### Kubernetes demo

Use a disposable kind cluster with a default persistent storage class. The helper creates a namespace, generates its database secret, and waits for each workload to roll out.

~~~powershell
kind create cluster --name eventops-lab
docker build -t eventops:dev .
kind load docker-image eventops:dev --name eventops-lab
./deploy/k8s/start.ps1
kubectl --context kind-eventops-lab -n eventops-demo port-forward svc/nginx 8087:8080
~~~

Open http://127.0.0.1:8087/. The Kubernetes demo uses simulated deliveries and runs without contacting an AI model. The database claim persists across pod replacement.

### Cloud deployment

The same Kubernetes helper accepts a cloud context and an image reference with `-Context` and `-Image`. Build and push the image to a registry the chosen cluster can pull from. Use an isolated namespace and the cluster's default persistent storage class. Access the demo through an authenticated cluster connection and `kubectl port-forward`. The manifest keeps the services internal. Before opening public access, replace the built-in demo identities and configure HTTPS and secure cookies. A cloud account and a deployment target are still required to run the hosted environment.

The local kind deployment passed the registration replay, 30-request duplicate scan, and simulated delivery retry checks. Nginx returned HTTP 200 through the Kubernetes service.
