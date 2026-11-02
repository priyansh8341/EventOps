# EventOps first-build verification

21 October 2026. Version 0.1.0. Tested locally on Windows with Python 3.11.9 and the bundled Node.js/pnpm toolchain. This is a first working vertical slice, not a finished production platform.

## Passed

- 18 isolated automated tests: authentication, event isolation, viewer write denial, registration idempotency, conflicting-key rejection, duplicate-email rejection, duplicate-safe check-ins across different keys, QR scoping, retry backoff, exhausted jobs, expired lease recovery, competing workers producing one simulated receipt, auditable manual retries, cross-origin write rejection, read-tool scoping, invalid model tool refusal, offline fallback, and AI suggestion confirmation before data queries.
- React/TypeScript production build and Vite build.
- Local web root and health endpoint returned HTTP 200.
- Browser checks in the available narrow viewport: login, default event, synthetic registration, QR display, QR-to-check-in, repeated scan with unchanged count, dead-letter retry confirmation and recorded reason, delivery recovery observed as delivered on attempt four, and changing an AI-suggested tool before confirming a server-computed answer with source records.
- Browser QA created one clearly labelled QA EventOps Visitor in the local synthetic database and recovered delivery-020. The source bundle excludes the local database and sessions.

## Routing experiments

The first model-only router scored 8/24 on hand-authored development questions. Its raw results remain in routing-results.json. No claim of useful model-only accuracy follows from that run.

The hybrid router scored 24/24 on the same questions, all via deterministic intent/refusal rules. This is a development regression result after rule changes, not independent held-out accuracy or an LLM success rate. Raw modes and outcomes are in routing-hybrid-results.json.

Four additional paraphrases scored 1/4 via Ollama intent routing (routing-paraphrases.json). Because of those failures, AI-suggested routes now require staff confirmation or correction before executing the record query. The built-in operational prompts use deterministic rules and remain usable without Ollama. All answers are formatted from authorised database query results; the model cannot generate SQL, identifiers or business-write calls. Read queries and proposed tool selections create operational audit entries.

## Limits and next milestones

- The browser viewport was narrow; a full desktop-width visual review and physical mobile-device checks have not been completed.
- SQLite is the tested database. PostgreSQL and Docker Compose configuration are supplied but unverified: Docker is not installed on this laptop. No scalability or throughput claim is made.
- No real messaging provider, object storage, media uploads, camera scanner, production identity provider, deployment, versioned migration system or event-management UI is included yet. QR display and token entry are functional; camera scanning is a later feature.
- Delivery exactly-once behaviour applies only to the local simulated provider transaction and unique receipt. Remote providers require their own idempotency/reconciliation design.
- The worker uses a database outbox-style queue, not Redis/Celery. Lease/retry/concurrency checks are bounded local tests, not proof under every distributed failure mode.
- Demo credentials are shared by design for localhost testing. Rate limiting is process-local, not distributed; permissions and sessions are functional but require hardening before a public deployment.
- AI intent selection remains unreliable. Staff confirmation is a workflow control, not a correctness guarantee. No independent human study or real event trial has been performed.
